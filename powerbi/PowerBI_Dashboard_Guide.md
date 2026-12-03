# EduGuard – Power BI Dashboard Guide

## 1. Connect

*Get Data → SQL Server* → Server = your instance, Database = `EduGuardDW`, mode **Import**.
Select every table in the `dw` schema: the 9 dimensions and 3 facts. Do **not** import the staging tables.
*View → Themes → Browse for themes* → `powerbi/EduGuard_theme.json`.

## 2. Model (Model view)

Every relationship is **many-to-one**, with **single** filter direction (dimension → fact).

| From (many) | To (one) | Notes |
|---|---|---|
| FactEnrollment[StudentKey] | DimStudent[StudentKey] | |
| FactEnrollment[CourseKey] | DimCourse[CourseKey] | |
| FactEnrollment[ApplicationModeKey] | DimApplicationMode[ApplicationModeKey] | |
| FactEnrollment[PrevQualKey] | DimPrevQualification[PrevQualKey] | |
| FactEnrollment[FinancialProfileKey] | DimFinancialProfile[FinancialProfileKey] | |
| FactEnrollment[OutcomeKey] | DimOutcome[OutcomeKey] | |
| FactSemesterPerformance[StudentKey] | DimStudent[StudentKey] | |
| FactSemesterPerformance[SemesterKey] | DimSemester[SemesterKey] | |
| FactSemesterPerformance[CourseKey] | DimCourse[CourseKey] | |
| FactSemesterPerformance[OutcomeKey] | DimOutcome[OutcomeKey] | |
| FactDropoutRisk[StudentKey] | DimStudent[StudentKey] | |
| FactDropoutRisk[CourseKey] | DimCourse[CourseKey] | |
| DimStudent[NationalityKey] | DimNationality[NationalityKey] | snowflake |
| DimStudent[MotherQualKey] | DimParentQualification[ParentQualKey] | snowflake, **active** |
| DimStudent[FatherQualKey] | DimParentQualification[ParentQualKey] | snowflake, **inactive** (use `USERELATIONSHIP`) |

Housekeeping:
- Hide every key column (right-click → *Hide in report view*).
- Sort `DimStudent[AgeBand]` by `AgeBandSort`, `DimOutcome[Outcome]` by `SortOrder`, and `FactDropoutRisk[RiskBand]` by `RiskBandSort`.
- Format `FactDropoutRisk[DropoutProbability]` as a percentage.
- Create an empty table called **`_Measures`** (*Enter data* → OK) to hold all the measures.

**Screenshot the Model view for the report.** It shows the star schema with the snowflake branches.

## 3. What-if parameters (Modeling → New parameter → Numeric range)

| Parameter | Min | Max | Step | Default |
|---|---|---|---|---|
| Annual Tuition | 300 | 2000 | 50 | 697 |
| Years Lost | 1 | 3 | 1 | 2 |
| Intervention Cost | 0 | 500 | 25 | 150 |
| Intervention Success | 0 | 0.6 | 0.05 | 0.25 |

Each one creates a table and a `… Value` measure, for example `[Annual Tuition Value]`. These are the **assumptions** used in the business-value calculations. Say so in the report.

## 4. DAX measures

