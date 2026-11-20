#!/bin/bash
# S13-08 local transport with a real OpenSSH host-key decision; no network.
# Each wrapper ssh/scp call first runs Windows OpenSSH with the wrapper's own -o/-i options
# against `sshd -i` (ProxyCommand) presenting the private key named in the slot's card-key.
# The Cygwin-built fake client hands its children a minimal Win32 environment; Windows
# OpenSSH needs the user profile variables, which tests/hostkey.sh saves in openssh.env.
# Host-key checking happens before user authentication, so reaching "Permission denied"
# means the pin accepted the card; only then is the operation performed locally in the slot.
set -euo pipefail
source ./openssh.env
card_key=$(cat card-key)
printf '%s\n' "$*" >> transport-calls.txt
args=("$@") probe=() options=() i=0 copy=0
[[ ${args[0]} != -O ]] || copy=1
while ((i < ${#args[@]})); do
    case ${args[i]} in
        --) i=$((i+1)); break ;;
        -O|-T) ;;
        -o) options+=("${args[i+1]}"); probe+=(-o "${args[i+1]}"); i=$((i+1)) ;;
        -i) probe+=(-i "${args[i+1]}"); i=$((i+1)) ;;
        *) echo "stub: unexpected option ${args[i]}" >&2; exit 90 ;;
    esac
    i=$((i+1))
done
rest=("${args[@]:i}")
# The pin must be the only trust source: strict, one file, ED25519, no learning.
# tests/hostkey.sh fails on any line in transport-missing.txt.
for need in StrictHostKeyChecking=yes 'UserKnownHostsFile="*' GlobalKnownHostsFile=none \
            KnownHostsCommand=none HostKeyAlgorithms=ssh-ed25519 UpdateHostKeys=no; do
    found=0
    for o in "${options[@]}"; do [[ $o != $need ]] || found=1; done
    ((found)) || echo "wrapper did not pass -o $need" >> transport-missing.txt
done
if ((copy)); then
    remote=${rest[0]}; [[ $remote == *@*:* ]] || remote=${rest[1]}
    dest=${remote%%:*}
else
    dest=${rest[0]}
fi
openssh=$(cygpath -u C:/Windows/System32/OpenSSH)
sshd=$(cygpath -am "$openssh/sshd.exe")
# A decoy ssh_config in the slot (test b) trusts the wrong key and turns strict checking
# off; only the wrapper's own -o options may keep the decision on the pin.
config=()
[[ ! -f ssh_config ]] || config=(-F "$(cygpath -am ssh_config)")
# The local sshd -i pairing occasionally drops a handshake ("strict KEX violation"); that is
# harness noise, not a verdict, so it is repeated. Only accept/refuse outcomes leave the loop.
for attempt in 1 2 3; do
    verdict=$("$openssh/ssh.exe" "${config[@]}" -T "${probe[@]}" \
        -o "ProxyCommand=$sshd -i -f NUL -h $card_key" "$dest" true 2>&1) || true
    [[ $verdict != *'Permission denied'* && $verdict != *'Host key verification failed'* ]] || break
    printf 'harness retry: %s\n--\n' "$verdict" >> transport-probes.txt
done
printf '%s\n--\n' "$verdict" >> transport-probes.txt
if [[ $verdict != *'Permission denied'* ]]; then
    printf '%s\n' "$verdict" >&2
    ((copy)) && exit 1 || exit 255   # the exit statuses of OpenSSH scp and ssh
fi
if ((!copy)); then exec /bin/bash -c "${rest[1]}"; fi
src=${rest[0]} dst=${rest[1]} prefix="$dest:'"
if [[ $src == "$prefix"* ]]; then src=${src#"$prefix"}; src=${src%\'}; dst=$(cygpath -u "$dst")
else dst=${dst#"$prefix"}; dst=${dst%\'}; src=$(cygpath -u "$src"); fi
exec cp -- "$src" "$dst"
