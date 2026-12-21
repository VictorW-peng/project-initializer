#Requires -Version 5.1
[CmdletBinding(PositionalBinding=$false)]
param([ValidateNotNullOrEmpty()][string[]]$Services)
& (Join-Path $PSScriptRoot 'dev.ps1') install @PSBoundParameters