```DAX
// ---------- Core KPIs ----------
Total Students = COUNTROWS ( FactEnrollment )

Dropouts       = CALCULATE ( [Total Students], DimOutcome[Outcome] = "Dropout" )
Graduates      = CALCULATE ( [Total Students], DimOutcome[Outcome] = "Graduate" )
Still Enrolled = CALCULATE ( [Total Students], DimOutcome[Outcome] = "Enrolled" )

Dropout Rate    = DIVIDE ( [Dropouts], [Total Students] )
Graduation Rate = DIVIDE ( [Graduates], [Total Students] )

// Dropout rate among students whose outcome is final (fairer for recent cohorts)
Dropout Rate (Completed) = DIVIDE ( [Dropouts], [Dropouts] + [Graduates] )

Overall Dropout Rate = CALCULATE ( [Dropout Rate], REMOVEFILTERS () )

Dropout Rate vs Overall (pp) = ( [Dropout Rate] - [Overall Dropout Rate] ) * 100

Course Dropout Rank =
RANKX ( ALL ( DimCourse[CourseName] ), [Dropout Rate], , DESC, DENSE )

Avg Admission Grade = AVERAGE ( FactEnrollment[AdmissionGrade] )
Avg Age at Enrollment = AVERAGE ( DimStudent[AgeAtEnrollment] )

// ---------- Academic performance ----------
Units Enrolled = SUM ( FactSemesterPerformance[UnitsEnrolled] )
Units Approved = SUM ( FactSemesterPerformance[UnitsApproved] )
Approval Rate  = DIVIDE ( [Units Approved], [Units Enrolled] )

S1 Approval Rate = CALCULATE ( [Approval Rate], DimSemester[SemesterKey] = 1 )
S2 Approval Rate = CALCULATE ( [Approval Rate], DimSemester[SemesterKey] = 2 )

Avg Grade    = AVERAGE ( FactSemesterPerformance[AvgGrade] )
Avg Grade S1 = CALCULATE ( [Avg Grade], DimSemester[SemesterKey] = 1 )
Avg Grade S2 = CALCULATE ( [Avg Grade], DimSemester[SemesterKey] = 2 )
Grade Change S1 to S2 = [Avg Grade S2] - [Avg Grade S1]

Students Failing All S1 Units =
CALCULATE (
    DISTINCTCOUNT ( FactSemesterPerformance[StudentKey] ),
    DimSemester[SemesterKey] = 1,
    FactSemesterPerformance[UnitsEnrolled] > 0,
    FactSemesterPerformance[UnitsApproved] = 0
)

// ---------- Financial & social ----------
Students Fees Overdue = CALCULATE ( [Total Students], DimFinancialProfile[TuitionUpToDate] = "No" )
% Fees Overdue = DIVIDE ( [Students Fees Overdue], [Total Students] )

Dropout Rate - Fees Overdue  = CALCULATE ( [Dropout Rate], DimFinancialProfile[TuitionUpToDate] = "No" )
Dropout Rate - Fees Paid     = CALCULATE ( [Dropout Rate], DimFinancialProfile[TuitionUpToDate] = "Yes" )
Dropout Rate - Scholarship   = CALCULATE ( [Dropout Rate], DimFinancialProfile[IsScholarship] = "Yes" )
Dropout Rate - No Scholarship= CALCULATE ( [Dropout Rate], DimFinancialProfile[IsScholarship] = "No" )
Dropout Rate - First Gen     = CALCULATE ( [Dropout Rate], DimStudent[IsFirstGeneration] = TRUE () )

// Father's education uses the inactive relationship
Students by Father Education =
CALCULATE ( [Total Students],
            USERELATIONSHIP ( DimStudent[FatherQualKey], DimParentQualification[ParentQualKey] ) )

Revenue Lost to Dropout = [Dropouts] * [Annual Tuition Value] * [Years Lost Value]

// ---------- Early warning (ML output) ----------
Enrolled Students Scored =
CALCULATE ( COUNTROWS ( FactDropoutRisk ), FactDropoutRisk[DataSplit] = "Enrolled" )

High Risk Students =
CALCULATE ( [Enrolled Students Scored], FactDropoutRisk[RiskBand] = "High" )

Medium Risk Students =
CALCULATE ( [Enrolled Students Scored], FactDropoutRisk[RiskBand] = "Medium" )

% High Risk = DIVIDE ( [High Risk Students], [Enrolled Students Scored] )

Avg Dropout Probability =
CALCULATE ( AVERAGE ( FactDropoutRisk[DropoutProbability] ), FactDropoutRisk[DataSplit] = "Enrolled" )

Expected Dropouts (Enrolled) =
SUMX ( FILTER ( FactDropoutRisk, FactDropoutRisk[DataSplit] = "Enrolled" ),
       FactDropoutRisk[DropoutProbability] )

Revenue at Risk = [Expected Dropouts (Enrolled)] * [Annual Tuition Value] * [Years Lost Value]

Expected Students Retained =
SUMX ( FILTER ( FactDropoutRisk,
                FactDropoutRisk[DataSplit] = "Enrolled" && FactDropoutRisk[RiskBand] = "High" ),
       FactDropoutRisk[DropoutProbability] ) * [Intervention Success Value]

Intervention Cost = [High Risk Students] * [Intervention Cost Value]
Revenue Retained  = [Expected Students Retained] * [Annual Tuition Value] * [Years Lost Value]
Net Benefit of Early Warning = [Revenue Retained] - [Intervention Cost]
ROI of Early Warning = DIVIDE ( [Net Benefit of Early Warning], [Intervention Cost] )

// ---------- Model quality (computed on the held-out test set) ----------
Test Students = CALCULATE ( COUNTROWS ( FactDropoutRisk ), FactDropoutRisk[DataSplit] = "Test" )

Correct Predictions =
CALCULATE ( COUNTROWS ( FactDropoutRisk ),
            FILTER ( FactDropoutRisk,
                     FactDropoutRisk[DataSplit] = "Test"
                         && FactDropoutRisk[PredictedLabel] = FactDropoutRisk[ActualOutcome] ) )

Model Accuracy = DIVIDE ( [Correct Predictions], [Test Students] )

True Positives =
CALCULATE ( COUNTROWS ( FactDropoutRisk ), FactDropoutRisk[DataSplit] = "Test",
            FactDropoutRisk[ActualOutcome] = "Dropout", FactDropoutRisk[PredictedLabel] = "Dropout" )

Actual Dropouts (Test) =
CALCULATE ( COUNTROWS ( FactDropoutRisk ), FactDropoutRisk[DataSplit] = "Test",
            FactDropoutRisk[ActualOutcome] = "Dropout" )

Model Recall = DIVIDE ( [True Positives], [Actual Dropouts (Test)] )

// ---------- Formatting helpers ----------
Risk Colour =
SWITCH ( TRUE (),
    SELECTEDVALUE ( FactDropoutRisk[RiskBand] ) = "High",   "#C0392B",
    SELECTEDVALUE ( FactDropoutRisk[RiskBand] ) = "Medium", "#E67E22",
    "#27AE60" )

Dropout Rate Colour =
IF ( [Dropout Rate] > [Overall Dropout Rate], "#C0392B", "#2E86AB" )

Page Title Overview =
"Student Outcomes – " & IF ( ISFILTERED ( DimCourse[School] ),
                             SELECTEDVALUE ( DimCourse[School], "Multiple schools" ),
                             "All schools" )
```

