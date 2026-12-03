# EduGuard: Student Dropout Early-Warning System
Business Intelligence course team project · Domain: **Education** · 6 members

**Problem:** 32% of the students at a Portuguese higher-education institution drop out. This project explains why, and predicts which *currently enrolled* students are at risk after their 1st semester, so that advisors can intervene in time.

**Pipeline:** raw CSVs → **SSIS** → **SQL Server** star schema → **Power BI** → **ML (Python)** → predictions loaded back by SSIS → Power BI early-warning page

## Folder structure
```
data/source_uci/        original UCI dataset (data.csv) - cite it, do not edit
data/raw/               the 10 messy source files the ETL reads
data/ml_output/         dropout_predictions.csv + model_metrics.json (written by the notebook)
sql/01..06              database, staging, star schema, load procedures, ML view, validation
sql/backup/EduGuardDW.bak           full backup of the loaded warehouse
ssis/EduGuard_SSIS/     SSIS project: EduGuard_ETL.dtsx, EduGuard_LoadPredictions.dtsx, .dtproj, .ispac
ssis/generator/         C# generator that builds the packages (build.ps1, make_project.ps1)
ssis/SSIS_Build_Guide.md            what every SSIS component does / how to rebuild by hand
powerbi/EduGuard/       Power BI project (EduGuard.pbip: model in TMDL, report in PBIR)
powerbi/PowerBI_Dashboard_Guide.md  DAX measures and page designs
ml/EduGuard_Dropout_Model.ipynb     classification notebook (saved with outputs)
docs/EduGuard_Project_Report.pdf    final report (source: docs/Project_Report.md)
docs/Data_Quality_Issues.md         every data problem and its fix
docs/img/               dashboard screenshots, ML charts, star schema and ETL diagrams
scripts/01..05          raw-extract generator, notebook builder, PBIP generator, diagrams, report -> PDF
```

## Run order (everything below has been run once and works)
1. **SQL:** run `sql/01` → `sql/05` (or restore `sql/backup/EduGuardDW.bak`).
2. **SSIS:** run `ssis/EduGuard_SSIS/EduGuard_ETL.dtsx` (Visual Studio, or `DTExec` - see the SSIS guide).
3. **SQL:** run `sql/06_validation_queries.sql`: 4,424 students, 8,848 semester rows, dropout rate 32.1%.
4. **ML:** run all cells of `ml/EduGuard_Dropout_Model.ipynb` (reads `dw.vw_ML_Dataset`, writes `data/ml_output/`).
5. **SSIS:** run `EduGuard_LoadPredictions.dtsx` (1,520 rows → `dw.FactDropoutRisk`).
6. **Power BI:** open `powerbi/EduGuard/EduGuard.pbip`, click **Refresh** (Windows credentials), then **File → Save as → `powerbi/EduGuard.pbix`**.
7. **Report:** edit `docs/Project_Report.md` (team names!) and run `python scripts/05_report_to_pdf.py`.

## Suggested work split (6 members)
| Member | Owns | Deliverable |
|---|---|---|
| 1 | Database: run SQL 01–06, ER diagram, database section of the report | SQL scripts + backup (.bak) |
| 2 | SSIS: reference data flows, Students + Outcomes flows, control flow | EduGuard_ETL.dtsx |
| 3 | SSIS: Admissions, Academic Records and Finance flows, predictions package, rejects logging | EduGuard_ETL.dtsx, EduGuard_LoadPredictions.dtsx |
| 4 | Power BI: model, DAX measures, pages 1–2 | .pbix |
| 5 | Power BI: pages 3–5, what-if parameters, theme, final polish | .pbix |
| 6 | ML notebook, interpreting the results, report editing and the PDF | .ipynb + final PDF |

Everyone should be able to explain the whole pipeline in the presentation.

## Submission checklist
- [x] `EduGuard_ETL.dtsx`, `EduGuard_LoadPredictions.dtsx` (`ssis/EduGuard_SSIS/`)
- [x] SQL scripts (`sql/`) and `sql/backup/EduGuardDW.bak`
- [x] `EduGuard.pbix` (`powerbi/EduGuard.pbix`)
- [x] `EduGuard_Dropout_Model.ipynb` (saved **with outputs**)
- [x] Original dataset files (`data/source_uci/`, `data/raw/`)
- [x] Final report PDF (`docs/EduGuard_Project_Report.pdf`)

## Dataset
Realinho, V., Vieira Martins, M., Machado, J., & Baptista, L. (2021). *Predict Students' Dropout and Academic Success* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5MC89 (CC BY 4.0).
