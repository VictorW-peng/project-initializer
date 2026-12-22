#Requires -Version 5.1
param(
    [Parameter(Mandatory, Position=0)]
    [ValidateSet('start', 'stop')][string]$Action,
    [Parameter(Position=1)]
    [ValidateSet('local', 'test')][string]$Environment = 'local'
)
$ErrorActionPreference = 'Stop'
if ($Action -eq 'stop' -and $PSBoundParameters.ContainsKey('Environment')) {
    throw 'Usage: dev.ps1 start [local|test] | stop'
}
$root = Split-Path -Parent $PSScriptRoot
$services = @(@SERVICES@)
if ($Action -eq 'stop') { [array]::Reverse($services) }
foreach ($directory in $services) {
    Push-Location -LiteralPath (Join-Path $root $directory)
    try {
        if ($Action -eq 'start') {
            & .\windows\start.ps1 -Environment $Environment
        } else {
            & .\windows\stop.ps1
        }
    } finally {
        Pop-Location
    }
}
