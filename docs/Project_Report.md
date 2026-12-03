# EduGuard: A Student Dropout Early-Warning System
### Business Intelligence & Predictive Analytics – Team Project
**Domain:** Education · **Course:** Business Intelligence · **Date:** December 2026

**Team:**

| # | Name | Student ID |
|---|---|---|
| 1 | Hamza Waleed Mohammed | 212400899 |
| 2 | Abdelrahman Samy Zein El Abdein | 212400544 |
| 3 | Adham Khairy Ramadan | 212400119 |
| 4 | Al Baraa Mohammed Mahmoad | 212400157 |
| 5 | Belal Mohammed Ramadan | 212400221 |
| 6 | Seif Allah Naser Mohammed | 212400951 |

---

## 1. Project Overview

Higher-education institutions lose a large share of the students they admit. Every dropout means lost tuition revenue, a seat that could have gone to another applicant, lower performance indicators for the institution, and a lasting cost for the student. Most institutions react only *after* a student has left.

**EduGuard** is a full BI and predictive-analytics solution that:
1. **integrates** five operational data sources (Registry, Admissions, Academic Records, Finance, Outcomes) into a SQL Server data warehouse using SSIS;
2. **explains** dropout through an interactive Power BI dashboard;
3. **predicts**, at the end of the first semester, which currently enrolled students are likely to drop out, and feeds those predictions back into the warehouse and dashboard as an advisor action list.

**What makes it different (bonus criteria).** Most dropout projects stop at "which factors correlate with dropout". EduGuard goes further:
- it is built as an *operational early-warning loop*: raw data → ETL → DW → BI → ML → back into BI;
- it uses only data that exists at the decision point (end of semester 1), so the model is usable in practice and doesn't cheat with future information;
- it scores the **still-enrolled** students, who are the only ones the institution can still help;
- it puts a **financial value** on acting: revenue at risk, intervention cost, net benefit and ROI, with what-if parameters.

## 2. Business Problem & Questions

**Problem statement:** *32.1% of the institution's students (1,421 of 4,424) drop out. That is about €2.0 M in lost tuition.¹ The institution has no systematic way to spot at-risk students early enough to intervene.*

¹ 1,421 dropouts × €697 annual tuition × 2 remaining years (stated assumption).

Business questions:
1. How large is the dropout problem, and which courses and schools are most affected?
2. Does first-semester academic performance signal later dropout?
3. What financial and socio-demographic factors are associated with dropout?
4. Can risk be seen at admission (application mode, order of preference, prior qualification, admission grade)?
5. Which **currently enrolled** students are most likely to drop out, and what is an intervention programme worth?

**Stakeholders:** Vice-Rector for Academic Affairs, heads of schools, academic advisors, the financial-aid office.

## 3. Dataset

