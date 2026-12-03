/* =====================================================================
   04 - Load procedures (called by SSIS "Execute SQL Task"s)
     dw.usp_LoadDimensions   staging -> dimensions   (full refresh)
     dw.usp_LoadFacts        staging -> fact tables  (full refresh)
     dw.usp_LoadPredictions  ML output -> dw.FactDropoutRisk
   Cleaning happens in SSIS; these procedures only conform keys,
   apply surrogate keys / Unknown members, and guard against duplicates.
   ===================================================================== */
USE EduGuardDW;
GO

CREATE OR ALTER PROCEDURE dw.usp_LoadDimensions
AS
BEGIN
    SET NOCOUNT ON; SET XACT_ABORT ON;
    BEGIN TRAN;

    -- full refresh: facts first (FK order), then dimensions
    DELETE FROM dw.FactDropoutRisk;
    DELETE FROM dw.FactSemesterPerformance;
    DELETE FROM dw.FactEnrollment;
    DELETE FROM dw.DimStudent;
    DELETE FROM dw.DimNationality;   DELETE FROM dw.DimParentQualification;
    DELETE FROM dw.DimCourse;        DELETE FROM dw.DimApplicationMode;
    DELETE FROM dw.DimPrevQualification; DELETE FROM dw.DimFinancialProfile;
    DELETE FROM dw.DimOutcome;       DELETE FROM dw.DimSemester;

    /* --- static dimensions --- */
    INSERT dw.DimOutcome (OutcomeKey, Outcome, IsDropout, IsFinal, SortOrder) VALUES
        (-1,'Unknown',0,0,9), (1,'Dropout',1,1,1), (2,'Enrolled',0,0,2), (3,'Graduate',0,1,3);

    INSERT dw.DimSemester (SemesterKey, SemesterName) VALUES (1,'1st Semester'), (2,'2nd Semester');

    INSERT dw.DimFinancialProfile (FinancialProfileKey, IsDebtor, TuitionUpToDate, IsScholarship, FinancialStatus)
    VALUES (-1,'Unknown','Unknown','Unknown','Unknown');
    INSERT dw.DimFinancialProfile (FinancialProfileKey, IsDebtor, TuitionUpToDate, IsScholarship, FinancialStatus)
    SELECT d.v*4 + t.v*2 + s.v + 1,
           IIF(d.v=1,'Yes','No'), IIF(t.v=1,'Yes','No'), IIF(s.v=1,'Yes','No'),
           CASE WHEN d.v=1 AND t.v=0 THEN 'Debtor & fees overdue'
                WHEN t.v=0           THEN 'Fees overdue'
                WHEN d.v=1           THEN 'Debtor, fees paid'
                ELSE                      'Good standing' END
    FROM (VALUES(0),(1)) d(v) CROSS JOIN (VALUES(0),(1)) t(v) CROSS JOIN (VALUES(0),(1)) s(v);

    /* --- reference dimensions --- */
    INSERT dw.DimNationality VALUES (-1,'Unknown','Unknown');
    INSERT dw.DimNationality SELECT DISTINCT NationalityCode, Nationality, Region FROM stg.RefNationality;

    INSERT dw.DimParentQualification VALUES (-1,'Unknown','Unknown',0);
    INSERT dw.DimParentQualification
    SELECT DISTINCT QualCode, QualName, EducationLevel,
           CASE EducationLevel WHEN 'Primary or less' THEN 1 WHEN 'Basic' THEN 2
                               WHEN 'Secondary' THEN 3 WHEN 'Higher' THEN 4 ELSE 0 END
    FROM stg.RefParentQualification;

    INSERT dw.DimCourse VALUES (-1,'Unknown','Unknown');
    INSERT dw.DimCourse SELECT DISTINCT CourseCode, CourseName, School FROM stg.RefCourse;

    INSERT dw.DimApplicationMode VALUES (-1,'Unknown','Unknown');
    INSERT dw.DimApplicationMode SELECT DISTINCT ModeCode, ModeName, ModeGroup FROM stg.RefApplicationMode;

    INSERT dw.DimPrevQualification VALUES (-1,'Unknown','Unknown');
    INSERT dw.DimPrevQualification SELECT DISTINCT QualCode, QualName, EducationLevel FROM stg.RefPrevQualification;

    /* --- student dimension (de-duplicated, conformed) --- */
    ;WITH s AS (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY StudentID ORDER BY (SELECT NULL)) AS rn
        FROM stg.Student
    )
    INSERT dw.DimStudent (StudentID, Gender, AgeAtEnrollment, AgeBand, AgeBandSort, MaritalStatus,
                          NationalityKey, MotherQualKey, FatherQualKey, ParentsHighestEducation,
                          IsFirstGeneration, IsDisplaced, HasSpecialNeeds, IsInternational)
    SELECT s.StudentID,
           ISNULL(s.Gender,'Unknown'),
           s.AgeAtEnrollment,
           CASE WHEN s.AgeAtEnrollment IS NULL THEN 'Unknown'
                WHEN s.AgeAtEnrollment <= 19 THEN '17-19'
                WHEN s.AgeAtEnrollment <= 22 THEN '20-22'
                WHEN s.AgeAtEnrollment <= 25 THEN '23-25'
                WHEN s.AgeAtEnrollment <= 30 THEN '26-30'
                WHEN s.AgeAtEnrollment <= 40 THEN '31-40' ELSE '41+' END,
           CASE WHEN s.AgeAtEnrollment IS NULL THEN 9
                WHEN s.AgeAtEnrollment <= 19 THEN 1 WHEN s.AgeAtEnrollment <= 22 THEN 2
                WHEN s.AgeAtEnrollment <= 25 THEN 3 WHEN s.AgeAtEnrollment <= 30 THEN 4
                WHEN s.AgeAtEnrollment <= 40 THEN 5 ELSE 6 END,
           ISNULL(s.MaritalStatus,'Unknown'),
           ISNULL(n.NationalityKey,-1),
           ISNULL(mq.ParentQualKey,-1),
           ISNULL(fq.ParentQualKey,-1),
           CASE WHEN ISNULL(mq.EducationRank,0) >= ISNULL(fq.EducationRank,0)
                THEN ISNULL(mq.EducationLevel,'Unknown') ELSE fq.EducationLevel END,
           IIF(ISNULL(mq.EducationRank,0) < 4 AND ISNULL(fq.EducationRank,0) < 4, 1, 0),
           ISNULL(s.IsDisplaced,0), ISNULL(s.HasSpecialNeeds,0), ISNULL(s.IsInternational,0)
    FROM s
    LEFT JOIN dw.DimNationality         n  ON n.NationalityKey = s.NationalityCode
    LEFT JOIN dw.DimParentQualification mq ON mq.ParentQualKey = s.MotherQualCode
    LEFT JOIN dw.DimParentQualification fq ON fq.ParentQualKey = s.FatherQualCode
    WHERE s.rn = 1;

    INSERT etl.LoadLog (PackageName, StepName, RowsAffected) VALUES ('EduGuard_ETL','Load DimStudent',@@ROWCOUNT);
    COMMIT;
