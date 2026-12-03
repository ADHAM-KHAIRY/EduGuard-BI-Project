<#
  EduGuard - Build raw source extracts
  -------------------------------------
  Source : UCI ML Repository #697 "Predict Students' Dropout and Academic Success"
           Realinho et al. (2021), DOI 10.24432/C5MC89, licence CC BY 4.0
  Input  : data\source_uci\data.csv  (one clean, coded, semicolon-delimited table)
  Output : data\raw\*.csv            (5 operational extracts + 5 reference files)

  The UCI file is a single pre-cleaned table. To simulate how the data actually
  arrives from a university's separate systems (Registry, Admissions, Academic
  Records, Finance, Outcomes), this script splits it by subject area, assigns a
  StudentID, and injects DOCUMENTED data-quality issues (seed 42, reproducible).
  No real value is changed except where listed below; every issue is meant to be
  fixed by the SSIS ETL. See docs\Data_Quality_Issues.md for the full list.

  Run:  powershell -ExecutionPolicy Bypass -File scripts\01_build_raw_extracts.ps1
#>

$ErrorActionPreference = 'Stop'
$root   = Split-Path -Parent $PSScriptRoot
$src    = Join-Path $root 'data\source_uci\data.csv'
$rawDir = Join-Path $root 'data\raw'
New-Item -ItemType Directory -Force $rawDir | Out-Null

$rng = New-Object System.Random 42
$inv = [Globalization.CultureInfo]::InvariantCulture
$pt  = [Globalization.CultureInfo]::GetCultureInfo('pt-PT')   # decimal comma
$utf8 = New-Object System.Text.UTF8Encoding $false

function Chance([double]$p) { return ($rng.NextDouble() -lt $p) }
function Pick([object[]]$a) { return $a[$rng.Next($a.Length)] }
function Q([string]$s) { if ($s -match '[",;]') { return '"' + $s.Replace('"','""') + '"' } else { return $s } }
function Shuffle([System.Collections.Generic.List[string]]$list) {
    for ($i = $list.Count - 1; $i -gt 0; $i--) {
        $j = $rng.Next($i + 1); $t = $list[$i]; $list[$i] = $list[$j]; $list[$j] = $t
    }
}
function Save($name, $header, [System.Collections.Generic.List[string]]$rows) {
    $all = New-Object System.Collections.Generic.List[string]
    $all.Add($header); $all.AddRange($rows)
    [IO.File]::WriteAllLines((Join-Path $rawDir $name), $all, $utf8)
    Write-Host ("{0,-32} {1,6} data rows" -f $name, $rows.Count)
}
# messy ID formats coming from different systems
function MessyId([string]$id, [double]$p) {
    if (-not (Chance $p)) { return $id }
    switch ($rng.Next(4)) {
        0 { return $id.ToLower() }
        1 { return " $id " }
        2 { return $id.Insert(3,'-') }      # STU-00012
        3 { return $id.ToLower().Insert(3,'-') }
    }
}
function MessyBool([int]$v) {
    if ($v -eq 1) { return (Pick @('Yes','Y','1','TRUE','yes','Yes')) }
    else          { return (Pick @('No','N','0','FALSE','no','No')) }
}

$maritalLbl = @{ 1='Single'; 2='Married'; 3='Widower'; 4='Divorced'; 5='Facto union'; 6='Legally separated' }

$lines = Get-Content $src
$data  = $lines | Select-Object -Skip 1

$registry = New-Object System.Collections.Generic.List[string]
$admis    = New-Object System.Collections.Generic.List[string]
$acad     = New-Object System.Collections.Generic.List[string]
$fin      = New-Object System.Collections.Generic.List[string]
$outc     = New-Object System.Collections.Generic.List[string]

