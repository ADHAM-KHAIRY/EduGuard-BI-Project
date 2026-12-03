/* =====================================================================
   03 - Data warehouse (dimensional model)
   Schema: Star schema with a small snowflake on DimStudent
           (DimStudent -> DimNationality, DimStudent -> DimParentQualification x2)

   FACTS
     dw.FactEnrollment          grain: 1 row per student (admission + outcome)
     dw.FactSemesterPerformance grain: 1 row per student per semester
     dw.FactDropoutRisk         grain: 1 row per scored student (ML output)
   DIMENSIONS
     DimStudent, DimCourse, DimApplicationMode, DimPrevQualification,
     DimFinancialProfile (junk dimension), DimOutcome, DimSemester,
     DimNationality, DimParentQualification
   Every dimension has an "Unknown" member with key -1.
   ===================================================================== */
USE EduGuardDW;
GO
DROP TABLE IF EXISTS dw.FactDropoutRisk, dw.FactSemesterPerformance, dw.FactEnrollment;
DROP TABLE IF EXISTS dw.DimStudent, dw.DimCourse, dw.DimApplicationMode, dw.DimPrevQualification,
                     dw.DimFinancialProfile, dw.DimOutcome, dw.DimSemester,
                     dw.DimNationality, dw.DimParentQualification;
GO

/* ---------------- Snowflaked lookups ---------------- */
CREATE TABLE dw.DimNationality (
    NationalityKey   INT          NOT NULL PRIMARY KEY,   -- = UCI code (-1 unknown)
    Nationality      VARCHAR(30)  NOT NULL,
    Region           VARCHAR(30)  NOT NULL
);

CREATE TABLE dw.DimParentQualification (
    ParentQualKey    INT          NOT NULL PRIMARY KEY,   -- = UCI code (-1 unknown)
    QualificationName VARCHAR(80) NOT NULL,
    EducationLevel   VARCHAR(20)  NOT NULL,               -- Primary or less / Basic / Secondary / Higher / Unknown
    EducationRank    TINYINT      NOT NULL                -- 0 Unknown .. 4 Higher (for sorting)
);

/* ---------------- Dimensions ---------------- */
CREATE TABLE dw.DimStudent (
    StudentKey       INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
    StudentID        VARCHAR(10)  NOT NULL UNIQUE,
    Gender           VARCHAR(10)  NOT NULL,
    AgeAtEnrollment  INT          NULL,
    AgeBand          VARCHAR(10)  NOT NULL,
    AgeBandSort      TINYINT      NOT NULL,
    MaritalStatus    VARCHAR(30)  NOT NULL,
    NationalityKey   INT          NOT NULL REFERENCES dw.DimNationality(NationalityKey),
    MotherQualKey    INT          NOT NULL REFERENCES dw.DimParentQualification(ParentQualKey),
    FatherQualKey    INT          NOT NULL REFERENCES dw.DimParentQualification(ParentQualKey),
    ParentsHighestEducation VARCHAR(20) NOT NULL,
    IsFirstGeneration BIT         NOT NULL,   -- neither parent has higher education
    IsDisplaced      BIT          NOT NULL,
    HasSpecialNeeds  BIT          NOT NULL,
    IsInternational  BIT          NOT NULL
);

CREATE TABLE dw.DimCourse (
    CourseKey        INT          NOT NULL PRIMARY KEY,   -- = course code (-1 unknown)
    CourseName       VARCHAR(60)  NOT NULL,
    School           VARCHAR(40)  NOT NULL
);

CREATE TABLE dw.DimApplicationMode (
    ApplicationModeKey INT        NOT NULL PRIMARY KEY,
    ModeName         VARCHAR(80)  NOT NULL,
    ModeGroup        VARCHAR(30)  NOT NULL
);

CREATE TABLE dw.DimPrevQualification (
    PrevQualKey      INT          NOT NULL PRIMARY KEY,
    QualificationName VARCHAR(80) NOT NULL,
    EducationLevel   VARCHAR(20)  NOT NULL
);

