param(
    [string]$PythonPath = ""
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$browserRoot = Join-Path $repoRoot "apps\desktop\browser-dist"
$buildId = [guid]::NewGuid().ToString("N")
$stagingRoot = Join-Path $repoRoot "artifacts\browser-runtime-staging-$buildId"
$previousRoot = Join-Path $repoRoot "artifacts\browser-runtime-previous-$buildId"
$repoPrefix = $repoRoot.TrimEnd("\", "/") + [IO.Path]::DirectorySeparatorChar
foreach ($target in @($browserRoot, $stagingRoot, $previousRoot)) {
    $absoluteTarget = [IO.Path]::GetFullPath($target)
    if (-not $absoluteTarget.StartsWith($repoPrefix, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Browser build target escaped the repository"
    }
    if ((Test-Path -LiteralPath $absoluteTarget) -and
        ((Get-Item -LiteralPath $absoluteTarget -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Browser build refuses a reparse-point target"
    }
}
New-Item -ItemType Directory -Path $stagingRoot -Force | Out-Null
if ([string]::IsNullOrWhiteSpace($PythonPath)) {
    $localPython = Join-Path $repoRoot ".venv-dev\Scripts\python.exe"
    $PythonPath = if (Test-Path -LiteralPath $localPython -PathType Leaf) { $localPython } else { "python" }
}
$previous = $env:PLAYWRIGHT_BROWSERS_PATH
try {
    $env:PLAYWRIGHT_BROWSERS_PATH = $stagingRoot
    & $PythonPath -m playwright install chromium
    if ($LASTEXITCODE -ne 0) { throw "Official Chromium runtime provisioning failed" }
    # Validate the full Chrome binary used by visible provider onboarding, not
    # only Playwright's separate headless-shell binary. No provider is contacted.
    $check = @"
from playwright.sync_api import sync_playwright
with sync_playwright() as runtime:
    browser = runtime.chromium.launch(executable_path=runtime.chromium.executable_path, headless=True)
    try:
        print('Bundled full Chromium runtime verified:', browser.version)
    finally:
        browser.close()
"@
    & $PythonPath -c $check
    if ($LASTEXITCODE -ne 0) { throw "Bundled full Chromium runtime validation failed" }
    # Keep only the active Playwright revision in the delivered package. Preserve
    # the old build cache recoverably rather than shipping historical browsers.
    if (Test-Path -LiteralPath $browserRoot) {
        Move-Item -LiteralPath $browserRoot -Destination $previousRoot -ErrorAction Stop
    }
    Move-Item -LiteralPath $stagingRoot -Destination $browserRoot -ErrorAction Stop
    Write-Output "Current browser runtime staged at $browserRoot"
}
finally {
    $env:PLAYWRIGHT_BROWSERS_PATH = $previous
}
