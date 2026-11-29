param(
    [string]$PythonPath = ""
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$browserRoot = Join-Path $repoRoot "apps\desktop\browser-dist"
if ([string]::IsNullOrWhiteSpace($PythonPath)) {
    $localPython = Join-Path $repoRoot ".venv-dev\Scripts\python.exe"
    $PythonPath = if (Test-Path -LiteralPath $localPython -PathType Leaf) { $localPython } else { "python" }
}
$previous = $env:PLAYWRIGHT_BROWSERS_PATH
try {
    $env:PLAYWRIGHT_BROWSERS_PATH = $browserRoot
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
}
finally {
    $env:PLAYWRIGHT_BROWSERS_PATH = $previous
}
