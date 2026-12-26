# Runs the renderer on this folder. START_HERE.md, one folder up, says how.
# Set BLENDER to a blender.exe to choose one.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$worker = Join-Path $PSScriptRoot 'worker\run.py'
$blender = $env:BLENDER
if (-not $blender) {
    # The Microsoft Store's Blender is an alias: Test-Path can't see it, Get-Command can.
    $found = Get-Command 'blender-launcher.exe', 'blender.exe' -CommandType Application -ErrorAction SilentlyContinue
    if ($found) { $blender = @($found)[0].Source }
}
if (-not $blender) {
    $blender = Get-ChildItem "$env:ProgramFiles\Blender Foundation\*\blender.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName | Select-Object -Last 1 -ExpandProperty FullName
}
if (-not $blender) { Write-Output 'Blender was not found. Install Blender 5.3, or set BLENDER to its blender.exe.'; exit 2 }
if ($args.Count -eq 0) { Write-Output "Say what to do: new, preview, render or check. See $root\START_HERE.md"; exit 2 }
$rest = @($args | Select-Object -Skip 1)
# Windows also looks for a program's libraries in the folder it is started from, so Blender starts from Windows' own. Paths are meant from here.
$files = '--settings', '--change', '--local', '--recording', '--job', '--into'
for ($i = 1; $i -lt $rest.Count; $i++) {
    if ($files -contains $rest[$i - 1]) { $rest[$i] = [IO.Path]::GetFullPath([IO.Path]::Combine($PWD.ProviderPath, $rest[$i])) }
}
Set-Location -LiteralPath $env:SystemRoot
$all = @('--background', '--factory-startup', '--disable-autoexec', '--python-exit-code', '1', '--python', $worker, '--', $args[0], $root) + $rest
& $blender @all 2>&1 | Out-Null
$code = $LASTEXITCODE
if ($code -eq 5) { Write-Output 'Another job is working in this folder. progress.json says how far it is.'; exit 5 }
$p = Get-Content -Raw -Encoding UTF8 (Join-Path $root 'progress.json') | ConvertFrom-Json
if ($p.status -eq 'working') { Write-Output 'It stopped before it finished. The end of log.txt:'; Get-Content -Encoding UTF8 (Join-Path $root 'log.txt') -Tail 15 }
else { Write-Output "$($p.status): $($p.message)" }
exit $code
