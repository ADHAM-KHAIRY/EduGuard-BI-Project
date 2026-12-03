/* =====================================================================
   02 - Staging tables (target of the SSIS data flows)
   Data arrives here ALREADY CLEANED and typed by SSIS
   (Derived Column / Data Conversion / Conditional Split / Sort).
   Rows that cannot be repaired go to etl.RejectedRows.
   String columns are NVARCHAR because SSIS flat-file sources produce
   Unicode (DT_WSTR) data; the dw layer converts to VARCHAR.
   ===================================================================== */
USE EduGuardDW;
GO
DROP TABLE IF EXISTS stg.Student, stg.Admission, stg.AcademicRecord, stg.Finance, stg.Outcome,
                     stg.RefCourse, stg.RefApplicationMode, stg.RefPrevQualification,
                     stg.RefParentQualification, stg.RefNationality, stg.DropoutPrediction;
DROP TABLE IF EXISTS etl.RejectedRows, etl.LoadLog;
GO

CREATE TABLE stg.Student (
    StudentID            NVARCHAR(10)  NOT NULL,
    Gender               NVARCHAR(10)  NULL,      -- 'Male' / 'Female' / NULL
    MaritalStatus        NVARCHAR(30)  NULL,
    NationalityCode      INT          NULL,
    AgeAtEnrollment      INT          NULL,      -- NULL when invalid / missing
    IsDisplaced          BIT          NULL,
    HasSpecialNeeds      BIT          NULL,
    IsInternational      BIT          NULL,
    MotherQualCode       INT          NULL,
    FatherQualCode       INT          NULL
);

CREATE TABLE stg.Admission (
    StudentID            NVARCHAR(10)  NOT NULL,
    ApplicationModeCode  INT          NULL,
    ApplicationOrder     INT          NULL,      -- 0 = first choice ... 9 = last choice
    CourseCode           INT          NULL,
    AttendanceType       NVARCHAR(10)  NULL,      -- 'Daytime' / 'Evening'
    PrevQualCode         INT          NULL,
    PrevQualGrade        DECIMAL(5,1) NULL,      -- 0-200
    AdmissionGrade       DECIMAL(5,1) NULL,      -- 0-200
    UnemploymentRate     DECIMAL(4,1) NULL,
    InflationRate        DECIMAL(4,1) NULL,
    GDP                  DECIMAL(5,2) NULL
);

CREATE TABLE stg.AcademicRecord (
    StudentID            NVARCHAR(10)  NOT NULL,
    SemesterNo           TINYINT      NOT NULL,  -- 1 / 2
    UnitsCredited        INT          NULL,
    UnitsEnrolled        INT          NULL,
    UnitsEvaluated       INT          NULL,
    UnitsApproved        INT          NULL,
    AvgGrade             DECIMAL(5,2) NULL,      -- 0-20 scale
    UnitsWithoutEval     INT          NULL
);

CREATE TABLE stg.Finance (
    StudentID            NVARCHAR(10)  NOT NULL,
    IsDebtor             BIT          NULL,
    TuitionUpToDate      BIT          NULL,
    IsScholarship        BIT          NULL
);

CREATE TABLE stg.Outcome (
    StudentID            NVARCHAR(10)  NOT NULL,
    FinalStatus          NVARCHAR(10)  NOT NULL   -- 'Dropout' / 'Enrolled' / 'Graduate'
);

CREATE TABLE stg.RefCourse            (CourseCode INT, CourseName NVARCHAR(60), School NVARCHAR(40));
CREATE TABLE stg.RefApplicationMode   (ModeCode INT, ModeName NVARCHAR(80), ModeGroup NVARCHAR(30));
CREATE TABLE stg.RefPrevQualification (QualCode INT, QualName NVARCHAR(80), EducationLevel NVARCHAR(20));
CREATE TABLE stg.RefParentQualification(QualCode INT, QualName NVARCHAR(80), EducationLevel NVARCHAR(20));
CREATE TABLE stg.RefNationality       (NationalityCode INT, Nationality NVARCHAR(30), Region NVARCHAR(30));

-- Output of the Machine Learning notebook, loaded back by SSIS package 2
CREATE TABLE stg.DropoutPrediction (
    StudentID            NVARCHAR(10)  NOT NULL,
    DataSplit            NVARCHAR(10)  NULL,      -- 'Test' / 'Enrolled'
    ActualOutcome        NVARCHAR(10)  NULL,
    DropoutProbability   DECIMAL(6,4) NULL,
    PredictedLabel       NVARCHAR(10)  NULL,      -- 'Dropout' / 'Graduate'
    RiskBand             NVARCHAR(10)  NULL,      -- 'High' / 'Medium' / 'Low'
    ModelName            NVARCHAR(40)  NULL
);

CREATE TABLE etl.RejectedRows (
    RejectID             INT IDENTITY PRIMARY KEY,
    SourceFile           NVARCHAR(60)   NOT NULL,
    StudentID            NVARCHAR(20)   NULL,
    RejectReason         NVARCHAR(200)  NOT NULL,
    RawValue             NVARCHAR(400) NULL,
    RejectedAt           DATETIME2     NOT NULL DEFAULT SYSDATETIME()
);

CREATE TABLE etl.LoadLog (
    LogID                INT IDENTITY PRIMARY KEY,
    PackageName          NVARCHAR(60)  NOT NULL,
    StepName             NVARCHAR(80)  NOT NULL,
    RowsAffected         INT          NULL,
    LoggedAt             DATETIME2    NOT NULL DEFAULT SYSDATETIME()
);
GO