$n = 0
foreach ($line in $data) {
    $n++
    $c  = $line.Split(';')
    $id = 'STU{0:D5}' -f $n

    # ---------- 1. Student Registry (comma) ----------
    $gender = if ($c[17] -eq '1') { Pick @('Male','M','male','MALE','Male') } else { Pick @('Female','F','female','FEMALE','Female') }
    if (Chance 0.008) { $gender = '' }
    $age = $c[19]
    if     (Chance 0.010) { $age = '' }
    elseif (Chance 0.004) { $age = Pick @('999','0','-1') }
    elseif (Chance 0.010) { $age = "$age yrs" }
    $mar = $maritalLbl[[int]$c[0]]
    switch ($rng.Next(10)) { 0 { $mar = $mar.ToUpper() } 1 { $mar = $mar.ToLower() } 2 { $mar = "$mar " } default {} }
    if ([int]$c[0] -eq 5 -and (Chance 0.5)) { $mar = 'De facto union' }
    $registry.Add((@((MessyId $id 0.04), $gender, (Q $mar), $c[7], $age, $c[13], $c[14], $c[20], $c[8], $c[9]) -join ','))

    # ---------- 2. Admissions export (semicolon, decimal comma - Excel PT locale) ----------
    $att = if ($c[4].Trim() -eq '1') { Pick @('Daytime','daytime','Day','D','Daytime') } else { Pick @('Evening','evening','EVENING','E','Evening') }
    $pqg = ([double]::Parse($c[6], $inv)).ToString('0.0', $pt)
    $adm = [double]::Parse($c[12], $inv)
    $admS = $adm.ToString('0.0', $pt)
    if     (Chance 0.020) { $admS = '' }
    elseif (Chance 0.004) { $admS = ($adm * 10).ToString('0', $pt) }   # lost decimal separator -> out of range
    $une = ([double]::Parse($c[33], $inv)).ToString('0.0', $pt)
    $inf = ([double]::Parse($c[34], $inv)).ToString('0.0', $pt)
    $gdp = ([double]::Parse($c[35], $inv)).ToString('0.00', $pt)
    $admis.Add((@((MessyId $id 0.03), $c[1], $c[2], $c[3], $att, $c[5], $pqg, $admS, $une, $inf, $gdp) -join ';'))

    # ---------- 3. Academic records (comma, LONG format: 1 row per student-semester) ----------
    foreach ($s in 1,2) {
        $o = if ($s -eq 1) { 21 } else { 27 }
        $semLbl = if ($s -eq 1) { Pick @('1st Semester','S1','1','Sem 1','1st Semester') } else { Pick @('2nd Semester','S2','2','Sem 2','2nd Semester') }
        $g = ([double]::Parse($c[$o+4], $inv)).ToString('0.00', $inv)
        if     (Chance 0.010) { $g = '' }
        elseif (Chance 0.005) { $g = 'N/A' }
        $row = (@((MessyId $id 0.03), $semLbl, $c[$o], $c[$o+1], $c[$o+2], $c[$o+3], $g, $c[$o+5]) -join ',')
        $acad.Add($row)
        if (Chance 0.007) { $acad.Add($row) }          # double-submitted record
    }

    # ---------- 4. Finance (comma) - some students missing ----------
    if (-not (Chance 0.005)) {
        $fin.Add((@((MessyId $id 0.03), (MessyBool ([int]$c[15])), (MessyBool ([int]$c[16])), (MessyBool ([int]$c[18]))) -join ','))
    }

    # ---------- 5. Outcomes (comma) ----------
    $st = switch ($c[36].Trim()) {
        'Dropout'  { Pick @('Dropout','dropout','DROPOUT','Drop-out','Dropout') }
        'Graduate' { Pick @('Graduate','graduate','Graduated','GRADUATE','Graduate') }
        'Enrolled' { Pick @('Enrolled','enrolled','ENROLLED ','Enrolled') }
    }
    $outc.Add((@((MessyId $id 0.03), $st) -join ','))
}

# exact duplicate rows in the registry (~1.5%) - e.g. re-exported records
$dupCount = [int]($registry.Count * 0.015)
for ($i = 0; $i -lt $dupCount; $i++) { $registry.Add($registry[$rng.Next($n)]) }

Shuffle $registry; Shuffle $admis; Shuffle $acad; Shuffle $fin; Shuffle $outc

Save 'students_registry.csv'   'student_id,gender,marital_status,nationality_code,age_at_enrollment,displaced,special_needs,international,mother_qualification_code,father_qualification_code' $registry
Save 'admissions_export.csv'   'StudentID;ApplicationMode;ApplicationOrder;CourseCode;Attendance;PrevQualificationCode;PrevQualificationGrade;AdmissionGrade;UnemploymentRate;InflationRate;GDP' $admis
Save 'academic_records.csv'    'student_id,semester,units_credited,units_enrolled,units_evaluated,units_approved,avg_grade,units_without_eval' $acad
Save 'finance_status.csv'      'student_id,debtor,tuition_fees_up_to_date,scholarship_holder' $fin
Save 'student_outcomes.csv'    'student_id,final_status' $outc

# ---------------- Reference (lookup) files - labels from the UCI variable documentation ----------------
function SaveRef($name, $header, [string[]]$rows) {
    $l = New-Object System.Collections.Generic.List[string]; $l.AddRange([string[]]$rows); Save $name $header $l
}

SaveRef 'ref_courses.csv' 'course_code,course_name,school' @(
 '33,Biofuel Production Technologies,Technology & Engineering'
 '171,Animation and Multimedia Design,Arts & Communication'
 '8014,Social Service (evening attendance),Management & Social Sciences'
 '9003,Agronomy,Agriculture & Animal Sciences'
 '9070,Communication Design,Arts & Communication'
 '9085,Veterinary Nursing,Agriculture & Animal Sciences'
 '9119,Informatics Engineering,Technology & Engineering'
 '9130,Equinculture,Agriculture & Animal Sciences'
 '9147,Management,Management & Social Sciences'
 '9238,Social Service,Management & Social Sciences'
 '9254,Tourism,Management & Social Sciences'
 '9500,Nursing,Health'
 '9556,Oral Hygiene,Health'
 '9670,Advertising and Marketing Management,Management & Social Sciences'
 '9773,Journalism and Communication,Arts & Communication'
 '9853,Basic Education,Education'
 '9991,Management (evening attendance),Management & Social Sciences')

