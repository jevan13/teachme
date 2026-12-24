[CmdletBinding()]
param(
    [switch]$NoBrowser,
    [switch]$SkipVllm,
    [ValidateRange(10, 1800)]
    [int]$VllmStartupTimeoutSeconds = 600
)

$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Create the TeachMe virtual environment and install requirements.txt first. See README.md.'
}
$docker = (Get-Command docker.exe -ErrorAction Stop).Source
$npx = (Get-Command npx.cmd -ErrorAction Stop).Source

function Wait-ForApp($Name, $Process, $Url, $ErrorLog) {
    $ProgressPreference = 'SilentlyContinue'
    $deadline = (Get-Date).AddSeconds(45)
    do {
        if ($Process.HasExited) { break }
        try {
            $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2
            if ($response.StatusCode -eq 200) { return }
        } catch {
            Start-Sleep -Milliseconds 500
        }
    } while ((Get-Date) -lt $deadline)
    throw "$Name did not start. See $ErrorLog."
}

function Wait-ForVllm {
    $ProgressPreference = 'SilentlyContinue'
    $deadline = (Get-Date).AddSeconds($VllmStartupTimeoutSeconds)
    Write-Host 'Waiting for vLLM to load its model on port 8002...'
    do {
        $state = & $docker inspect --format '{{.State.Running}}' teachme-vllm
        if ($LASTEXITCODE -ne 0 -or $state -ne 'true') {
            throw 'vLLM stopped during startup. Check docker logs teachme-vllm.'
        }
        try {
            $response = Invoke-WebRequest -Uri 'http://127.0.0.1:8002/health' -UseBasicParsing -TimeoutSec 3
            if ($response.StatusCode -eq 200) { return }
        } catch {
            Start-Sleep -Seconds 2
        }
    } while ((Get-Date) -lt $deadline)
    throw 'vLLM did not become ready. Check docker logs teachme-vllm, or increase -VllmStartupTimeoutSeconds.'
}

$processes = @()
$startedPostgres = $false
$startedVllm = $false
$compose = @('compose')
$inspectorEnvironment = @{
    HOST = '127.0.0.1'
    CLIENT_PORT = '6274'
    MCP_SANDBOX_PORT = '6275'
    MCP_APP_ORIGIN_PORT = '6278'
    MCP_AUTO_OPEN_ENABLED = if ($NoBrowser) { 'false' } else { 'true' }
}
$previousEnvironment = @{}
Push-Location -LiteralPath $PSScriptRoot
try {
    foreach ($port in 8000, 8001, 6274, 6275, 6278) {
        if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) {
            throw "Port $port is already in use. Stop the existing service before launching TeachMe."
        }
    }

    & $python -m teachme.config
    if ($LASTEXITCODE -ne 0) { throw 'Could not set up .env.' }

    & $docker info --format '{{.ServerVersion}}' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop and wait for its engine before launching TeachMe.' }
    if (-not $SkipVllm) {
        $vllmRunning = & $docker inspect --format '{{.State.Running}}' teachme-vllm
        if ($LASTEXITCODE -ne 0) {
            throw 'Create the teachme-vllm container using docs/development.md, or use -SkipVllm for OpenAI.'
        }
    }
    $running = & $docker @compose ps -q --status running postgres
    if ($LASTEXITCODE -ne 0) { throw 'Docker Compose is unavailable. Check that Docker Desktop is running.' }
    $startedPostgres = -not [bool]$running
    & $docker @compose up -d --wait postgres
    if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL did not start.' }

    if (-not $SkipVllm) {
        $startedVllm = $vllmRunning -ne 'true'
        if ($startedVllm) {
            & $docker start teachme-vllm | Out-Null
            if ($LASTEXITCODE -ne 0) { throw 'vLLM did not start. Check Docker GPU support.' }
        }
        Wait-ForVllm
        Write-Host 'vLLM ready  http://127.0.0.1:8002'
    }

    $logs = Join-Path $PSScriptRoot 'output\launcher'
    New-Item -ItemType Directory -Path $logs -Force | Out-Null
    $apps = @(
        @{ Name = 'User app'; Module = 'teachme.api:app'; Port = 8000; Path = '/'; Log = 'user' }
        @{ Name = 'Admin app'; Module = 'teachme.admin_api:app'; Port = 8001; Path = '/docs'; Log = 'admin' }
    )
    foreach ($app in $apps) {
        $stdout = Join-Path $logs "$($app.Log).log"
        $stderr = Join-Path $logs "$($app.Log).error.log"
        $arguments = @('-m', 'uvicorn', $app.Module, '--host', '127.0.0.1', '--port', $app.Port)
        $process = Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $PSScriptRoot `
            -WindowStyle Hidden -RedirectStandardOutput $stdout -RedirectStandardError $stderr -PassThru
        $processes += $process
        $app.Process = $process
        $app.ErrorLog = $stderr
        $app.Url = "http://127.0.0.1:$($app.Port)$($app.Path)"
    }
    foreach ($app in $apps) {
        Wait-ForApp $app.Name $app.Process $app.Url $app.ErrorLog
        Write-Host "$($app.Name)  $($app.Url)"
    }

    foreach ($name in $inspectorEnvironment.Keys) {
        $previousEnvironment[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
        [Environment]::SetEnvironmentVariable($name, $inspectorEnvironment[$name], 'Process')
    }
    Write-Host 'Starting MCP Inspector. Open the authenticated URL it prints, then choose Connect.'
    Write-Host 'Press Ctrl+C in this terminal to stop the launcher.'
    # npm uses this Node version for Inspector without changing the system Node installation.
    & $npx -y '--package=node@22.23.4' '--package=@modelcontextprotocol/inspector@2.19.0' -- `
        mcp-inspector '.\.venv\Scripts\python.exe' -m teachme.mcp_server
    if ($LASTEXITCODE -ne 0) { throw "MCP Inspector exited with code $LASTEXITCODE." }
} finally {
    foreach ($name in $previousEnvironment.Keys) {
        [Environment]::SetEnvironmentVariable($name, $previousEnvironment[$name], 'Process')
    }
    foreach ($process in $processes) {
        if (-not $process.HasExited) {
            & taskkill.exe /PID $process.Id /T /F | Out-Null
        }
    }
    try {
        if ($startedVllm) {
            & $docker stop teachme-vllm
            if ($LASTEXITCODE -ne 0) { Write-Warning 'Could not stop vLLM. Run docker stop teachme-vllm.' }
        }
    } finally {
        try {
            if ($startedPostgres) {
                & $docker @compose stop postgres
                if ($LASTEXITCODE -ne 0) { Write-Warning 'Could not stop PostgreSQL. Run docker compose stop postgres.' }
            }
        } finally {
            Pop-Location
        }
    }
}
