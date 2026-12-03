# Compiles BuildPackages.cs and generates the SSIS packages into ssis\EduGuard_SSIS\
# Usage: powershell -ExecutionPolicy Bypass -File ssis\generator\build.ps1 [-Server localhost]
param([string]$Server = 'localhost')
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$root = (Resolve-Path (Join-Path $here '..\..')).Path
$gac  = 'C:\Windows\Microsoft.NET\assembly'
$refs = @(
  "$gac\GAC_MSIL\Microsoft.SqlServer.ManagedDTS\v4.0_17.0.0.0__89845dcd8080cc91\Microsoft.SqlServer.ManagedDTS.dll",
  "$gac\GAC_MSIL\Microsoft.SqlServer.DTSPipelineWrap\v4.0_17.0.0.0__89845dcd8080cc91\Microsoft.SQLServer.DTSPipelineWrap.dll",
  "$gac\GAC_64\Microsoft.SqlServer.DTSRuntimeWrap\v4.0_17.0.0.0__89845dcd8080cc91\Microsoft.SqlServer.DTSRuntimeWrap.dll"
)
$exe = Join-Path $env:TEMP 'EduGuard_BuildPackages.exe'
$csc = 'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $csc /nologo /platform:x64 /out:$exe ($refs | ForEach-Object { "/r:$_" }) (Join-Path $here 'BuildPackages.cs')
if ($LASTEXITCODE -ne 0) { throw 'Compilation failed' }
& $exe $root $Server
exit $LASTEXITCODE
