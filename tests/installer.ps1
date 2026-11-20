# Native Windows PowerShell, fake trees only; no BOINC/SSH/process operations.
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'installer_fixture.ps1')
function LastLog { Get-Content -Raw ((Get-ChildItem (Join-Path $Root 'logs') | Sort-Object LastWriteTime | Select-Object -Last 1).FullName) }
function Run($Action, $Backup = '', $Pub = '') { & $Installer -Action $Action -TestRoot $Root -BackupPath $Backup -HostKeyPub $Pub }
function Refuses($Action, $Pattern, $Pub = '') {
    $before = Snapshot $Data
    $failed = $false
    try { Run $Action '' $Pub } catch { $failed = $true; Assert ($_.ToString() -match $Pattern) $_.ToString() }
    Assert $failed "Expected rejection: $Pattern"
    Assert ((Snapshot $Data) -ceq $before) 'Rejected operation changed BOINC data'
}
Put (Join-Path $Data 'slots\0\checkpoint') 'science state'
Put (Join-Path $Project 'stock.exe') 'stock application'
Put (Join-Path $Data 'hidden-state') 'hidden state'
(Get-Item -LiteralPath (Join-Path $Data 'hidden-state')).Attributes = 'Hidden'
New-Item -ItemType Directory -Path (Join-Path $Data 'empty-directory') | Out-Null
$stock = Snapshot $Data
try {
    Refuses Install ([regex]::Escape($ledgerFolder))
    Assert (-not (Test-Path (Join-Path $Root 'events.log'))) 'Ledger preflight stopped the client'
    [IO.Directory]::CreateDirectory($ledgerFolder) | Out-Null
    $ledger = Join-Path $ledgerFolder 'jobs.jsonl'
    Refuses Install ([regex]::Escape($ledger))
    Put $ledger 'existing ledger'
    $lock = [IO.File]::Open($ledger, 'Open', 'Read', 'Read')
    try { Refuses Install ([regex]::Escape($ledger)) } finally { $lock.Dispose() }
    Assert ([IO.File]::ReadAllText($ledger) -ceq 'existing ledger') 'Ledger preflight changed file'
    Assert (-not (Test-Path (Join-Path $Root 'events.log'))) 'Ledger file preflight stopped the client'
    Write-Output 'PASS ledger preflight rejects missing and write-locked files'
    foreach ($manifest in @('app_info.xml','app_config.xml')) {
        Put (Join-Path $Project $manifest) '<foreign/>'
        Refuses Install 'foreign'
        Remove-Item -LiteralPath (Join-Path $Project $manifest)
    }
    # Manual installs have package files and a private config, but no ownership marker.
    $currentXml = [IO.File]::ReadAllText((Join-Path $Package 'app_info.xml'))
    $manualCfg = "host=owner-card`r`nuser=fixture`r`nssh_key=private-key`r`nknown_hosts=C:\Users\xuzhi\Documents\gcc_knc\.work\_state\card\known_hosts`r`nssh_path=fake-ssh`r`nscp_path=fake-scp`r`n"
    foreach ($kind in @('byte-identical','CRLF-normalized','older')) {
        foreach ($file in Get-ChildItem -LiteralPath $Package) { Copy-Item -LiteralPath $file.FullName -Destination $Project -Force }
        $manualXml = $currentXml
        if ($kind -eq 'CRLF-normalized') { $manualXml = $manualXml.Replace("`n", "`r`n") }
        if ($kind -eq 'older') { $manualXml = $manualXml.Replace('<copy_file/>', '').Replace('<open_name>graphics_app</open_name>', '') }
        Put (Join-Path $Project 'app_info.xml') $manualXml
        Put (Join-Path $Project 'knc_wrapper.cfg') $manualCfg
        Put (Join-Path $Project 'app_config.xml') "<app_config>`n  <project_max_concurrent>1</project_max_concurrent>`n</app_config>`n"
        if ($kind -eq 'older') { Remove-Item -LiteralPath (Join-Path $Project 'app_config.xml') }
        $manual = Snapshot $Data
        # Update keeps every config byte except known_hosts=, which moves to the project pin (S13-08).
        $repinnedCfg = $manualCfg.Replace('known_hosts=C:\Users\xuzhi\Documents\gcc_knc\.work\_state\card\known_hosts', 'known_hosts=' + $PinPath)
        if ($kind -eq 'byte-identical') {
            Put (Join-Path $Root 'control.json') '{"Cancel":true}'
            Run Install
            Assert ((Snapshot $Data) -ceq $manual) 'Cancelled adoption changed data'
            Put (Join-Path $Root 'control.json') '{}'
        }
        if ($kind -eq 'older') {
            Put (Join-Path $Root 'control.json') '{"FailAfterCopy":true}'
            Refuses Install 'injected'
            Put (Join-Path $Root 'control.json') '{}'
        }
        Run Install
        $marker = Get-Content -Raw (Join-Path $Project '.knc-boinc-install.json') | ConvertFrom-Json
        Assert ($marker.Brand -eq 'knc-boinc-installer-v1' -and $marker.Files.Count -eq ($names.Count + 4)) 'Adoption inventory missing'
        Assert ([IO.File]::ReadAllText((Join-Path $Project 'knc_wrapper.cfg')) -ceq $repinnedCfg) 'Adoption changed config bytes other than known_hosts'
        Assert ([IO.File]::ReadAllText($PinPath) -ceq "owner-card ssh-ed25519 $SharedKey`n") 'Adoption pin is not the shared entry for the configured host'
        Assert ([IO.File]::ReadAllText((Join-Path $Project 'app_info.xml')) -ceq $currentXml) 'Adoption did not update manifest'
        $manualBackup = (Get-Content -Raw (Join-Path $Root 'last-result.json') | ConvertFrom-Json).Backup
        Assert ((Snapshot (Join-Path $manualBackup 'data')) -ceq $manual) 'Adoption backup differs from manual install'
        Assert ((Get-Content -Raw ((Get-ChildItem (Join-Path $Root 'logs') | Sort-Object LastWriteTime | Select-Object -Last 1).FullName)) -match 'Adopted') 'Adoption decision not logged'
        Run Uninstall
        Assert ((Snapshot $Data) -ceq $stock) 'Adopted inventory uninstall changed stock files'
        Write-Output ("PASS adoption: $kind manual install, inventory, config bytes, backup, update, uninstall")
    }
    # Each lookalike must leave the entire fake BOINC data tree unchanged.
    foreach ($kind in @('extra-file','wrong-version','wrong-main','missing-config','foreign-app-config')) {
        $foreignXml = $currentXml
        if ($kind -eq 'extra-file') { $foreignXml = $foreignXml.Replace('</app_info>', '<file_info><name>foreign.exe</name></file_info></app_info>') }
        if ($kind -eq 'wrong-version') { $foreignXml = $foreignXml.Replace('<version_num>196</version_num>', '<version_num>197</version_num>') }
        if ($kind -eq 'wrong-main') { $foreignXml = $foreignXml.Replace('<main_program/>', '').Replace('<file_name>milkyway_nbody.mic</file_name>', '<file_name>milkyway_nbody.mic</file_name><main_program/>') }
        if ($kind -ne 'missing-config') { Put (Join-Path $Project 'knc_wrapper.cfg') $manualCfg }
        if ($kind -eq 'foreign-app-config') { Put (Join-Path $Project 'app_config.xml') '<app_config><project_max_concurrent>9</project_max_concurrent></app_config>' }
        Put (Join-Path $Project 'app_info.xml') $foreignXml
        Refuses Install 'foreign'
        foreach ($n in @('app_info.xml','app_config.xml','knc_wrapper.cfg')) {
            $path = Join-Path $Project $n
            if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path }
        }
    }
    Write-Output 'PASS adoption: truly foreign/incomplete manifests refused without data changes'
    Put (Join-Path $Package 'extra.dll') 'undeclared'
    Refuses Install 'inventory'
    Remove-Item -LiteralPath (Join-Path $Package 'extra.dll')
    Put (Join-Path $Root 'control.json') '{"Cancel":true}'
    Run Install
    Assert ((Snapshot $Data) -ceq $stock) 'Cancel changed data'
    Put (Join-Path $Root 'control.json') '{"StopTimeout":true}'
    Refuses Install 'still running'
    Put (Join-Path $Root 'control.json') '{}'
    Run Install
    Assert (Test-Path (Join-Path $Project '.knc-boinc-install.json')) 'No ownership marker'
    Assert ((Get-Content -Raw (Join-Path $Project 'app_config.xml')) -match '<project_max_concurrent>1') 'Concurrency absent'
    $written = Get-Content (Join-Path $Project 'knc_wrapper.cfg')
    foreach ($setting in @('card_booking=1',('booking_ledger=' + (Join-Path $ledgerFolder 'jobs.jsonl')),'checkpoint_interval=120')) {
        Assert ($written -contains $setting) "Missing installed setting $setting"
    }
    $backup = (Get-Content -Raw (Join-Path $Root 'last-result.json') | ConvertFrom-Json).Backup
    Assert ((Snapshot (Join-Path $backup 'data')) -ceq $stock) 'Backup differs from full original tree'
    # S13-08 (d): exact pin line in the project, cfg points at it, nothing at gcc_knc.
    $written = Get-Content (Join-Path $Project 'knc_wrapper.cfg')
    Assert ($written -contains ('known_hosts=' + $PinPath)) 'cfg known_hosts does not name the project pin'
    Assert (-not ($written -match 'gcc_knc')) 'cfg still points at gcc_knc'
    Assert ([IO.File]::ReadAllText($PinPath) -ceq "192.168.1.100 ssh-ed25519 $SharedKey`n") 'Fallback pin is not the shared ED25519 entry'
    Assert ((LastLog) -match 'transitional fallback') 'Fallback copy not reported as transitional'
    $ownerKey = New-Ed25519Base64
    $pub = Join-Path $Root 'ssh_host_ed25519_key.pub'
    Put $pub "ssh-ed25519 $ownerKey root@mic0`r`n"
    Run Install '' $pub
    Assert ([IO.File]::ReadAllText($PinPath) -ceq "192.168.1.100 ssh-ed25519 $ownerKey`n") 'Owner .pub did not produce the exact pin line'
    Assert ((LastLog) -notmatch 'transitional fallback') 'Owner pin reported as fallback'
    Put (Join-Path $Root 'rsa.pub') 'ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAAAgQC7 root@mic0'
    Refuses Install 'ED25519' (Join-Path $Root 'rsa.pub')
    Put (Join-Path $Root 'private_key') "-----BEGIN OPENSSH PRIVATE KEY-----`nb3BlbnNzaC1rZXktdjEAAAAA`n-----END OPENSSH PRIVATE KEY-----`n"
    Refuses Install 'ED25519' (Join-Path $Root 'private_key')
    Write-Output 'PASS host key pin: exact project pin from .pub, cfg points at it, fallback labelled, bad keys refused'
    $edited = (Get-Content -Raw (Join-Path $Project 'knc_wrapper.cfg')) -replace 'host=192\.168\.1\.100', 'host=owner-card'
    Put (Join-Path $Project 'knc_wrapper.cfg') $edited
    $cfg = Get-Content -Raw (Join-Path $Project 'knc_wrapper.cfg')
    Put (Join-Path $Package 'knc_wrapper.exe') 'updated fixture binary'
    Run Install
    Assert ((Get-Content -Raw (Join-Path $Project 'knc_wrapper.exe')) -ceq 'updated fixture binary') 'Update kept old binary'
    Assert ((Get-Content -Raw (Join-Path $Project 'knc_wrapper.cfg')) -ceq $cfg) 'Update lost config'
    Assert ([IO.File]::ReadAllText($PinPath) -ceq "owner-card ssh-ed25519 $ownerKey`n") 'Update without .pub lost the owner key or the configured host'
    $ownedConfig = Get-Content -Raw (Join-Path $Project 'app_config.xml')
    Put (Join-Path $Project 'app_config.xml') '<foreign/>'
    Refuses Uninstall 'foreign'
    Put (Join-Path $Project 'app_config.xml') $ownedConfig
    Run Uninstall
    Assert ((Snapshot $Data) -ceq $stock) 'Uninstall did not remove exactly our files'
    Run Install
    $installed = Snapshot $Data
    Put (Join-Path $Root 'control.json') '{"FailAfterCopy":true}'
    Refuses Install 'injected'
    Assert ((Snapshot $Data) -ceq $installed) 'Failed update was not rolled back'
    Put (Join-Path $Root 'control.json') '{}'
    Run Restore $backup
    Assert ((Snapshot $Data) -ceq $stock) 'Restore differs from selected backup'
    $safety = (Get-Content -Raw (Join-Path $Root 'last-result.json') | ConvertFrom-Json).Backup
    Assert ((Snapshot (Join-Path $safety 'data')) -ceq $installed) 'Restore lost current-state safety backup'
    $events = Get-Content (Join-Path $Root 'events.log')
    Assert ($events -contains 'quit' -and $events -contains 'start') 'Lifecycle adapters not exercised'
    Assert (@(Get-ChildItem (Join-Path $Root 'logs') -Filter '*.log').Count -ge 12) 'Missing per-run logs'
    $release = Join-Path $Repo 'dist\knc-boinc-installer'
    if (Test-Path -LiteralPath $release) {
        foreach ($file in Get-ChildItem (Join-Path $release '*.ps1')) {
            $tokens = $null; $parseErrors = $null
            [Management.Automation.Language.Parser]::ParseFile($file.FullName, [ref]$tokens, [ref]$parseErrors) | Out-Null
            Assert (-not $parseErrors) ($parseErrors | Out-String)
        }
        . (Join-Path $release 'Check-Package.ps1')
        $checkedFiles = @(Assert-Package (Join-Path $release 'package'))
        foreach ($name in @('Install KNC BOINC.cmd','Uninstall KNC BOINC.cmd','Restore KNC BOINC backup.cmd')) {
            $cmd = [IO.File]::ReadAllText((Join-Path $release $name))
            Assert ($cmd.Contains('WindowsPowerShell' + [char]92 + 'v1.0' + [char]92 + 'powershell.exe')) ('Invalid launcher: ' + $name)
            Assert ($cmd -notmatch '[\u0000-\u0008\u000b\u000c\u000e-\u001f]') ('Control character in launcher: ' + $name)
        }
        Write-Output ('PASS release: PowerShell syntax, three launchers, native package check (' + $checkedFiles.Count + ' files)')
    }
    Write-Output 'PASS installer: install, update/config preservation, foreign manifests unchanged, uninstall, full restore/safety backup'
    Write-Output 'PASS safety: package rejection, cancellation, quit timeout, rollback, fake lifecycle, per-run logs'
    Write-Output ('Fixtures retained: ' + $Root)
} catch { Write-Output ('FAIL installer: ' + $_); throw }
