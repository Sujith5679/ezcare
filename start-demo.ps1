param([switch]$NoBrowser)

$previousDemo = [Environment]::GetEnvironmentVariable('EZCARE_FICTIONAL_DEMO', 'Process')
$previousDatabase = [Environment]::GetEnvironmentVariable('DATABASE_PATH', 'Process')
$previousUi = [Environment]::GetEnvironmentVariable('EZCARE_UI_PORT', 'Process')
$previousApi = [Environment]::GetEnvironmentVariable('EZCARE_API_PORT', 'Process')
try {
    $env:EZCARE_FICTIONAL_DEMO = '1'
    $env:DATABASE_PATH = 'data/demo-v051.sqlite3'
    if (-not $env:EZCARE_UI_PORT) { $env:EZCARE_UI_PORT = '5181' }
    if (-not $env:EZCARE_API_PORT) { $env:EZCARE_API_PORT = '8781' }
    & (Join-Path $PSScriptRoot 'start.ps1') -NoBrowser:$NoBrowser
} finally {
    [Environment]::SetEnvironmentVariable('EZCARE_FICTIONAL_DEMO', $previousDemo, 'Process')
    [Environment]::SetEnvironmentVariable('DATABASE_PATH', $previousDatabase, 'Process')
    [Environment]::SetEnvironmentVariable('EZCARE_UI_PORT', $previousUi, 'Process')
    [Environment]::SetEnvironmentVariable('EZCARE_API_PORT', $previousApi, 'Process')
}
