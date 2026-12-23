param(
    [Parameter(Mandatory = $true)][string]$Exe
)

$ErrorActionPreference = 'Stop'
$pfx = $env:NIGHTCAMP_SIGN_PFX
if (-not $pfx -or -not (Test-Path -LiteralPath $pfx)) {
    throw 'NIGHTCAMP_SIGN_PFX must point to your code-signing .pfx certificate.'
}
if (-not $env:NIGHTCAMP_SIGN_PASSWORD) {
    throw 'NIGHTCAMP_SIGN_PASSWORD is required for the .pfx file.'
}

$signtool = (Get-Command signtool.exe -ErrorAction SilentlyContinue | Select-Object -First 1).Source
if (-not $signtool) {
    $kits = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits\10\bin'
    $signtool = Get-ChildItem -LiteralPath $kits -Filter signtool.exe -Recurse -ErrorAction SilentlyContinue |
        Where-Object { $_.FullName -match '\\x64\\signtool\.exe$' } |
        Sort-Object FullName -Descending |
        Select-Object -First 1 -ExpandProperty FullName
}
if (-not $signtool) {
    throw 'signtool.exe not found. Install the Windows SDK Signing Tools.'
}

Write-Host "Signing $Exe ..."
& $signtool sign /fd SHA256 /f $pfx /p $env:NIGHTCAMP_SIGN_PASSWORD /tr http://timestamp.digicert.com /td SHA256 $Exe
if ($LASTEXITCODE -ne 0) { throw "signtool sign failed (exit $LASTEXITCODE)" }
& $signtool verify /pa /v $Exe
if ($LASTEXITCODE -ne 0) { throw "signtool verify failed (exit $LASTEXITCODE)" }
Write-Host 'Code signing OK.'
