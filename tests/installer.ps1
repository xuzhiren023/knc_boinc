# Native Windows PowerShell, fake trees only; no BOINC/SSH/process operations.
$ErrorActionPreference = 'Stop'
$Repo = Split-Path -Parent $PSScriptRoot
$Installer = Join-Path $Repo 'packaging\installer\Installer.ps1'
$Root = Join-Path $Repo ('build\installer-tests\' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $Root | Out-Null
Set-Content -LiteralPath (Join-Path $Root '.test-only') -Value 'KNC installer fixture'
function Assert($Condition, $Message) { if (-not $Condition) { throw $Message } }
function Put($Path, $Text) { [IO.Directory]::CreateDirectory((Split-Path -Parent $Path)) | Out-Null; [IO.File]::WriteAllText($Path, $Text) }
function Snapshot($Path) {
    @((Get-ChildItem -LiteralPath $Path -Recurse -Force | Sort-Object FullName | ForEach-Object {
        if ($_.PSIsContainer) { 'D:' + $_.FullName.Substring($Path.Length) }
        else { $_.FullName.Substring($Path.Length) + ':' + (Get-FileHash -LiteralPath $_.FullName).Hash }
    })) -join "`n"
}
function Run($Action, $Backup = '') { & $Installer -Action $Action -TestRoot $Root -BackupPath $Backup }
function Refuses($Action, $Pattern) {
    $before = Snapshot $Data
    $failed = $false
    try { Run $Action } catch { $failed = $true; Assert ($_.ToString() -match $Pattern) $_.ToString() }
    Assert $failed "Expected rejection: $Pattern"
    Assert ((Snapshot $Data) -ceq $before) 'Rejected operation changed BOINC data'
}
$Data = Join-Path $Root 'data'
$Project = Join-Path $Data 'projects\milkyway.cs.rpi.edu_milkyway'
$Package = Join-Path $Root 'package'
New-Item -ItemType Directory -Path $Package, $Project | Out-Null
Put (Join-Path $Data 'client_state.xml') '<client_state><project><master_url>https://milkyway.cs.rpi.edu/milkyway/</master_url></project></client_state>'
Put (Join-Path $Data 'slots\0\checkpoint') 'science state'
Put (Join-Path $Project 'stock.exe') 'stock application'
Put (Join-Path $Data 'hidden-state') 'hidden state'
(Get-Item -LiteralPath (Join-Path $Data 'hidden-state')).Attributes = 'Hidden'
New-Item -ItemType Directory -Path (Join-Path $Data 'empty-directory') | Out-Null
$stock = Snapshot $Data
$names = @('knc_wrapper.exe','knc_nbody_graphics.exe','knc_wrapper.cfg.example','milkyway_nbody.mic','cygwin1.dll','cyggcc_s-seh-1.dll','cygstdc++-6.dll','cygiconv-2.dll','cygintl-8.dll','libgomp.so.1')
$xml = '<app_info><app><name>milkyway_nbody</name></app>'
foreach ($n in $names) {
    Put (Join-Path $Package $n) ('fixture ' + $n)
    $xml += '<file_info><name>' + $n + '</name>'
    if ($n -in @('knc_wrapper.exe','knc_nbody_graphics.exe')) { $xml += '<executable/>' }
    $xml += '</file_info>'
}
$xml += '<app_version><app_name>milkyway_nbody</app_name><version_num>196</version_num><platform>windows_x86_64</platform><plan_class>mt</plan_class><avg_ncpus>1</avg_ncpus><max_ncpus>1</max_ncpus>'
foreach ($n in $names) {
    $xml += '<file_ref><file_name>' + $n + '</file_name>'
    if ($n -eq 'knc_wrapper.exe') { $xml += '<main_program/>' } else { $xml += '<copy_file/>' }
    if ($n -eq 'knc_nbody_graphics.exe') { $xml += '<graphics_app/><open_name>graphics_app</open_name>' }
    $xml += '</file_ref>'
}
Put (Join-Path $Package 'app_info.xml') (($xml + '</app_version></app_info>') -replace '><', ">`n<")
try {
    $ledgerFolder = Join-Path $Root 'card-coordination'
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
    $manualCfg = "host=owner-card`r`nuser=fixture`r`nssh_key=private-key`r`nknown_hosts=pinned-hosts`r`nssh_path=fake-ssh`r`nscp_path=fake-scp`r`n"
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
        $configHash = (Get-FileHash (Join-Path $Project 'knc_wrapper.cfg')).Hash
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
        Assert ($marker.Brand -eq 'knc-boinc-installer-v1' -and $marker.Files.Count -eq ($names.Count + 3)) 'Adoption inventory missing'
        Assert ((Get-FileHash (Join-Path $Project 'knc_wrapper.cfg')).Hash -ceq $configHash) 'Adoption changed config bytes'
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
    Assert ((Get-Content -Raw (Join-Path $Project 'knc_wrapper.cfg')) -match 'known_hosts=') 'No pinned host identity'
    $written = Get-Content (Join-Path $Project 'knc_wrapper.cfg')
    foreach ($setting in @('card_booking=1',('booking_ledger=' + (Join-Path $ledgerFolder 'jobs.jsonl')),'checkpoint_interval=120')) {
        Assert ($written -contains $setting) "Missing installed setting $setting"
    }
    $backup = (Get-Content -Raw (Join-Path $Root 'last-result.json') | ConvertFrom-Json).Backup
    Assert ((Snapshot (Join-Path $backup 'data')) -ceq $stock) 'Backup differs from full original tree'
    $edited = (Get-Content -Raw (Join-Path $Project 'knc_wrapper.cfg')) -replace 'host=fake-card', 'host=owner-card'
    Put (Join-Path $Project 'knc_wrapper.cfg') $edited
    $cfg = Get-Content -Raw (Join-Path $Project 'knc_wrapper.cfg')
    Put (Join-Path $Package 'knc_wrapper.exe') 'updated fixture binary'
    Run Install
    Assert ((Get-Content -Raw (Join-Path $Project 'knc_wrapper.exe')) -ceq 'updated fixture binary') 'Update kept old binary'
    Assert ((Get-Content -Raw (Join-Path $Project 'knc_wrapper.cfg')) -ceq $cfg) 'Update lost config'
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
