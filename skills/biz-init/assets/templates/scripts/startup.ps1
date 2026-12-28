#Requires -Version 5.1
param(
    [Parameter(Position=0)][string]$Environment = 'local',
    [string[]]$Services,
    [string]$Target = 'native'
)
$ErrorActionPreference = 'Stop'
$launcher = Get-Command py.exe -ErrorAction SilentlyContinue
$options = @()
if ($launcher) {
    & $launcher.Source -3.13 -B -E -s -c "import sys; sys.exit(sys.version_info[:2] != (3,13))" *> $null
    if ($LASTEXITCODE -eq 0) { $options += '-3.13' }
    else { $launcher = $null }
}
if (!$launcher) { $launcher = Get-Command python.exe -ErrorAction SilentlyContinue }
if (!$launcher) { Write-Output 'Python 3.13.x required. Install Python or use py -3.13.'; exit 2 }
$options += @('-B', '-E', '-s', (Join-Path $PSScriptRoot 'startup.py'), '@ACTION@', $Environment, '--target', $Target)
if ($PSBoundParameters.ContainsKey('Services')) { $options += @('--services', ($Services -join ',')) }
& $launcher.Source @options
exit $LASTEXITCODE
