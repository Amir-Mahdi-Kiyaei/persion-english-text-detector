param(
    [string]$BuildPython = (Join-Path $env:TEMP "article-detector-phase5-build-venv\Scripts\python.exe"),
    [Parameter(Mandatory = $true)] [string]$ReleaseRoot,
    [Parameter(Mandatory = $true)] [string]$AppDirectory,
    [switch]$SkipPackage
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$ReleaseRoot = [System.IO.Path]::GetFullPath($ReleaseRoot)
$AppDirectory = [System.IO.Path]::GetFullPath($AppDirectory)
$docs = Join-Path $ReleaseRoot "Documentation"
$samples = Join-Path $ReleaseRoot "Sample-Articles"
New-Item -ItemType Directory -Force -Path $ReleaseRoot, $docs, $samples | Out-Null

$sampleRoot = Join-Path $repoRoot "Sample-Articles"
foreach ($source in Get-ChildItem -LiteralPath $sampleRoot -File -Recurse) {
    $relative = $source.FullName.Substring($sampleRoot.Length).TrimStart([char]92, [char]47)
    $target = Join-Path $samples $relative
    New-Item -ItemType Directory -Force -Path (Split-Path $target -Parent) | Out-Null
    Copy-Item -LiteralPath $source.FullName -Destination $target -Force
}
foreach ($name in @("README_FA.txt", "INSTALLATION_GUIDE_FA.md", "LICENSES_AND_NOTICES.txt")) {
    Copy-Item -LiteralPath (Join-Path $repoRoot $name) -Destination (Join-Path $ReleaseRoot $name) -Force
}
foreach ($name in @(
    "PROFESSOR_USER_GUIDE_FA.md", "TECHNICAL_DEFENSE_FA.md", "DEMO_SCENARIO_FA.md",
    "STYLE_ENSEMBLE_FA.md", "style_metrics.json", "research_metrics.json",
    "MODEL_DECISION_FA.md", "decision_metrics.json",
    "GENRE_MODELS_FA.md", "genre_metrics.json",
    "NARRATIVE_FA.md", "narrative_metrics.json",
    "RESEARCH_MODE_IMPLEMENTATION.md", "UI_FONT_AND_BORDER_REFINEMENT.md", "FONT_PACKAGING_SECURITY.md",
    "LIMITATIONS_AND_ETHICS_FA.md"
)) {
    $sourcePath = Join-Path $repoRoot "docs\$name"
    if (Test-Path -LiteralPath $sourcePath -PathType Leaf) {
        Copy-Item -LiteralPath $sourcePath -Destination (Join-Path $docs $name) -Force
    }
}
& $BuildPython (Join-Path $repoRoot "scripts\render_release_pdfs.py") $docs
if ($LASTEXITCODE -ne 0) { throw "Persian release PDFs could not be rendered." }
& $BuildPython (Join-Path $repoRoot "scripts\collect_third_party_notices.py") --output-dir $docs
if ($LASTEXITCODE -ne 0) { throw "Third-party license inventory could not be generated." }
& (Join-Path $repoRoot "scripts\verify_release.ps1") -PackageDirectory $AppDirectory -ReportPath (Join-Path $ReleaseRoot "Package-Self-Test.json")
if ($LASTEXITCODE -ne 0) { throw "Packaged self-test failed." }
if (-not $SkipPackage) {
    & $BuildPython (Join-Path $repoRoot "scripts\package_release.py") --release-root $ReleaseRoot --app-dir $AppDirectory
    if ($LASTEXITCODE -ne 0) { throw "Delivery and source ZIPs could not be created." }
    Write-Host "Professor delivery and source archives are ready in $ReleaseRoot"
} else {
    Write-Host "Documentation and fixtures staged and packaged app self-test passed; ZIP creation skipped."
}
