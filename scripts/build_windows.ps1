param(
    [string]$Python = "python",
    [string]$BuildPython = "",
    [string]$BuildRoot = (Join-Path $env:TEMP "ArticleDetector-v042-Build"),
    [string]$OutputDirectory = (Join-Path (Split-Path $PSScriptRoot -Parent) "release\v042_Final_Delivery\ArticleDetector"),
    [switch]$UseExistingEnvironment
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$OutputDirectory = [System.IO.Path]::GetFullPath($OutputDirectory)
$BuildRoot = [System.IO.Path]::GetFullPath($BuildRoot)
$venvPython = if ($BuildPython) { [System.IO.Path]::GetFullPath($BuildPython) } else { Join-Path $BuildRoot "venv\Scripts\python.exe" }
$distRoot = Join-Path $BuildRoot "dist"
$workRoot = Join-Path $BuildRoot "work"

if (-not [Environment]::Is64BitOperatingSystem) { throw "This release recipe requires 64-bit Windows." }
if (Test-Path -LiteralPath $OutputDirectory) { throw "Output already exists: $OutputDirectory" }
New-Item -ItemType Directory -Force -Path $BuildRoot, $distRoot, $workRoot, (Split-Path $OutputDirectory -Parent) | Out-Null

if (-not $UseExistingEnvironment) {
    if (-not (Test-Path -LiteralPath $venvPython)) {
        & $Python -m venv (Join-Path $BuildRoot "venv")
        if ($LASTEXITCODE -ne 0) { throw "Could not create the build environment." }
    }
    & $venvPython -m pip install -r (Join-Path $repoRoot "requirements-win-py312.lock") -r (Join-Path $repoRoot "requirements-build-win-py312.lock")
    if ($LASTEXITCODE -ne 0) { throw "Pinned dependencies could not be installed." }
} elseif (-not (Test-Path -LiteralPath $venvPython)) {
    throw "Build environment not found: $venvPython"
}

$runtime = & $venvPython -c "import platform,struct,sys; print('.'.join(map(str,sys.version_info[:3]))+'|'+platform.machine()+'|'+str(struct.calcsize('P')*8))"
if ($LASTEXITCODE -ne 0 -or $runtime -notmatch '^3\.12\.\d+\|AMD64\|64$') {
    throw "Build environment must be 64-bit Python 3.12 on AMD64; found $runtime"
}
& $venvPython -m pip check
if ($LASTEXITCODE -ne 0) { throw "pip check failed in build environment." }

& $venvPython (Join-Path $repoRoot "scripts\create_app_icon.py")
if ($LASTEXITCODE -ne 0) { throw "The application icon could not be generated." }

$pyinstallerVersion = (& $venvPython -m PyInstaller --version).Trim()
if ($LASTEXITCODE -ne 0 -or $pyinstallerVersion -ne "6.22.3") { throw "Unexpected PyInstaller version: $pyinstallerVersion" }

& $venvPython -m PyInstaller --noconfirm --clean --distpath $distRoot --workpath (Join-Path $workRoot "app") (Join-Path $repoRoot "packaging\ArticleDetector.spec")
if ($LASTEXITCODE -ne 0) { throw "The application bundle build failed." }
& $venvPython -m PyInstaller --noconfirm --clean --distpath $distRoot --workpath (Join-Path $workRoot "pdf-worker") (Join-Path $repoRoot "packaging\PdfWorker.spec")
if ($LASTEXITCODE -ne 0) { throw "The isolated PDF worker build failed." }

$builtApp = Join-Path $distRoot "ArticleDetector"
$builtWorker = Join-Path $distRoot "ArticleDetectorPdfWorker.exe"
if (-not (Test-Path -LiteralPath (Join-Path $builtApp "ArticleDetector.exe"))) { throw "The application executable is missing." }
if (-not (Test-Path -LiteralPath $builtWorker)) { throw "The PDF worker executable is missing." }
Copy-Item -LiteralPath $builtApp -Destination $OutputDirectory -Recurse
Copy-Item -LiteralPath $builtWorker -Destination (Join-Path $OutputDirectory "ArticleDetectorPdfWorker.exe")
& $venvPython (Join-Path $repoRoot "scripts\write_build_manifest.py") $OutputDirectory $pyinstallerVersion
if ($LASTEXITCODE -ne 0) { throw "The build manifest could not be written." }
Write-Host "Built Windows x64 onedir package at $OutputDirectory"