Format the rate measures as **Percentage (1 decimal place)** and the revenue measures as **Currency €, 0 decimal places**.

## 5. Report pages

Add these slicers to every page with **Sync slicers**: `DimCourse[School]`, `DimCourse[CourseName]`, `FactEnrollment[AttendanceType]`, `DimStudent[Gender]`, `DimStudent[AgeBand]`.

### Page 1 – Executive Overview: *"How big is the dropout problem, and where is it?"*
- Cards: Total Students · Dropout Rate · Graduation Rate · Still Enrolled · Revenue Lost to Dropout
- Donut: Total Students by DimOutcome[Outcome]
- Clustered bar: Dropout Rate by CourseName, sorted descending, with conditional colour from `[Dropout Rate Colour]`. Add a constant line at the overall rate.
- 100% stacked bar: School × Outcome
- Title text box bound to `[Page Title Overview]`

### Page 2 – Academic Performance: *"Does early academic struggle predict dropout?"*
- Clustered column: S1 Approval Rate and S2 Approval Rate by Outcome
- Scatter: one point per CourseName. X = Avg Grade S1, Y = Dropout Rate, size = Total Students.
- Card: Students Failing All S1 Units
- Matrix: CourseName × Semester → Approval Rate, Avg Grade (with conditional formatting)
- Line: Avg Grade by Semester, legend = Outcome. Dropouts' grades collapse in semester 2.

### Page 3 – Financial & Social Factors: *"Who is vulnerable outside the classroom?"*
- Bar: Dropout Rate by DimFinancialProfile[FinancialStatus]
- Multi-row card: Dropout Rate – Fees Overdue / Fees Paid / Scholarship / No Scholarship / First Gen
- Column: Dropout Rate by AgeBand
- Column: Dropout Rate by DimStudent[ParentsHighestEducation]
- Line: Dropout Rate by FactEnrollment[UnemploymentRate] (macro-economic context)
- Map or bar: students by DimNationality[Region]

### Page 4 – Admissions: *"Can we see risk at the door?"*
- Column: Dropout Rate by ApplicationOrder (1st choice compared with later choices)
- Bar: Dropout Rate by DimApplicationMode[ModeGroup]
- Bar: Dropout Rate by DimPrevQualification[EducationLevel]
- Histogram-style column: Total Students by admission grade bins (*right-click AdmissionGrade → New group → bin size 10*), legend = Outcome

### Page 5 – Early-Warning System (ML): *"Who should advisors call this week?"*
- Cards: Enrolled Students Scored · High Risk Students · % High Risk · Revenue at Risk · Net Benefit of Early Warning · ROI
- Cards (model quality): Model Accuracy · Model Recall · `FactDropoutRisk[ModelName]`
- Stacked bar: Enrolled Students Scored by CourseName, legend = RiskBand
- **Table: the advisor action list.** Filter `DataSplit = Enrolled`, sort by DropoutProbability descending. Columns: StudentID, CourseName, DropoutProbability (data bars), RiskBand (background colour from `[Risk Colour]`), FinancialStatus, S1 Approval Rate.
- What-if slicers: Annual Tuition, Years Lost, Intervention Cost, Intervention Success. Changing them updates Net Benefit live, which is good to demo in the presentation.

### Optional – Drill-through page "Student Profile"
Drill-through field: DimStudent[StudentID]. Show the student's demographics, both semesters' results, financial status and risk score.

## 6. Screenshots for the report
One per page, plus the Model view and the DAX of 5–6 key measures (Dropout Rate, S1 Approval Rate, Revenue at Risk, Net Benefit, Model Recall, Course Dropout Rank).
