#Requires -RunAsAdministrator
param(
    [Parameter(Mandatory=$true)][string]$Account,
    [switch]$Revoke
)
$ErrorActionPreference = 'Stop'
if (-not [Environment]::Is64BitProcess) { throw 'Use 64-bit PowerShell.' }
$identity = [System.Security.Principal.NTAccount]::new($Account)
$sid = $identity.Translate([System.Security.Principal.SecurityIdentifier])
$user = $sid.Translate([System.Security.Principal.NTAccount])
$key = 'HKLM:\SOFTWARE\MagIDE\Teachers'
if ($Revoke) {
    Remove-ItemProperty -LiteralPath $key -Name $sid.Value
    Write-Host "Revoked teacher access for $user"
} else {
    if (-not (Test-Path -LiteralPath $key)) { New-Item -Path $key -Force | Out-Null }
    New-ItemProperty -LiteralPath $key -Name $sid.Value -PropertyType DWord -Value 1 -Force | Out-Null
    Write-Host "Granted teacher access to $user. Set the private password in MagIDE as this user."
}
