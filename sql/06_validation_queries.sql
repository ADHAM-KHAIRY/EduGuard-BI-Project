/* =====================================================================
   06 - Validation queries: run after the SSIS package; paste the
        results into the report (ETL section) as evidence of data quality.
   ===================================================================== */
USE EduGuardDW;
GO
-- 1. Row counts per layer (expected: 4,424 students, 8,848 semester rows)
SELECT 'stg.Student'          AS TableName, COUNT(*) AS Rows FROM stg.Student
UNION ALL SELECT 'stg.Admission',          COUNT(*) FROM stg.Admission
UNION ALL SELECT 'stg.AcademicRecord',     COUNT(*) FROM stg.AcademicRecord
UNION ALL SELECT 'stg.Finance',            COUNT(*) FROM stg.Finance
UNION ALL SELECT 'stg.Outcome',            COUNT(*) FROM stg.Outcome
UNION ALL SELECT 'dw.DimStudent',          COUNT(*) FROM dw.DimStudent
UNION ALL SELECT 'dw.FactEnrollment',      COUNT(*) FROM dw.FactEnrollment
UNION ALL SELECT 'dw.FactSemesterPerformance', COUNT(*) FROM dw.FactSemesterPerformance
UNION ALL SELECT 'dw.FactDropoutRisk',     COUNT(*) FROM dw.FactDropoutRisk
UNION ALL SELECT 'etl.RejectedRows',       COUNT(*) FROM etl.RejectedRows;

-- 2. No duplicate business keys survived
SELECT StudentID, COUNT(*) AS n FROM dw.DimStudent GROUP BY StudentID HAVING COUNT(*) > 1;

-- 3. Standardised categorical values (each should show only clean labels)
SELECT Gender, COUNT(*) FROM dw.DimStudent GROUP BY Gender;
SELECT MaritalStatus, COUNT(*) FROM dw.DimStudent GROUP BY MaritalStatus;
SELECT AttendanceType, COUNT(*) FROM dw.FactEnrollment GROUP BY AttendanceType;
SELECT o.Outcome, COUNT(*) FROM dw.FactEnrollment f JOIN dw.DimOutcome o ON o.OutcomeKey = f.OutcomeKey GROUP BY o.Outcome;

-- 4. Range checks (should return 0 rows)
SELECT * FROM dw.FactEnrollment WHERE AdmissionGrade NOT BETWEEN 0 AND 200;
SELECT * FROM dw.DimStudent     WHERE AgeAtEnrollment NOT BETWEEN 15 AND 80;
SELECT * FROM dw.FactSemesterPerformance WHERE AvgGrade NOT BETWEEN 0 AND 20;

-- 5. Missing values handled (NULLs kept on purpose, Unknown members used)
SELECT SUM(IIF(AgeAtEnrollment IS NULL,1,0)) AS MissingAge FROM dw.DimStudent;
SELECT SUM(IIF(AdmissionGrade  IS NULL,1,0)) AS MissingAdmissionGrade FROM dw.FactEnrollment;
SELECT SUM(IIF(FinancialProfileKey = -1,1,0)) AS UnknownFinance FROM dw.FactEnrollment;

-- 6. Rejected rows by reason
SELECT SourceFile, RejectReason, COUNT(*) AS n FROM etl.RejectedRows GROUP BY SourceFile, RejectReason ORDER BY n DESC;

-- 7. Headline business numbers (cross-check against the Power BI cards)
SELECT COUNT(*) AS Students,
       SUM(CAST(IsDropout AS INT)) AS Dropouts,
       CAST(100.0 * SUM(CAST(IsDropout AS INT)) / COUNT(*) AS DECIMAL(5,2)) AS DropoutRatePct
FROM dw.FactEnrollment;

SELECT fp.FinancialStatus, COUNT(*) AS Students,
       CAST(100.0 * AVG(CAST(fe.IsDropout AS FLOAT)) AS DECIMAL(5,1)) AS DropoutRatePct
FROM dw.FactEnrollment fe JOIN dw.DimFinancialProfile fp ON fp.FinancialProfileKey = fe.FinancialProfileKey
GROUP BY fp.FinancialStatus ORDER BY DropoutRatePct DESC;

SELECT * FROM etl.LoadLog ORDER BY LogID DESC;