SaveRef 'ref_application_modes.csv' 'mode_code,mode_name,mode_group' @(
 '1,"1st phase - general contingent",Regular entry'
 '2,"Ordinance No. 612/93",Special regime'
 '5,"1st phase - special contingent (Azores Island)",Special contingent'
 '7,"Holders of other higher courses",Higher-ed holder'
 '10,"Ordinance No. 854-B/99",Special regime'
 '15,"International student (bachelor)",International'
 '16,"1st phase - special contingent (Madeira Island)",Special contingent'
 '17,"2nd phase - general contingent",Regular entry'
 '18,"3rd phase - general contingent",Regular entry'
 '26,"Ordinance No. 533-A/99, item b2 (different plan)",Special regime'
 '27,"Ordinance No. 533-A/99, item b3 (other institution)",Special regime'
 '39,"Over 23 years old",Mature student'
 '42,Transfer,Transfer / change'
 '43,Change of course,Transfer / change'
 '44,"Technological specialization diploma holders",Diploma holder'
 '51,"Change of institution/course",Transfer / change'
 '53,"Short cycle diploma holders",Diploma holder'
 '57,"Change of institution/course (international)",Transfer / change')

SaveRef 'ref_previous_qualifications.csv' 'qualification_code,qualification_name,education_level' @(
 '1,Secondary education,Secondary'
 '2,"Higher education - bachelor''s degree",Higher'
 '3,Higher education - degree,Higher'
 '4,"Higher education - master''s",Higher'
 '5,Higher education - doctorate,Higher'
 '6,Frequency of higher education,Higher'
 '9,12th year of schooling - not completed,Secondary'
 '10,11th year of schooling - not completed,Secondary'
 '12,Other - 11th year of schooling,Secondary'
 '14,10th year of schooling,Secondary'
 '15,10th year of schooling - not completed,Secondary'
 '19,Basic education 3rd cycle (9th/10th/11th year) or equiv.,Basic'
 '38,Basic education 2nd cycle (6th/7th/8th year) or equiv.,Basic'
 '39,Technological specialization course,Higher'
 '40,Higher education - degree (1st cycle),Higher'
 '42,Professional higher technical course,Higher'
 '43,Higher education - master (2nd cycle),Higher')

SaveRef 'ref_parent_qualifications.csv' 'qualification_code,qualification_name,education_level' @(
 '1,Secondary education - 12th year or equiv.,Secondary'
 '2,"Higher education - bachelor''s degree",Higher'
 '3,Higher education - degree,Higher'
 '4,"Higher education - master''s",Higher'
 '5,Higher education - doctorate,Higher'
 '6,Frequency of higher education,Higher'
 '9,12th year of schooling - not completed,Secondary'
 '10,11th year of schooling - not completed,Secondary'
 '11,7th year (old),Basic'
 '12,Other - 11th year of schooling,Secondary'
 '13,2nd year complementary high school course,Secondary'
 '14,10th year of schooling,Secondary'
 '18,General commerce course,Secondary'
 '19,Basic education 3rd cycle (9th/10th/11th year) or equiv.,Basic'
 '20,Complementary high school course,Secondary'
 '22,Technical-professional course,Secondary'
 '25,Complementary high school course - not concluded,Secondary'
 '26,7th year of schooling,Basic'
 '27,2nd cycle of the general high school course,Secondary'
 '29,9th year of schooling - not completed,Basic'
 '30,8th year of schooling,Basic'
 '31,General course of administration and commerce,Secondary'
 '33,Supplementary accounting and administration,Secondary'
 '34,Unknown,Unknown'
 '35,Cannot read or write,Primary or less'
 '36,Can read without having a 4th year of schooling,Primary or less'
 '37,Basic education 1st cycle (4th/5th year) or equiv.,Primary or less'
 '38,Basic education 2nd cycle (6th/7th/8th year) or equiv.,Basic'
 '39,Technological specialization course,Higher'
 '40,Higher education - degree (1st cycle),Higher'
 '41,Specialized higher studies course,Higher'
 '42,Professional higher technical course,Higher'
 '43,Higher education - master (2nd cycle),Higher'
 '44,Higher education - doctorate (3rd cycle),Higher')

SaveRef 'ref_nationalities.csv' 'nationality_code,nationality,region' @(
 '1,Portuguese,Portugal'
 '2,German,Europe'
 '6,Spanish,Europe'
 '11,Italian,Europe'
 '13,Dutch,Europe'
 '14,English,Europe'
 '17,Lithuanian,Europe'
 '21,Angolan,Africa (PALOP)'
 '22,Cape Verdean,Africa (PALOP)'
 '24,Guinean,Africa (PALOP)'
 '25,Mozambican,Africa (PALOP)'
 '26,Santomean,Africa (PALOP)'
 '32,Turkish,Europe'
 '41,Brazilian,Latin America'
 '62,Romanian,Europe'
 '100,Moldovan,Europe'
 '101,Mexican,Latin America'
 '103,Ukrainian,Europe'
 '105,Russian,Europe'
 '108,Cuban,Latin America'
 '109,Colombian,Latin America')

Write-Host "Done. Raw extracts written to $rawDir"
