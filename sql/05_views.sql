/* =====================================================================
   05 - Views
   dw.vw_ML_Dataset : one row per student, ONLY features known at the
                      end of the 1st semester (early-warning design; the
                      2nd semester is deliberately excluded to avoid
                      information the institution would not yet have).
   ===================================================================== */
USE EduGuardDW;
GO
CREATE OR ALTER VIEW dw.vw_ML_Dataset
AS
SELECT
    s.StudentID,
    s.Gender,
    s.AgeAtEnrollment,
    s.MaritalStatus,
    s.IsDisplaced,
    s.HasSpecialNeeds,
    s.IsInternational,
    s.IsFirstGeneration,
    s.ParentsHighestEducation,
    c.CourseName,
    c.School,
    fe.AttendanceType,
    am.ModeGroup                       AS ApplicationModeGroup,
    fe.ApplicationOrder,
    pq.EducationLevel                  AS PrevQualLevel,
    fe.PrevQualGrade,
    fe.AdmissionGrade,
    CASE fp.IsDebtor        WHEN 'Yes' THEN 1 WHEN 'No' THEN 0 END AS IsDebtor,
    CASE fp.TuitionUpToDate WHEN 'Yes' THEN 1 WHEN 'No' THEN 0 END AS TuitionUpToDate,
    CASE fp.IsScholarship   WHEN 'Yes' THEN 1 WHEN 'No' THEN 0 END AS IsScholarship,
    sp.UnitsCredited                   AS S1_UnitsCredited,
    sp.UnitsEnrolled                   AS S1_UnitsEnrolled,
    sp.UnitsEvaluated                  AS S1_UnitsEvaluated,
    sp.UnitsApproved                   AS S1_UnitsApproved,
    sp.UnitsWithoutEval                AS S1_UnitsWithoutEval,
    sp.AvgGrade                        AS S1_AvgGrade,
    CAST(sp.UnitsApproved AS DECIMAL(9,4)) / NULLIF(sp.UnitsEnrolled,0) AS S1_ApprovalRate,
    fe.UnemploymentRate,
    fe.InflationRate,
    fe.GDP,
    o.Outcome
FROM dw.FactEnrollment fe
JOIN dw.DimStudent            s  ON s.StudentKey = fe.StudentKey
JOIN dw.DimCourse             c  ON c.CourseKey = fe.CourseKey
JOIN dw.DimApplicationMode    am ON am.ApplicationModeKey = fe.ApplicationModeKey
JOIN dw.DimPrevQualification  pq ON pq.PrevQualKey = fe.PrevQualKey
JOIN dw.DimFinancialProfile   fp ON fp.FinancialProfileKey = fe.FinancialProfileKey
JOIN dw.DimOutcome            o  ON o.OutcomeKey = fe.OutcomeKey
LEFT JOIN dw.FactSemesterPerformance sp ON sp.StudentKey = fe.StudentKey AND sp.SemesterKey = 1;
GO
