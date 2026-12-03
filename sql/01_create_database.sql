/* =====================================================================
   EduGuard - Student Dropout Early-Warning BI Solution
   01 - Create database and schemas
   Run in SSMS against your SQL Server instance (any edition, 2016+).
   ===================================================================== */
USE master;
GO
IF DB_ID(N'EduGuardDW') IS NULL
    CREATE DATABASE EduGuardDW;
GO
USE EduGuardDW;
GO
IF SCHEMA_ID(N'stg') IS NULL EXEC (N'CREATE SCHEMA stg AUTHORIZATION dbo;');  -- cleaned staging, loaded by SSIS data flows
GO
IF SCHEMA_ID(N'dw')  IS NULL EXEC (N'CREATE SCHEMA dw  AUTHORIZATION dbo;');  -- star schema used by Power BI
GO
IF SCHEMA_ID(N'etl') IS NULL EXEC (N'CREATE SCHEMA etl AUTHORIZATION dbo;');  -- logging & rejects
GO