END
GO

CREATE OR ALTER PROCEDURE dw.usp_LoadFacts
AS
BEGIN
    SET NOCOUNT ON; SET XACT_ABORT ON;
    BEGIN TRAN;
    DELETE FROM dw.FactSemesterPerformance;
    DELETE FROM dw.FactEnrollment;

    ;WITH a AS (SELECT *, ROW_NUMBER() OVER (PARTITION BY StudentID ORDER BY (SELECT NULL)) rn FROM stg.Admission),
          f AS (SELECT *, ROW_NUMBER() OVER (PARTITION BY StudentID ORDER BY (SELECT NULL)) rn FROM stg.Finance),
          o AS (SELECT *, ROW_NUMBER() OVER (PARTITION BY StudentID ORDER BY (SELECT NULL)) rn FROM stg.Outcome)
    INSERT dw.FactEnrollment (StudentKey, CourseKey, ApplicationModeKey, PrevQualKey, FinancialProfileKey,
                              OutcomeKey, AttendanceType, ApplicationOrder, PrevQualGrade, AdmissionGrade,
                              UnemploymentRate, InflationRate, GDP, IsDropout)
    SELECT ds.StudentKey,
           ISNULL(c.CourseKey,-1),
           ISNULL(am.ApplicationModeKey,-1),
           ISNULL(pq.PrevQualKey,-1),
           CASE WHEN f.IsDebtor IS NULL OR f.TuitionUpToDate IS NULL OR f.IsScholarship IS NULL THEN -1
                ELSE CAST(f.IsDebtor AS INT)*4 + CAST(f.TuitionUpToDate AS INT)*2 + CAST(f.IsScholarship AS INT) + 1 END,
           CASE o.FinalStatus WHEN 'Dropout' THEN 1 WHEN 'Enrolled' THEN 2 WHEN 'Graduate' THEN 3 ELSE -1 END,
           ISNULL(a.AttendanceType,'Unknown'),
           a.ApplicationOrder, a.PrevQualGrade, a.AdmissionGrade,
           a.UnemploymentRate, a.InflationRate, a.GDP,
           IIF(o.FinalStatus = 'Dropout', 1, 0)
    FROM a
    JOIN dw.DimStudent ds              ON ds.StudentID = a.StudentID
    LEFT JOIN f                        ON f.StudentID = a.StudentID AND f.rn = 1
    LEFT JOIN o                        ON o.StudentID = a.StudentID AND o.rn = 1
    LEFT JOIN dw.DimCourse c           ON c.CourseKey = a.CourseCode
    LEFT JOIN dw.DimApplicationMode am ON am.ApplicationModeKey = a.ApplicationModeCode
    LEFT JOIN dw.DimPrevQualification pq ON pq.PrevQualKey = a.PrevQualCode
    WHERE a.rn = 1;
    INSERT etl.LoadLog (PackageName, StepName, RowsAffected) VALUES ('EduGuard_ETL','Load FactEnrollment',@@ROWCOUNT);

    ;WITH r AS (SELECT *, ROW_NUMBER() OVER (PARTITION BY StudentID, SemesterNo ORDER BY (SELECT NULL)) rn
                FROM stg.AcademicRecord)
    INSERT dw.FactSemesterPerformance (StudentKey, SemesterKey, CourseKey, OutcomeKey, UnitsCredited,
                                       UnitsEnrolled, UnitsEvaluated, UnitsApproved, UnitsWithoutEval, AvgGrade)
    SELECT ds.StudentKey, r.SemesterNo, fe.CourseKey, fe.OutcomeKey,
           r.UnitsCredited, r.UnitsEnrolled, r.UnitsEvaluated, r.UnitsApproved, r.UnitsWithoutEval, r.AvgGrade
    FROM r
    JOIN dw.DimStudent ds     ON ds.StudentID = r.StudentID
    JOIN dw.FactEnrollment fe ON fe.StudentKey = ds.StudentKey
    WHERE r.rn = 1 AND r.SemesterNo IN (1,2);
    INSERT etl.LoadLog (PackageName, StepName, RowsAffected) VALUES ('EduGuard_ETL','Load FactSemesterPerformance',@@ROWCOUNT);

    COMMIT;
