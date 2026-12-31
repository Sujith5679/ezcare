param([switch]$NoBrowser)

$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    $bootstrap = (Get-Command python.exe -ErrorAction Stop).Source
    $node = (Get-Command node.exe -ErrorAction Stop).Source
    $npm = (Get-Command npm.cmd -ErrorAction Stop).Source
    & $bootstrap -c "import platform,sys; sys.exit(0 if sys.version_info[:2] == (3, 13) and platform.machine() == 'AMD64' else 1)"
    if ($LASTEXITCODE -ne 0) { throw "Install 64-bit Python 3.13 for Windows." }
    & $node -e "const [major,minor]=process.versions.node.split('.').map(Number);process.exit(major>=26 || (major===24 && minor>=15) ? 0 : 1)"
    if ($LASTEXITCODE -ne 0) { throw "Install Node 24.15 LTS or Node 26 or later." }

    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python)) {
        & $bootstrap -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw "Could not create the local Python environment." }
    }
    $requirements = (Get-FileHash -LiteralPath 'requirements.txt').Hash
    $pythonStamp = '.venv\ezcare-dependencies'
    if (-not (Test-Path -LiteralPath $pythonStamp) -or (Get-Content -Raw -LiteralPath $pythonStamp).Trim() -ne $requirements) {
        & $python -m pip install --disable-pip-version-check -r requirements.txt
        if ($LASTEXITCODE -ne 0) { throw "Python dependency installation failed." }
        Set-Content -LiteralPath $pythonStamp -Value $requirements
    }
    $gatewayRequirements = 'vendor\requirements-gateway.txt'
    $gatewayWheel = Get-ChildItem -LiteralPath 'vendor' -Filter 'ezcare_gateway-*.whl' -File
    if (@($gatewayWheel).Count -ne 1) { throw "The checkout must contain one EzCare Gateway wheel." }
    $gatewayDigest = (Get-FileHash -LiteralPath $gatewayRequirements).Hash + (Get-FileHash -LiteralPath $gatewayWheel.FullName).Hash
    $gatewayStamp = '.venv\ezcare-gateway-dependencies'
    if (-not (Test-Path -LiteralPath $gatewayStamp) -or (Get-Content -Raw -LiteralPath $gatewayStamp).Trim() -ne $gatewayDigest) {
        # Reinstall the candidate wheel by path even when its release-candidate version is unchanged.
        & $python -m pip install --disable-pip-version-check -r $gatewayRequirements
        if ($LASTEXITCODE -ne 0) { throw "EzCare Gateway installation failed." }
        & $python -m pip install --disable-pip-version-check --no-deps --force-reinstall $gatewayWheel.FullName
        if ($LASTEXITCODE -ne 0) { throw "EzCare Gateway wheel installation failed." }
        Set-Content -LiteralPath $gatewayStamp -Value $gatewayDigest
    }
    if ((Test-Path -LiteralPath 'data\ezcare-assets.zip') -and -not (Test-Path -LiteralPath 'data\assets')) {
        & $python -m scripts.setup_assets --install 'data\ezcare-assets.zip'
        if ($LASTEXITCODE -ne 0) { throw "The local asset bundle failed verification or installation." }
    }
    Push-Location -LiteralPath 'frontend'
    try {
        $lockHash = (Get-FileHash -LiteralPath 'package-lock.json').Hash
        $nodeStamp = 'node_modules\.ezcare-dependencies'
        if (-not (Test-Path -LiteralPath 'node_modules\vite\bin\vite.js') -or
            -not (Test-Path -LiteralPath $nodeStamp) -or
            (Get-Content -Raw -LiteralPath $nodeStamp).Trim() -ne $lockHash) {
            & $npm ci --no-audit --no-fund
            if ($LASTEXITCODE -ne 0) { throw "Frontend dependency installation failed." }
            Set-Content -LiteralPath $nodeStamp -Value $lockHash
        }
    } finally { Pop-Location }

    $arguments = @('-m', 'scripts.launch', '--node', $node)
    if ($NoBrowser) { $arguments += '--no-browser' }
    & $python @arguments
    if ($LASTEXITCODE -ne 0) { throw "EzCare stopped with an error (exit code $LASTEXITCODE)." }
} finally { Pop-Location }