-- Junk dimension: every combination of the three financial flags
CREATE TABLE dw.DimFinancialProfile (
    FinancialProfileKey INT       NOT NULL PRIMARY KEY,
    IsDebtor         VARCHAR(7)   NOT NULL,   -- 'Yes'/'No'/'Unknown'
    TuitionUpToDate  VARCHAR(7)   NOT NULL,
    IsScholarship    VARCHAR(7)   NOT NULL,
    FinancialStatus  VARCHAR(30)  NOT NULL    -- business-friendly label
);

CREATE TABLE dw.DimOutcome (
    OutcomeKey       INT          NOT NULL PRIMARY KEY,
    Outcome          VARCHAR(10)  NOT NULL,
    IsDropout        BIT          NOT NULL,
    IsFinal          BIT          NOT NULL,   -- Dropout/Graduate are final, Enrolled is still open
    SortOrder        TINYINT      NOT NULL
);

CREATE TABLE dw.DimSemester (
    SemesterKey      TINYINT      NOT NULL PRIMARY KEY,
    SemesterName     VARCHAR(15)  NOT NULL
);

/* ---------------- Facts ---------------- */
CREATE TABLE dw.FactEnrollment (
    EnrollmentKey       INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
    StudentKey          INT NOT NULL REFERENCES dw.DimStudent(StudentKey),
    CourseKey           INT NOT NULL REFERENCES dw.DimCourse(CourseKey),
    ApplicationModeKey  INT NOT NULL REFERENCES dw.DimApplicationMode(ApplicationModeKey),
    PrevQualKey         INT NOT NULL REFERENCES dw.DimPrevQualification(PrevQualKey),
    FinancialProfileKey INT NOT NULL REFERENCES dw.DimFinancialProfile(FinancialProfileKey),
    OutcomeKey          INT NOT NULL REFERENCES dw.DimOutcome(OutcomeKey),
    AttendanceType      VARCHAR(10)  NOT NULL,
    ApplicationOrder    INT          NULL,
    PrevQualGrade       DECIMAL(5,1) NULL,
    AdmissionGrade      DECIMAL(5,1) NULL,
    UnemploymentRate    DECIMAL(4,1) NULL,
    InflationRate       DECIMAL(4,1) NULL,
    GDP                 DECIMAL(5,2) NULL,
    IsDropout           BIT          NOT NULL
);

CREATE TABLE dw.FactSemesterPerformance (
    StudentKey          INT     NOT NULL REFERENCES dw.DimStudent(StudentKey),
    SemesterKey         TINYINT NOT NULL REFERENCES dw.DimSemester(SemesterKey),
    CourseKey           INT     NOT NULL REFERENCES dw.DimCourse(CourseKey),
    OutcomeKey          INT     NOT NULL REFERENCES dw.DimOutcome(OutcomeKey),
    UnitsCredited       INT     NULL,
    UnitsEnrolled       INT     NULL,
    UnitsEvaluated      INT     NULL,
    UnitsApproved       INT     NULL,
    UnitsWithoutEval    INT     NULL,
    AvgGrade            DECIMAL(5,2) NULL,
    CONSTRAINT PK_FactSemesterPerformance PRIMARY KEY (StudentKey, SemesterKey)
);

CREATE TABLE dw.FactDropoutRisk (
    StudentKey          INT          NOT NULL PRIMARY KEY REFERENCES dw.DimStudent(StudentKey),
    CourseKey           INT          NOT NULL REFERENCES dw.DimCourse(CourseKey),
    DataSplit           VARCHAR(10)  NOT NULL,   -- 'Test' (evaluation) or 'Enrolled' (live scoring)
    ActualOutcome       VARCHAR(10)  NULL,
    DropoutProbability  DECIMAL(6,4) NOT NULL,
    PredictedLabel      VARCHAR(10)  NOT NULL,
    RiskBand            VARCHAR(10)  NOT NULL,
    RiskBandSort        TINYINT      NOT NULL,
    ModelName           VARCHAR(40)  NOT NULL,
    LoadedAt            DATETIME2    NOT NULL DEFAULT SYSDATETIME()
);
GO