END
GO

CREATE OR ALTER PROCEDURE dw.usp_LoadPredictions
AS
BEGIN
    SET NOCOUNT ON; SET XACT_ABORT ON;
    BEGIN TRAN;
    DELETE FROM dw.FactDropoutRisk;

    ;WITH p AS (SELECT *, ROW_NUMBER() OVER (PARTITION BY StudentID ORDER BY (SELECT NULL)) rn FROM stg.DropoutPrediction)
    INSERT dw.FactDropoutRisk (StudentKey, CourseKey, DataSplit, ActualOutcome, DropoutProbability,
                               PredictedLabel, RiskBand, RiskBandSort, ModelName)
    SELECT ds.StudentKey, fe.CourseKey, p.DataSplit, NULLIF(p.ActualOutcome,''), p.DropoutProbability,
           p.PredictedLabel, p.RiskBand,
           CASE p.RiskBand WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END,
           p.ModelName
    FROM p
    JOIN dw.DimStudent ds     ON ds.StudentID = p.StudentID
    JOIN dw.FactEnrollment fe ON fe.StudentKey = ds.StudentKey
    WHERE p.rn = 1;
    INSERT etl.LoadLog (PackageName, StepName, RowsAffected) VALUES ('EduGuard_Predictions','Load FactDropoutRisk',@@ROWCOUNT);
    COMMIT;
END
GO
