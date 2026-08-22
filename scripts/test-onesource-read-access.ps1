[CmdletBinding()]
param(
    [ValidateSet("gxj", "gfn", "6y9")]
    [string]$TenantId = "gxj"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $repoRoot "backend\venv\Scripts\python.exe"
$python = if (Test-Path -LiteralPath $venvPython -PathType Leaf) { $venvPython } else { "python" }
$env:PYTHONPATH = Join-Path $repoRoot "src"
$evidenceDirectory = Join-Path $repoRoot ".pta\onesource-read-access"
$evidencePath = Join-Path $evidenceDirectory "$TenantId-platform-entities.json"

$arguments = @(
    "-m",
    "portal_watcher.platform_entities_live",
    "--local-encrypted-credential",
    "--tenant-id",
    $TenantId,
    "--principal-subject",
    "local-deployment-validator",
    "--human-permission-evidenced",
    "--machine-permission-evidenced",
    "--evidence-output",
    $evidencePath
)
if ($TenantId -eq "gxj") {
    $arguments += "--client-manager"
}

Write-Host "Running one bounded, read-only Common Entities check for $($TenantId.ToUpperInvariant())."
& $python @arguments
exit $LASTEXITCODE