| Item | Detail |
|---|---|
| Source | UCI Machine Learning Repository #697, *Predict Students' Dropout and Academic Success*. Realinho, V., Vieira Martins, M., Machado, J., & Baptista, L. (2021). DOI: 10.24432/C5MC89. Licence CC BY 4.0 |
| Origin | A Portuguese higher-education institution (the dataset's authors are at the Polytechnic Institute of Portalegre), built by combining several separate institutional databases. Covers students on 17 undergraduate degrees |
| Size | 4,424 students, 36 attributes + target |
| Target | `Outcome` ∈ {Dropout 1,421 · Graduate 2,209 · Enrolled 794} |

**Raw files used in this project** (in `data/raw/`). The single UCI table was split into the extracts that the institution's separate systems would produce, and realistic data-quality defects were added for the ETL to resolve. *Data_Quality_Issues.md* documents every defect and its count. The generating script is included for reproducibility.

| File | System | Rows | Main columns |
|---|---|---|---|
| students_registry.csv | Student registry | 4,490 | id, gender, marital status, nationality, age, displaced, special needs, international, parents' qualifications |
| admissions_export.csv (`;`, decimal comma) | Admissions | 4,424 | application mode/order, course, attendance, previous qualification + grade, admission grade, macro indicators |
| academic_records.csv (long format) | Academic records | 8,913 | id, semester, units credited/enrolled/evaluated/approved, average grade |
| finance_status.csv | Finance office | 4,398 | debtor, tuition up to date, scholarship |
| student_outcomes.csv | Registry | 4,424 | final status |
| ref_*.csv (5 files) | Code tables | 17–34 each | course, application mode, qualifications, nationality |

## 4. ETL with SSIS

Two packages:

![ETL control flow](img/etl_pipeline.png)

**EduGuard_ETL.dtsx**
1. *Truncate staging* (Execute SQL)
2. *Load reference data*: a sequence container with 5 data flows (Flat File Source → OLE DB Destination)
3. *Extract & clean*: a sequence container with 5 data flows, each following the pattern **Flat File Source → Derived Column "Clean & standardise" → Multicast → (Lookup on course code) → Conditional Split "Validate" → Sort (remove duplicates) → OLE DB Destination**. The Multicast feeds data-quality branches (Conditional Split → Derived Column) that log every repaired or rejected value to `etl.RejectedRows`, so no fix is silent.
4. *Load dimensions* → `EXEC dw.usp_LoadDimensions` (surrogate keys, Unknown members, derived attributes such as AgeBand and IsFirstGeneration)
5. *Load facts* → `EXEC dw.usp_LoadFacts` (integrates the 5 sources on StudentID)

The connection to the files is driven by the package variable `User::DataFolder` (an expression on each Flat File connection), so the package runs on any machine by changing one value. Both packages are in the SSIS project `ssis/EduGuard_SSIS` (with an `.ispac` deployment file) and run with `dtexec`.

**EduGuard_LoadPredictions.dtsx** loads the ML output CSV into staging and calls `dw.usp_LoadPredictions` to fill `dw.FactDropoutRisk`.

**Run results (EduGuard_ETL.dtsx):**

| Table | Rows loaded | | Data-quality log (`etl.RejectedRows`) | Rows |
|---|---|---|---|---|
| stg.Student / DimStudent | 4,424 (from 4,490 raw) | | grade blank or "N/A" → NULL | 130 |
| stg.Admission / FactEnrollment | 4,424 | | admission grade missing | 95 |
| stg.AcademicRecord / FactSemesterPerformance | 8,848 (from 8,913 raw) | | age missing | 36 |
| stg.Finance | 4,398 (26 students → Unknown profile) | | gender missing | 28 |
| stg.Outcome | 4,424 | | invalid age (e.g. 999) → NULL | 17 |
| | | | grade ×10 error rescaled (1315 → 131.5) | 14 |

Main transformations (full list in *Data_Quality_Issues.md*):

| Transformation | SSIS component | Example |
|---|---|---|
| ID standardisation across 5 systems | Derived Column | ` stu-00012 ` → `STU00012` |
| Label standardisation | Derived Column | `M`, `male`, `MALE` → `Male`; 11 outcome spellings → 3 |
| Locale-aware parsing | Flat File connection (pt-PT) | `131,5` → 131.5 |
| Repair / nullify invalid values | Derived Column + Conditional Split | age 999 → NULL; grade 1315 → 131.5 |
| Type conversion with error redirection | Derived Column error output | `"N/A"` grade → NULL |
| De-duplication | Sort (remove duplicates) | 66 registry + 65 academic duplicates removed |
| Reshaping | Conditional logic on semester label | 8 semester spellings → SemesterNo 1/2 |
| Integration / enrichment | Lookup + reference flows + load procedures | course code 9500 → Nursing, School = Health |

After the load, every label is clean (3 outcomes, 2 genders + Unknown, ages 17–70, admission grades 95–190) and the overall dropout rate is 32.1%, matching the source data. The checks are in `sql/06_validation_queries.sql`.

## 5. Database Design

**Database:** `EduGuardDW` on SQL Server, in three schemas: `stg` (cleaned staging), `dw` (dimensional model), `etl` (log & rejects).

**Schema:** a star schema with a small **snowflake** on the student dimension (nationality and parents' qualification are normalised out). The model has three fact tables that share conformed dimensions:

| Fact | Grain | Measures |
|---|---|---|
| FactEnrollment | 1 row per student | admission grade, previous-qualification grade, application order, macro indicators, IsDropout |
| FactSemesterPerformance | 1 row per student per semester | units credited/enrolled/evaluated/approved/without evaluation, average grade |
| FactDropoutRisk | 1 row per scored student | dropout probability, predicted label, risk band |

| Dimension | Notes |
|---|---|
| DimStudent | gender, age + age band, marital status, displaced, special needs, international, **IsFirstGeneration** (derived), parents' highest education |
| DimNationality, DimParentQualification | snowflaked from DimStudent; mother/father are role-playing relationships |
| DimCourse | 17 courses grouped into 6 schools |
| DimApplicationMode, DimPrevQualification | code → label → group |
| DimFinancialProfile | **junk dimension**: 8 combinations of debtor × fees up to date × scholarship, plus a business label |
| DimOutcome, DimSemester | small static dimensions |

Every dimension has an *Unknown* member (key −1), so facts never lose rows because of missing references.

![Star schema](img/star_schema.png)

A full backup of the loaded warehouse is included as `sql/backup/EduGuardDW.bak`; the scripts `sql/01`–`06` rebuild it from scratch.

## 6. Power BI Dashboard

Five pages, each answering one business question. Every page has a School slicer plus page-specific slicers (Gender, Attendance, Age band, Risk band). The model contains 17 tables, 15 relationships and 57 DAX measures, plus four what-if parameters.

| Page | Question | Key visuals |
|---|---|---|
| 1 Executive Overview | Q1 | KPI cards, outcome donut, dropout rate by course, outcome mix by school |
| 2 Academic Performance | Q2 | S1 vs S2 approval rate by outcome, grade vs dropout scatter by course |
| 3 Financial & Social | Q3 | dropout by financial status, scholarship, age band, parents' education, unemployment |
| 4 Admissions | Q4 | dropout by application mode, preference order, prior qualification, admission-grade bins |
| 5 Early-Warning System | Q5 | risk cards, advisor action list, risk by course, model accuracy/recall, what-if ROI |

Key DAX measures (full list in `powerbi/PowerBI_Dashboard_Guide.md`):

```DAX
Dropout Rate      = DIVIDE ( [Dropouts], [Total Students] )
S1 Approval Rate  = CALCULATE ( [Approval Rate], DimSemester[SemesterKey] = 1 )
Course Dropout Rank = RANKX ( ALL ( DimCourse[CourseName] ), [Dropout Rate], , DESC, DENSE )
Revenue at Risk   = [Expected Dropouts (Enrolled)] * [Annual Tuition Value] * [Years Lost Value]
Net Benefit of Early Warning = [Revenue Retained] - [Intervention Cost]
Model Recall      = DIVIDE ( [True Positives], [Actual Dropouts (Test)] )
```

**Page 1 – Executive Overview.** 4,424 students, a 32.1% dropout rate and about €2 M of tuition lost to dropout. Dropout ranges from over 60% (Biofuel Production Technologies, a small course) to 15% (Nursing); Technology & Engineering and Education are the schools with the largest dropout share.

![Executive Overview](img/pbi_1_overview.png)

**Page 2 – Academic Performance.** Dropouts pass far fewer of their units in semester 1 and fall further behind in semester 2, while graduates stay above 85%. In the scatter, courses with lower S1 grades have higher dropout rates. 538 students failed every S1 unit.

![Academic Performance](img/pbi_2_academic.png)

**Page 3 – Financial & Social Factors.** Students with overdue fees drop out at 86.5% against 24.8% for those who are paid up; scholarship holders at 12.2% against 38.7%. Dropout peaks for students who enrolled aged 26–30.

![Financial & Social Factors](img/pbi_3_financial.png)

**Page 4 – Admissions.** Risk is visible at the door: students entering as holders of another higher-education degree or through the mature-student route drop out at around 50–60%, against about 24% for regular entry, and students whose previous qualification is basic education drop out at over 60%. Admission grade matters less: most dropouts fall in the 100–139 grade bands, where most students are.

![Admissions](img/pbi_4_admissions.png)

**Page 5 – Early-Warning System.** The 794 enrolled students scored by the model: 254 (32%) are High risk. The advisor list is sorted by dropout probability, and the what-if slicers let the user change tuition, years lost, intervention cost and success rate to see the revenue at risk (€590K), the net benefit (€45K) and the ROI (118%) update.

![Early-Warning System](img/pbi_5_early_warning.png)

## 7. Machine Learning Model

| Item | Choice |
|---|---|
| Task | Binary **classification**: Dropout (1) vs Graduate (0) |
| Why classification | The business decision is binary (intervene or not), and the target is categorical |
| Models | **Logistic Regression** (interpretable coefficients, gives probabilities) and **Decision Tree** (max depth 5, readable rules) |
| Data | 3,630 students with a final outcome. The 794 *Enrolled* students are held aside for live scoring |
| Features (28) | demographics, admission data, financial flags, **semester-1** results, macro indicators. Semester-2 data is excluded on purpose |
| Pre-processing | median / mode imputation, standard scaling, one-hot encoding, `class_weight="balanced"` |
| Split | 80/20, stratified, random_state = 42 |
| Metrics | accuracy, precision, **recall** (the priority: catching real dropouts), F1, ROC-AUC, confusion matrix |

**Results** (test set: 726 students, 284 dropouts; data read from `dw.vw_ML_Dataset`):

| Model | Accuracy | Precision | Recall | F1 | ROC-AUC |
|---|---|---|---|---|---|
| Logistic Regression | 0.880 | 0.823 | **0.884** | 0.852 | **0.946** |
| Decision Tree | **0.886** | **0.843** | 0.870 | **0.856** | 0.932 |

The two models perform almost equally well. The **Decision Tree was selected** because it has the best F1 and accuracy and because its rules can be explained to advisors in plain language ("a student who passed fewer than half of their S1 units *and* has overdue fees…"). Its confusion matrix on the test set: 247 dropouts caught, 37 missed, 46 false alarms, 396 correct "safe" predictions.

![Confusion matrices and ROC curves](img/ml_confusion_roc.png)

**What drives the prediction.** In the decision tree, the share of semester-1 units passed accounts for 80% of the importance, followed by whether tuition is up to date (11%) and the number of S1 units approved (5%). The logistic-regression coefficients agree: S1 approval rate, S1 units approved and fees up to date are the strongest protective factors.

![Top drivers (logistic regression)](img/ml_top_drivers_logreg.png)

![Decision tree (top levels)](img/ml_decision_tree.png)

**Predictions and what they mean.** The selected model scored the 794 currently enrolled students: **254 are High risk** (probability ≥ 0.70), 215 Medium (0.40–0.70) and 325 Low. These students appear on the dashboard's action list, sorted by probability, together with their course and risk band, so an advisor knows whom to call first. With the stated assumptions (€697 tuition, 2 years lost, €150 per intervention, 25% success), contacting the flagged students puts €590K of revenue at risk in view and gives a **net benefit of about €45K (ROI ≈ 118%)**. On the test set the same calculation gives €42K, so the result is stable.

## 8. Key Findings, Insights & Recommendations

Findings from the data (all 4,424 students):

| Factor | Dropout rate |
|---|---|
| **Overall** | **32.1%** |
| Tuition fees **overdue** vs up to date | **86.5%** vs 24.8% |
| Debtor vs not | 62.0% vs 28.3% |
| Scholarship holder vs not | **12.2%** vs 38.7% |
| Passed **0%** of S1 units / <50% / 50–99% / 100% | **91.6%** / 72.9% / 28.4% / 8.7% |
| Age at entry ≤19 / 20–22 / 23–25 / 26–30 / 31+ | 21.0% / 25.9% / 43.4% / 59.8% / 53.6% |
| Evening vs daytime attendance | 42.9% vs 30.8% |
| Male vs female | 45.1% vs 25.1% |
| Highest-dropout courses (n ≥ 100) | Equinculture 55.3%, Informatics Engineering 54.1%, Management (evening) 50.7% |
| Lowest-dropout course | Nursing 15.4% |

**Insights**
1. **Money is the strongest early signal.** Students with overdue fees drop out at 3.5× the rate of those who are paid up. Scholarship holders drop out at a third of the rate of non-holders.
2. **The first semester decides a lot.** A student who passes none of their S1 units has a 92% chance of dropping out, and the institution knows this months before the student leaves.
3. **Mature and evening students are under-supported.** Dropout more than doubles after age 25, and evening programmes run 12 percentage points above daytime ones.
4. **The problem is concentrated.** Three courses have dropout rates above 50%, while Nursing, the largest course, is at 15%.

**Recommendations**
1. **Deploy the early-warning list each semester.** Advisors contact every High-risk student within two weeks of semester-1 grades being published.
2. **Link the finance office to academic advising.** An overdue fee should trigger a support conversation (instalment plan, emergency grant) rather than only a reminder.
3. **Expand need-based scholarships**, targeted at students the model flags as high-risk who also have financial flags.
4. **Run a semester-1 academic rescue programme** (tutoring, a reduced course load) for students who have passed fewer than 50% of their units.
5. **Offer tailored support for mature and evening students:** flexible deadlines, evening tutoring and peer mentoring.
6. **Review the curriculum of the three courses with dropout above 50%**, starting with Informatics Engineering and Equinculture.

**Limitations:** the data is observational, so the findings are correlations rather than causes. The financial figures depend on the stated assumptions. The data comes from one institution, so the model should be retrained on local data before it is used elsewhere.

## 9. References

1. Realinho, V., Vieira Martins, M., Machado, J., & Baptista, L. (2021). *Predict Students' Dropout and Academic Success* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5MC89
2. Martins, M. V., Tolledo, D., Machado, J., Baptista, L. M. T., & Realinho, V. (2021). Early prediction of student's performance in higher education: a case study. In *Trends and Applications in Information Systems and Technologies* (WorldCIST 2021). Springer.
3. Microsoft Learn – SQL Server Integration Services documentation.
4. Microsoft Learn – DAX reference.
5. Pedregosa et al. (2011). Scikit-learn: Machine Learning in Python. *JMLR* 12, 2825–2830.
