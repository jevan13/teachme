# Run with PowerShell. These checks use simulated Docker and HTTP responses.
$ErrorActionPreference = 'Stop'
$tokens = $null
$parseErrors = $null
$launcher = Join-Path $PSScriptRoot '..\start-teachme.ps1'
$ast = [System.Management.Automation.Language.Parser]::ParseFile(
    $launcher, [ref]$tokens, [ref]$parseErrors
)
if ($parseErrors.Count) { throw ($parseErrors | Out-String) }
$waitFunction = $ast.Find({
    param($node)
    $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and
    $node.Name -eq 'Wait-ForVllm'
}, $true)
. ([scriptblock]::Create($waitFunction.Extent.Text))

$docker = 'Invoke-TestDocker'
function Invoke-TestDocker {
    $global:LASTEXITCODE = 0
    return $script:containerRunning
}
function Start-Sleep { param($Seconds) }
function Invoke-WebRequest {
    param($Uri, [switch]$UseBasicParsing, $TimeoutSec)
    if ($Uri -ne 'http://127.0.0.1:8002/health') { throw 'Unexpected health endpoint.' }
    $script:requests++
    if ($script:requests -le $script:failures) { throw 'Model is loading.' }
    return [pscustomobject]@{ StatusCode = 200 }
}

$VllmStartupTimeoutSeconds = 10
$script:containerRunning = 'true'
$script:requests = 0
$script:failures = 0
Wait-ForVllm
if ($script:requests -ne 1) { throw 'Ready service was not accepted immediately.' }
Write-Host 'PASS ready service'

$script:requests = 0
$script:failures = 2
Wait-ForVllm
if ($script:requests -ne 3) { throw 'Loading model was not retried.' }
Write-Host 'PASS model loading retries'

$script:containerRunning = 'false'
try {
    Wait-ForVllm
    throw 'Stopped container was accepted.'
} catch {
    if ($_.Exception.Message -notlike '*stopped during startup*') { throw }
}
Write-Host 'PASS stopped container reports actionable error'

$script:containerRunning = 'true'
$script:requests = 0
$script:failures = 10
$VllmStartupTimeoutSeconds = -1
try {
    Wait-ForVllm
    throw 'Unresponsive service was accepted.'
} catch {
    if ($_.Exception.Message -notlike '*did not become ready*') { throw }
}
Write-Host 'PASS startup deadline'
Write-Host 'PASS launcher parses'
