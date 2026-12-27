param(
    [Parameter(Mandatory = $true)] [string]$PackageDirectory,
    [string]$ReportPath = ""
)

$ErrorActionPreference = "Stop"
$package = (Resolve-Path -LiteralPath $PackageDirectory).Path
$exe = Join-Path $package "ArticleDetector.exe"
$pdfWorker = Join-Path $package "ArticleDetectorPdfWorker.exe"
$pythonDll = Join-Path $package "_internal\python312.dll"
foreach ($required in @($exe, $pdfWorker, $pythonDll, (Join-Path $package "_internal\models\persian_detector.joblib"), (Join-Path $package "_internal\models\english_detector.joblib"))) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) { throw "Required packaged file is missing: $required" }
}
$redistributedIranYekan = Get-ChildItem -LiteralPath $package -File -Recurse | Where-Object { $_.Name -match 'IRANYekan' }
if ($redistributedIranYekan.Count -gt 0) { throw "IRANYekan font assets must not be distributed without a matching license." }

foreach ($binary in @($exe, $pdfWorker)) {
    $bytes = [System.IO.File]::ReadAllBytes($binary)
    if ($bytes.Length -lt 256 -or $bytes[0] -ne 0x4D -or $bytes[1] -ne 0x5A) { throw "Invalid PE file: $binary" }
    $peOffset = [BitConverter]::ToInt32($bytes, 0x3C)
    if ($peOffset -lt 0 -or $peOffset + 6 -gt $bytes.Length -or [BitConverter]::ToUInt16($bytes, $peOffset + 4) -ne 0x8664) {
        throw "Executable is not Windows x64: $binary"
    }
}
$productVersion = (Get-Item -LiteralPath $exe).VersionInfo.ProductVersion
if (-not $productVersion -or $productVersion -notmatch '^0\.4\.2') { throw "Windows product version metadata is missing or unexpected: $productVersion" }

if (-not $ReportPath) { $ReportPath = Join-Path (Split-Path $package -Parent) "Package-Self-Test.json" }
$ReportPath = [System.IO.Path]::GetFullPath($ReportPath)
$env:QT_QPA_PLATFORM = "offscreen"
if ($env:WINDIR) { $env:QT_QPA_FONTDIR = Join-Path $env:WINDIR "Fonts" }
$argumentList = '--release-self-test-json "{0}"' -f $ReportPath
$process = Start-Process -FilePath $exe -ArgumentList $argumentList -PassThru -Wait -WindowStyle Hidden
if ($process.ExitCode -ne 0) { throw "Packaged self-test exited with code $($process.ExitCode). Inspect $ReportPath" }
$result = Get-Content -LiteralPath $ReportPath -Raw -Encoding utf8 | ConvertFrom-Json
if ($result.status -ne "passed") { throw "Packaged self-test did not pass. Inspect $ReportPath" }
Write-Host "Windows x64 PE checks passed. Packaged self-test: $($result.status)"
Write-Host "Content-free test report: $ReportPath"
