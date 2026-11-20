# S13-08 helper for tests/hostkey.sh: run the real installer (test mode, fake BOINC tree) with
# the card's public key and print the fixture root and the known_hosts= the installer wrote.
param([string]$Root = '', [Parameter(Mandatory)][string]$Pub)
$ErrorActionPreference = 'Stop'
if ($Root) {
    $Installer = Join-Path (Split-Path -Parent $PSScriptRoot) 'packaging\installer\Installer.ps1'
    $Project = Join-Path $Root 'data\projects\milkyway.cs.rpi.edu_milkyway'
} else {
    . (Join-Path $PSScriptRoot 'installer_fixture.ps1')
    Put (Join-Path $ledgerFolder 'jobs.jsonl') ''
}
& $Installer -Action Install -TestRoot $Root -HostKeyPub $Pub
$line = @(Get-Content (Join-Path $Project 'knc_wrapper.cfg') | Where-Object { $_ -match '^known_hosts=' })
if ($line.Count -ne 1) { throw 'installer cfg has no single known_hosts line' }
Write-Output ('ROOT=' + $Root)
Write-Output ('KNOWN_HOSTS=' + $line[0].Substring(12))
