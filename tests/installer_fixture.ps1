# Dot-sourced fake installer tree (Windows PowerShell 5.1): fixture root, BOINC data, MilkyWay
# project and a package that passes Check-Package. No BOINC/SSH/process operations.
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
# A syntactically valid OpenSSH ED25519 public key blob (algorithm name, 32 key bytes).
function New-Ed25519Base64 {
    $bytes = [byte[]](0,0,0,11) + [Text.Encoding]::ASCII.GetBytes('ssh-ed25519') + [byte[]](0,0,0,32)
    $key = New-Object byte[] 32; (New-Object Security.Cryptography.RNGCryptoServiceProvider).GetBytes($key)
    return [Convert]::ToBase64String($bytes + $key)
}
$Data = Join-Path $Root 'data'
$Project = Join-Path $Data 'projects\milkyway.cs.rpi.edu_milkyway'
$Package = Join-Path $Root 'package'
$PinPath = Join-Path $Project 'knc_known_hosts'
New-Item -ItemType Directory -Path $Package, $Project | Out-Null
Put (Join-Path $Data 'client_state.xml') '<client_state><project><master_url>https://milkyway.cs.rpi.edu/milkyway/</master_url></project></client_state>'
# Stand-in for the GCC-KNC lead's hand-kept file (transitional fallback source).
$SharedKey = New-Ed25519Base64
Put (Join-Path $Root 'gcc-knc-known_hosts') ("# card host key, hand-updated`n192.168.1.100 ssh-ed25519 $SharedKey`nowner-card ssh-ed25519 $SharedKey`n192.168.1.100 ecdsa-sha2-nistp256 AAAAE2VjZHNhLXNoYTItbmlzdHAyNTY=`n")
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
$ledgerFolder = Join-Path $Root 'card-coordination'
