param(
    [string]$BuildPython = (Join-Path $env:TEMP "article-detector-phase5-build-venv\Scripts\python.exe"),
    [string]$ReleaseRoot = (Join-Path (Split-Path $PSScriptRoot -Parent) "release"),
    [string]$AppDirectory = ""
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$ReleaseRoot = [System.IO.Path]::GetFullPath($ReleaseRoot)
if (-not $AppDirectory) { $AppDirectory = Join-Path $ReleaseRoot "ArticleDetector" }
$AppDirectory = [System.IO.Path]::GetFullPath($AppDirectory)
$docs = Join-Path $ReleaseRoot "Documentation"
$samples = Join-Path $ReleaseRoot "Sample-Articles"
New-Item -ItemType Directory -Force -Path $ReleaseRoot, $docs, $samples | Out-Null

foreach ($source in Get-ChildItem -LiteralPath (Join-Path $repoRoot "Sample-Articles") -File -Recurse) {
    $relative = $source.FullName.Substring((Join-Path $repoRoot "Sample-Articles").Length).TrimStart([char]92, [char]47)
    $target = Join-Path $samples $relative
    New-Item -ItemType Directory -Force -Path (Split-Path $target -Parent) | Out-Null
    Copy-Item -LiteralPath $source.FullName -Destination $target -Force
}
foreach ($name in @("README_FA.txt", "INSTALLATION_GUIDE_FA.md", "LICENSES_AND_NOTICES.txt")) {
    Copy-Item -LiteralPath (Join-Path $repoRoot $name) -Destination (Join-Path $ReleaseRoot $name) -Force
}
foreach ($name in @(
    "PROFESSOR_USER_GUIDE_FA.md", "TECHNICAL_DEFENSE_FA.md", "DEMO_SCENARIO_FA.md",
    "VALIDATION_STATUS_FA.md", "PHASE5_ENTRY_AUDIT.md", "PHASE5_TEST_RESULTS.md",
    "PHASE5_KNOWN_LIMITATIONS.md", "PHASE5_FINAL_RELEASE_REPORT.md",
    "LIMITATIONS_AND_ETHICS_FA.md", "RELEASE_NOTES_FA.md"
)) {
    Copy-Item -LiteralPath (Join-Path $repoRoot "docs\$name") -Destination (Join-Path $docs $name) -Force
}
& $BuildPython (Join-Path $repoRoot "scripts\render_release_pdfs.py") $docs
if ($LASTEXITCODE -ne 0) { throw "Persian release PDFs could not be rendered." }
& $BuildPython (Join-Path $repoRoot "scripts\collect_third_party_notices.py") --output-dir $docs
if ($LASTEXITCODE -ne 0) { throw "Third-party license inventory could not be generated." }

& (Join-Path $repoRoot "scripts\verify_release.ps1") -PackageDirectory $AppDirectory -ReportPath (Join-Path $ReleaseRoot "Package-Self-Test.json")
& $BuildPython (Join-Path $repoRoot "scripts\package_release.py") --release-root $ReleaseRoot --app-dir $AppDirectory
if ($LASTEXITCODE -ne 0) { throw "Release ZIPs could not be created." }
Write-Host "Professor delivery and source archives are ready in $ReleaseRoot"
