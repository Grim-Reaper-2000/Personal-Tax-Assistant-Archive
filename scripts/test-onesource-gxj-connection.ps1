[CmdletBinding()]
param(
    [switch]$Migrate,
    [switch]$Status,
    [float]$Timeout = 30
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$script = Join-Path $PSScriptRoot "test-onesource-connection.ps1"
& $script -TenantId gxj -Migrate:$Migrate -Status:$Status -Timeout $Timeout
exit $LASTEXITCODE
