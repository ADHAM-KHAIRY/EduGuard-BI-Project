# Raw Data – Data-Quality Issues and How the ETL Fixes Them

**Origin of the raw files.** The source dataset is UCI #697, *Predict Students' Dropout and Academic Success* (Realinho et al., 2021, CC BY 4.0). It comes as a single, already-coded table. To reproduce how this data really arrives from a higher-education institution's separate systems, `scripts/01_build_raw_extracts.ps1` does three things:
1. It splits the table into five operational extracts: Registry, Admissions, Academic Records, Finance and Outcomes.
2. It adds five reference (code → label) files built from the UCI variable documentation.
3. It introduces the data-quality problems listed below, using a fixed random seed of 42 so the files are reproducible.

The original numeric values are not altered. The only exceptions are the deliberate defects listed in the table, and the ETL repairs each one.

Counts were measured on the generated files.

| # | File | Issue | Rows affected | SSIS fix |
|---|---|---|---|---|
| 1 | all 5 extracts | StudentID written inconsistently: `stu00012`, ` STU00012 `, `STU-00012` | 175 / 119 / 290 / 117 / 134 | Derived Column `UPPER(REPLACE(TRIM(id),"-",""))` |
| 2 | students_registry | Exact duplicate records (re-exports) | 66 | Sort → *remove duplicate sort values* |
| 3 | students_registry | Gender in 8 spellings (`M`, `male`, `MALE`, `F`, `female`…) plus blanks | all rows; 28 blank | Derived Column mapping → `Male` / `Female` / NULL → `Unknown` |
| 4 | students_registry | Age missing | 36 | kept as NULL → AgeBand `Unknown`; median imputation in ML |
| 5 | students_registry | Age impossible (`0`, `-1`, `999`) | 17 | range rule 15–80 → NULL, logged to `etl.RejectedRows` |
| 6 | students_registry | Age stored as text (`"19 yrs"`) | 33 | `REPLACE(... ,"yrs","")` then cast to int |
| 7 | students_registry | Marital status in 22 spellings (case, trailing spaces, `Facto union` vs `De facto union`) | all rows | Derived Column mapping to 6 standard labels |
| 8 | admissions_export | Different format: semicolon-delimited, **decimal commas** (`131,5`) from a Portuguese-locale Excel export | all rows | Flat File connection Locale = pt-PT |
| 9 | admissions_export | Attendance in 8 spellings (`D`, `Day`, `daytime`, `EVENING`…) | all rows | first-letter rule → `Daytime` / `Evening` |
| 10 | admissions_export | Admission grade missing | 95 | NULL (not invented) |
| 11 | admissions_export | Admission grade > 200 (lost decimal separator, e.g. `1315`) | 14 | ÷10 when the result is plausible, else NULL |
| 12 | academic_records | Long format, with the semester written 8 ways (`1`, `S1`, `Sem 1`, `1st Semester`…) | all rows | `FINDSTRING` rule → SemesterNo 1/2 |
| 13 | academic_records | Double-submitted records | 65 | Sort on (StudentID, SemesterNo) → remove duplicates |
| 14 | academic_records | Grade blank or `N/A` | 91 + 39 | NULL |
| 15 | finance_status | Booleans in 10 spellings (`Yes`, `Y`, `1`, `TRUE`, `no`…) | all rows | Derived Column → DT_BOOL |
| 16 | finance_status | Students with no finance record | 26 | Unknown financial profile (key −1), so the student is kept |
| 17 | student_outcomes | Status in 11 spellings (`Drop-out`, `Graduated`, `ENROLLED `…) | all rows | `FINDSTRING` on DROP / GRAD / ENROL |
| 18 | all | Codes instead of labels (course 9500 = Nursing…) | – | Reference files → dimension tables (integration) |

**Expected result after the ETL:** 4,424 unique students in `dw.DimStudent` and `dw.FactEnrollment`, and 8,848 rows in `dw.FactSemesterPerformance`.
