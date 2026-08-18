[CmdletBinding()]
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$HandoverArguments
)

$repositoryRoot = Split-Path -Parent $PSScriptRoot
$sourceRoot = Join-Path $repositoryRoot "src"
$previousPythonPath = $env:PYTHONPATH

try {
    if ($previousPythonPath) {
        $env:PYTHONPATH = "$sourceRoot$([IO.Path]::PathSeparator)$previousPythonPath"
    }
    else {
        $env:PYTHONPATH = $sourceRoot
    }
    & python -m portal_watcher.handover_cli @HandoverArguments
    exit $LASTEXITCODE
}
finally {
    $env:PYTHONPATH = $previousPythonPath
}
