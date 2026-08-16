$ErrorActionPreference = 'Stop'

function Test-Command {
    param(
        [Parameter(Mandatory=$true)][string]$Name,
        [Parameter(Mandatory=$true)][string]$VersionArguments
    )

    $command = Get-Command $Name -ErrorAction SilentlyContinue
    if (-not $command) {
        Write-Host "[FAIL] $Name is not available on PATH"
        return $false
    }

    try {
        $version = & $Name $VersionArguments.Split(' ') 2>&1 | Select-Object -First 1
        Write-Host "[OK] $Name: $version"
        return $true
    }
    catch {
        Write-Host "[FAIL] $Name exists but version check failed: $($_.Exception.Message)"
        return $false
    }
}

Write-Host 'Agent Josh self-hosted runner prerequisite check'
Write-Host "Host: $env:COMPUTERNAME"
Write-Host "User: $env:USERNAME"
Write-Host "PowerShell: $($PSVersionTable.PSVersion)"
Write-Host "Working directory: $(Get-Location)"

$checks = @()
$checks += Test-Command -Name 'git' -VersionArguments '--version'
$checks += Test-Command -Name 'py' -VersionArguments '--version'
$checks += Test-Command -Name 'node' -VersionArguments '--version'

$requiredPaths = @(
    'backend\requirements.txt',
    'backend\requirements-dev.txt',
    'tests',
    'evals',
    'extension'
)

foreach ($path in $requiredPaths) {
    if (Test-Path $path) {
        Write-Host "[OK] repository path exists: $path"
        $checks += $true
    }
    else {
        Write-Host "[FAIL] repository path missing: $path"
        $checks += $false
    }
}

# Deliberately report only whether secret-shaped variables are present, never values.
$secretNames = @(
    'OPEN_ARENA_TOKEN',
    'OPENAI_API_KEY',
    'ANTHROPIC_API_KEY',
    'ONESOURCE_CLIENT_SECRET',
    'HIGHQ_API_KEY'
)

$presentSecrets = @()
foreach ($name in $secretNames) {
    $value = [Environment]::GetEnvironmentVariable($name)
    if (-not [string]::IsNullOrWhiteSpace($value)) {
        $presentSecrets += $name
    }
}

if ($presentSecrets.Count -eq 0) {
    Write-Host '[OK] no known secret environment variables are present in this shell'
}
else {
    Write-Host ('[WARN] secret environment variable names present (values not read or printed): ' + ($presentSecrets -join ', '))
    Write-Host '[WARN] keep initial runner smoke tests credential-free; use approved scoped secret storage only when a reviewed integration workflow requires it'
}

if ($checks -contains $false) {
    Write-Error 'Runner prerequisite check failed. Resolve the failed prerequisite(s) before registering or enabling local integration workflows.'
}

Write-Host '[OK] runner prerequisite check completed'
