$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath (Join-Path $PSScriptRoot '..')
try {
    $python = (Get-Command python.exe -ErrorAction Stop).Source
    $paddle = 'data\paddle-runtime\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $paddle)) {
        & $python -m venv 'data/paddle-runtime'
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the optional PaddleOCR environment.' }
    }
    & $paddle -m pip install 'paddlepaddle==3.3.0' 'paddleocr==3.4.0' 'paddlex==3.4.3'
    if ($LASTEXITCODE -ne 0) { throw 'PaddleOCR dependency installation failed.' }
} finally {
    Pop-Location
}
