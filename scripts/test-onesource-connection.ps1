[CmdletBinding()]
param(
    [ValidateSet("gxj", "gfn", "6y9")]
    [string]$TenantId = "gxj",
    [switch]$Migrate,
    [switch]$Status,
    [string[]]$Scope,
    [float]$Timeout = 30
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $repoRoot "backend\venv\Scripts\python.exe"
$python = if (Test-Path -LiteralPath $venvPython -PathType Leaf) { $venvPython } else { "python" }
$env:PYTHONPATH = Join-Path $repoRoot "src"

$arguments = @(
    "-m",
    "portal_watcher.onesource_credentials",
    "--tenant-id",
    $TenantId,
    "--timeout",
    [string]$Timeout
)
if ($Migrate) {
    $arguments += "--migrate-runtime-config"
}
if ($Status) {
    $arguments += "--status"
}
else {
    $arguments += "--test-token"
}
foreach ($requestedScope in $Scope) {
    $arguments += @("--scope", $requestedScope)
}

$displayTenant = $TenantId.ToUpperInvariant()
if ($Migrate) {
    Write-Host "Migrating the existing $displayTenant registration into Windows-user-bound encrypted storage."
}
elseif ($Status) {
    Write-Host "Checking the encrypted $displayTenant registration without contacting ONESOURCE."
}
else {
    Write-Host "Requesting a short-lived $displayTenant access token using the encrypted machine-app registration."
}

& $python @arguments
exit $LASTEXITCODE
