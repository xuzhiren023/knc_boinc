# Card host-key pin (S13-08); Windows PowerShell 5.1. The project's knc_known_hosts holds one
# line, "<host> ssh-ed25519 <base64>", the wrapper's only trust source for the card.
# See docs/card-host-key.md.
$PinName = 'knc_known_hosts'
$SharedKnownHosts = 'C:\Users\xuzhi\Documents\gcc_knc\.work\_state\card\known_hosts'
function Test-Ed25519Blob($Base64) {
    try { $blob = [Convert]::FromBase64String($Base64) } catch { return $false }
    $head = [byte[]](0,0,0,11) + [Text.Encoding]::ASCII.GetBytes('ssh-ed25519') + [byte[]](0,0,0,32)
    if ($blob.Length -ne $head.Length + 32) { return $false }
    for ($i = 0; $i -lt $head.Length; $i++) { if ($blob[$i] -ne $head[$i]) { return $false } }
    return [Convert]::ToBase64String($blob) -ceq $Base64
}
function Get-KeyFingerprint($Base64) {
    $sha = [Security.Cryptography.SHA256]::Create()
    return 'SHA256:' + [Convert]::ToBase64String($sha.ComputeHash([Convert]::FromBase64String($Base64))).TrimEnd('=')
}
# The owner's ssh_host_ed25519_key.pub for the card (one OpenSSH public key line).
function Read-PubKey($Path) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { throw "Card public key not found: $Path" }
    $lines = @([IO.File]::ReadAllLines($Path) | Where-Object { $_.Trim() })
    $fields = if ($lines.Count -eq 1) { @($lines[0].Trim() -split '\s+') } else { @() }
    if ($fields.Count -lt 2 -or $fields[0] -cne 'ssh-ed25519' -or -not (Test-Ed25519Blob $fields[1])) {
        throw "Not one OpenSSH ED25519 public key line (ssh_host_ed25519_key.pub): $Path"
    }
    return $fields[1]
}
# Transitional fallback: the single ED25519 entry for this host in a known_hosts file.
function Read-KnownHostsKey($Path, $CardHost) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { throw "No card public key given and no shared known_hosts at $Path" }
    $keys = @()
    foreach ($line in [IO.File]::ReadAllLines($Path)) {
        $fields = @($line.Trim() -split '\s+')
        if ($fields.Count -lt 3 -or $fields[0].StartsWith('#') -or $fields[1] -cne 'ssh-ed25519') { continue }
        if (($fields[0] -split ',') -ccontains $CardHost) { $keys += $fields[2] }
    }
    $keys = @($keys | Select-Object -Unique)
    if ($keys.Count -ne 1 -or -not (Test-Ed25519Blob $keys[0])) {
        throw "Expected one ED25519 key for $CardHost in $Path, found $($keys.Count); give the card's ssh_host_ed25519_key.pub"
    }
    return $keys[0]
}
function Get-ConfigValue($Config, $Key) {
    $m = [regex]::Match($Config, '(?m)^[ \t]*' + $Key + '[ \t]*=[ \t]*([^\r\n]*?)[ \t]*\r?$')
    if ($m.Success) { return $m.Groups[1].Value } else { return '' }
}
# Point known_hosts= at the pin; every other byte of the config stays as it was.
function Set-KnownHostsLine($Config, $PinPath) {
    $pattern = '(?m)^[ \t]*known_hosts[ \t]*=[^\r\n]*'
    $line = 'known_hosts=' + $PinPath
    if ([regex]::IsMatch($Config, $pattern)) {
        return [regex]::Replace($Config, $pattern, [Text.RegularExpressions.MatchEvaluator] { param($m) $line })
    }
    $newline = if ($Config.Contains("`r`n")) { "`r`n" } else { "`n" }
    if ($Config -and -not $Config.EndsWith("`n")) { $Config += $newline }
    return $Config + $line + $newline
}
