# Converts ml\EduGuard_Dropout_Model.py ("# %%" cell markers) into a Jupyter notebook.
# Run: powershell -ExecutionPolicy Bypass -File scripts\02_py_to_ipynb.ps1
$root = Split-Path -Parent $PSScriptRoot
$py   = Join-Path $root 'ml\EduGuard_Dropout_Model.py'
$out  = Join-Path $root 'ml\EduGuard_Dropout_Model.ipynb'

$cells = New-Object System.Collections.ArrayList
$cur = $null
function Flush {
    if ($null -eq $script:cur) { return }
    $lines = $script:cur.lines
    while ($lines.Count -gt 0 -and $lines[$lines.Count-1].Trim() -eq '') { $lines.RemoveAt($lines.Count-1) }
    $src = @(); for ($i=0; $i -lt $lines.Count; $i++) { $src += ($lines[$i] + $(if ($i -lt $lines.Count-1) {"`n"} else {''})) }
    $cell = [ordered]@{ cell_type = $script:cur.type; metadata = @{}; source = $src }
    if ($script:cur.type -eq 'code') { $cell.execution_count = $null; $cell.outputs = @() }
    [void]$cells.Add($cell)
}
foreach ($l in [IO.File]::ReadAllLines($py)) {
    if ($l -match '^# %% \[markdown\]') { Flush; $cur = @{ type='markdown'; lines = New-Object System.Collections.Generic.List[string] }; continue }
    if ($l -match '^# %%')             { Flush; $cur = @{ type='code';     lines = New-Object System.Collections.Generic.List[string] }; continue }
    if ($cur.type -eq 'markdown') { $l = $l -replace '^# ?','' }
    $cur.lines.Add($l)
}
Flush
$nb = [ordered]@{
    cells = $cells
    metadata = @{ kernelspec = @{ display_name='Python 3'; language='python'; name='python3' }; language_info = @{ name='python' } }
    nbformat = 4; nbformat_minor = 4
}
[IO.File]::WriteAllText($out, ($nb | ConvertTo-Json -Depth 10), (New-Object System.Text.UTF8Encoding $false))
Write-Host "Wrote $out ($($cells.Count) cells)"

