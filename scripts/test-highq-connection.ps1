[CmdletBinding()]
param(
    [string]$ConfigPath,
    [string]$ApiVersion = "14",
    [switch]$PromptAppSecret,
    [switch]$PromptBearerToken,
    [switch]$CheckConfigOnly,
    [switch]$Authorize,
    [switch]$DiscoverSchema,
    [string]$OutputDirectory
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
if (-not $ConfigPath) {
    $ConfigPath = Join-Path $repoRoot ".env.highq.local"
}

if (-not (Test-Path -LiteralPath $ConfigPath -PathType Leaf)) {
    throw "HighQ local configuration was not found at $ConfigPath. Copy the HighQ section from .env.example to this ignored file first."
}

$allowedKeys = @(
    "HIGHQ_BASE_URL",
    "HIGHQ_SITE_ID",
    "HIGHQ_APP_ID",
    "HIGHQ_REDIRECT_URI"
)
$secretKeys = @("HIGHQ_APP_SECRET", "HIGHQ_BEARER_TOKEN")

foreach ($line in Get-Content -LiteralPath $ConfigPath) {
    $trimmed = $line.Trim()
    if (-not $trimmed -or $trimmed.StartsWith("#")) {
        continue
    }
    if ($trimmed -notmatch "^([A-Z][A-Z0-9_]*)=(.*)$") {
        throw "Invalid line in $ConfigPath. Expected NAME=value without PowerShell syntax."
    }

    $name = $Matches[1]
    $value = $Matches[2].Trim()
    if ($secretKeys -contains $name) {
        if ($value) {
            throw "$name must not be stored in $ConfigPath. Leave it blank and use the non-echoed prompt."
        }
        continue
    }
    if ($allowedKeys -notcontains $name) {
        throw "Unsupported setting $name in $ConfigPath."
    }
    Set-Item -LiteralPath ("Env:" + $name) -Value $value
}

$requiredKeys = @("HIGHQ_BASE_URL", "HIGHQ_SITE_ID", "HIGHQ_APP_ID")
$missingKeys = @($requiredKeys | Where-Object { -not (Get-Item -LiteralPath ("Env:" + $_) -ErrorAction SilentlyContinue).Value })
if ($missingKeys.Count -gt 0) {
    throw "Missing HighQ settings: $($missingKeys -join ', ')"
}

$venvPython = Join-Path $repoRoot "backend\venv\Scripts\python.exe"
$python = if (Test-Path -LiteralPath $venvPython -PathType Leaf) { $venvPython } else { "python" }
$env:PYTHONPATH = Join-Path $repoRoot "src"

$exclusiveModes = @(@($Authorize, $CheckConfigOnly, $DiscoverSchema) | Where-Object { $_ })
if ($exclusiveModes.Count -gt 1) {
    throw "-Authorize, -CheckConfigOnly, and -DiscoverSchema cannot be combined."
}

$module = if ($Authorize) {
    "portal_watcher.highq_oauth"
}
elseif ($DiscoverSchema) {
    "portal_watcher.highq_discovery"
}
else {
    "portal_watcher.highq_live"
}
$arguments = @("-m", $module, "--api-version", $ApiVersion)
if ($Authorize) {
    # The OAuth helper receives the bearer and refresh tokens through the local
    # callback and persists them only in the Windows-user-bound encrypted store.
}
elseif ($CheckConfigOnly) {
    $arguments += "--check-config"
}
elseif ($DiscoverSchema) {
    if (-not $OutputDirectory) {
        $OutputDirectory = Join-Path $repoRoot "portal-watcher-report"
    }
    $arguments += @(
        "--output-json", (Join-Path $OutputDirectory "highq-schema-audit.json"),
        "--output-report", (Join-Path $OutputDirectory "highq-schema-audit.md")
    )
}
else {
    if ($PromptBearerToken) {
        $arguments += "--prompt-bearer-token"
    }
    if ($PromptAppSecret) {
        $arguments += "--prompt-app-secret"
    }
}

if ($Authorize) {
    Write-Host "Starting local HighQ authorization. Paste or type into the masked client-secret prompt, then press Enter."
}
elseif ($CheckConfigOnly) {
    Write-Host "Validating the non-secret HighQ configuration without making a network request."
}
elseif ($DiscoverSchema) {
    Write-Host "Exporting the read-only HighQ iSheet schema audit."
}
else {
    Write-Host "Running the bounded, read-only HighQ connection test with the encrypted local credential."
}
$removeAppSecretAfterRun = $false
$secureSecret = $null
$temporaryCredential = $null
if ($Authorize -and [string]::IsNullOrWhiteSpace($env:HIGHQ_APP_SECRET)) {
    $secureSecret = Read-Host "HighQ client secret" -AsSecureString
    $temporaryCredential = New-Object System.Management.Automation.PSCredential("highq", $secureSecret)
    $plainSecret = $temporaryCredential.GetNetworkCredential().Password
    if ([string]::IsNullOrWhiteSpace($plainSecret)) {
        throw "The HighQ client secret cannot be blank."
    }
    $env:HIGHQ_APP_SECRET = $plainSecret
    $plainSecret = $null
    $removeAppSecretAfterRun = $true
}

$processExitCode = 1
try {
    & $python @arguments
    $processExitCode = $LASTEXITCODE
}
finally {
    if ($removeAppSecretAfterRun) {
        Remove-Item -LiteralPath "Env:HIGHQ_APP_SECRET" -ErrorAction SilentlyContinue
    }
    if ($null -ne $secureSecret) {
        $secureSecret.Dispose()
    }
    $temporaryCredential = $null
}
exit $processExitCode
