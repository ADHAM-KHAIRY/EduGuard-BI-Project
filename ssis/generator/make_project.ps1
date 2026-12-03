# Packs the generated packages into an SSIS project:
#   EduGuard_SSIS.ispac  (deployable to an SSIS catalog)
#   EduGuard_SSIS.dtproj (opens in Visual Studio 2022 + SSIS Projects extension)
$ErrorActionPreference = 'Stop'
$dir = (Resolve-Path (Join-Path $PSScriptRoot '..\EduGuard_SSIS')).Path
Add-Type -Path 'C:\Windows\Microsoft.NET\assembly\GAC_MSIL\Microsoft.SqlServer.ManagedDTS\v4.0_17.0.0.0__89845dcd8080cc91\Microsoft.SqlServer.ManagedDTS.dll'
Add-Type -AssemblyName System.IO.Compression.FileSystem

$ispac = Join-Path $dir 'EduGuard_SSIS.ispac'
if (Test-Path $ispac) { Remove-Item $ispac }
$app = New-Object Microsoft.SqlServer.Dts.Runtime.Application
$proj = [Microsoft.SqlServer.Dts.Runtime.Project]::CreateProject($ispac)
$proj.Name = 'EduGuard_SSIS'
$proj.ProtectionLevel = [Microsoft.SqlServer.Dts.Runtime.DTSProtectionLevel]::DontSaveSensitive
foreach ($f in 'EduGuard_ETL.dtsx', 'EduGuard_LoadPredictions.dtsx') {
    $pkg = $app.LoadPackage((Join-Path $dir $f), $null)
    [void]$proj.PackageItems.Add($pkg, $f)
}
$proj.Save(); $proj.Dispose()

# Read the manifest SSIS wrote into the .ispac and embed it in the .dtproj
$zip = [IO.Compression.ZipFile]::OpenRead($ispac)
$entry = $zip.Entries | Where-Object { $_.FullName -eq '@Project.manifest' }
$reader = New-Object IO.StreamReader($entry.Open()); $manifest = $reader.ReadToEnd(); $reader.Close(); $zip.Dispose()
$manifest = $manifest -replace '^\s*<\?xml[^>]*\?>\s*', ''

$dtproj = @"
<?xml version="1.0" encoding="utf-8"?>
<Project xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <DeploymentModel>Project</DeploymentModel>
  <ProductVersion>17.0.1016.0</ProductVersion>
  <SchemaVersion>9.0.1.0</SchemaVersion>
  <Database>
    <Name>EduGuard_SSIS.database</Name>
    <FullPath>EduGuard_SSIS.database</FullPath>
  </Database>
  <DataSources />
  <DataSourceViews />
  <DeploymentModelSpecificContent>
    <Manifest>
      $manifest
    </Manifest>
  </DeploymentModelSpecificContent>
  <Configurations>
    <Configuration>
      <Name>Development</Name>
      <Options>
        <OutputPath>bin</OutputPath>
        <ConnectionMappings />
        <ConnectionProviderMappings />
        <ConnectionSecurityMappings />
        <DatabaseStorageLocations />
        <TargetServerVersion>SQLServer2025</TargetServerVersion>
        <ParameterConfigurationValues />
      </Options>
    </Configuration>
  </Configurations>
</Project>
"@
[IO.File]::WriteAllText((Join-Path $dir 'EduGuard_SSIS.dtproj'), $dtproj, (New-Object Text.UTF8Encoding $false))
"<?xml version=""1.0"" encoding=""utf-8""?><Database xmlns=""http://schemas.microsoft.com/analysisservices/2003/engine""><ID>EduGuard_SSIS</ID><Name>EduGuard_SSIS</Name></Database>" |
    Set-Content (Join-Path $dir 'EduGuard_SSIS.database') -Encoding UTF8
Write-Host "Wrote $ispac and EduGuard_SSIS.dtproj"
