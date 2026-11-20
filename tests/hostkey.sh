#!/usr/bin/env bash
# S13-08 acceptance: the wrapper trusts only the project's pinned card host key.
# Real OpenSSH decides every host-key check (Windows ssh.exe against `sshd -i` through
# ProxyCommand, tests/wrapper_hostkey_stub.sh); no network, no card, no system settings.
#  (a) the card key changes between two starts of one task: the restart is refused with the
#      reboot message and leaves the lease, host checkpoint and remote directory unchanged
#  (b) a key from an unexpected source, which a decoy ssh_config trusts: refused, pin unchanged
#  (c) after the installer re-pins with the new .pub, the same task resumes from its checkpoint
#  plus: a pin without an entry for the host gives the re-run-the-installer message, and an
#  abort while the card presents a wrong key reports 202 with the orphan recorded.
# Installer pin line and cfg (d) are in tests/installer.ps1.
# Environment: the Cygwin-built fake client passes a minimal Win32 environment to its
# children, and Windows OpenSSH fails silently without the user profile variables. Each
# slot's openssh.env carries them to the stub. Real BOINC passes its full environment.
# Runs under Git Bash or Cygwin bash.
set -uo pipefail
cd "$(dirname "$0")/.."
export OMP_NUM_THREADS=8
export PATH="/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH"
mkdir -p build/tmp
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
x86_out=${X86_OUT:-build/x86}
make -C mk -j8 knc-wrapper boinc-api-test >/dev/null && make -C mk -j8 OUT="../$x86_out" x86 >/dev/null || exit 1
wrapper=$(cygpath -aw build/wrapper/knc_wrapper.exe)
client=$(cygpath -am build/boinc/boinc_fake_client.exe)
run=$(cd "$(mktemp -d build/wrapper/hostkey.XXXXXX)" && pwd)
openssh=C:/Windows/System32/OpenSSH
failures=0
fail() { printf 'FAIL %s\n' "$*"; failures=$((failures+1)); }
owner_only() { MSYS2_ARG_CONV_EXCL='*' icacls "$(cygpath -aw "$1")" /inheritance:r /grant:r "$USERNAME:F" >/dev/null; }
# Card identities: A provisioned, B after a reboot without the persistent key, X never provisioned.
for k in A B X; do
    "$openssh/ssh-keygen.exe" -q -t ed25519 -N '' -C "test-card-$k" -f "$(cygpath -aw "$run/key-$k")"
    owner_only "$run/key-$k"   # Windows sshd ignores a host key others can read.
done
pin_of() { printf '%s ssh-ed25519 %s\n' "${2:-192.168.1.100}" "$(cut -d' ' -f2 "$run/key-$1.pub")"; }
pin_of A > "$run/pinned_known_hosts"
slot_setup() {   # slot name, simulated time
    local slot=$run/$1
    mkdir -p "$slot/card" "$slot/package"
    cp "$x86_out/milkyway_nbody.exe" "$slot/package/milkyway_nbody.exe"
    cp workunits/medium/params.lua "$slot/params.data"
    sed -i -e "s/timeEvolve = 3.945/timeEvolve = ${2:-0.1}/" -e "s/tstop     = 4.0/tstop     = ${2:-0.1}/" "$slot/params.data"
    cp workunits/medium/input.hist "$slot/hist.data"
    printf '<soft_link>params.data</soft_link>\n' > "$slot/params.lua"
    printf '<soft_link>hist.data</soft_link>\n' > "$slot/input.hist"
    printf '<soft_link>result.data</soft_link>\n' > "$slot/histogram.txt"
    cp tests/wrapper_hostkey_stub.sh "$slot/transport.exe"; chmod +x "$slot/transport.exe"
    export -p | grep -E ' (USERPROFILE|HOMEDRIVE|HOMEPATH|APPDATA|LOCALAPPDATA|ProgramData|USERNAME|USERDOMAIN|COMSPEC|TEMP|TMP)=' > "$slot/openssh.env"
    cat > "$slot/knc_wrapper.cfg" <<CFG
host=192.168.1.100
user=test
ssh_key=dummy-test-key
known_hosts=$(cygpath -aw "$run/pinned_known_hosts")
ssh_path=$(cygpath -am "$slot/transport.exe")
scp_path=$(cygpath -am "$slot/transport.exe")
remote_base=$(cygpath -au "$slot/card")
package_dir=$(cygpath -am "$slot/package")
app=milkyway_nbody.exe
OMP_NUM_THREADS=1
poll_interval=0.5
connect_timeout=10
retry_limit=2
checkpoint_timeout=15
snapshot_interval=1
bodies=1024
card_booking=0
CFG
}
# One wrapper start in a slot with the card presenting key $3; fake BOINC client mode $2.
start() {
    local slot=$run/$1
    rm -f "$slot/boinc_temporary_exit" "$slot/transport-calls.txt"
    cygpath -am "$run/key-$3" > "$slot/card-key"
    (cd "$slot" && KNC_FAKE_CARD=$(cygpath -am "$slot/card") KNC_TASK_ARGS= "$client" "$wrapper" local "$2")
}
refused() {   # slot, key, expected reason
    local slot=$run/$1
    start "$1" hostkey-refused "$2" || return 1
    grep -qF "$3" "$slot/stderr.txt" || { echo "reason missing from task stderr: $3"; return 1; }
    [[ $(wc -l < "$slot/transport-calls.txt") == 1 ]] || { echo "expected one ssh attempt, got $(wc -l < "$slot/transport-calls.txt")"; return 1; }
}
mismatch='card host key does not match the pinned key in '
# Slot state a refused start must not touch: lease file, host checkpoint, remote directory.
state() {
    local slot=$run/$1
    { [[ -e $slot/knc_remote ]] && sha256sum "$slot/knc_remote" || echo 'no knc_remote'
      sha256sum "$slot/knc_checkpoint"
      (cd "$slot/card" && find . | sort && find . -type f -exec sha256sum {} + | sort); } 2>&1
}
slot_setup rotated 0.5; slot_setup foreign; slot_setup unpinned; slot_setup abort 0.5
# (a) One task: started and quit with key A, then the card reboots without the persistent key.
if start rotated hostkey-quit A; then
    before=$(state rotated)
    if refused rotated B "$mismatch" && [[ $(state rotated) == "$before" ]]; then
        echo 'PASS (a) key changed between two starts of one task: refused with the reboot message, one attempt, lease/checkpoint/remote unchanged'
    else fail '(a) rotated key'; fi
else fail '(a) first start with key A did not quit with a checkpoint'; fi
# (b) A peer at the card address with a key nobody provisioned. A decoy ssh_config trusts it
# through UserKnownHostsFile and GlobalKnownHostsFile and turns strict checking off.
pin_of X > "$run/foreign/decoy_known_hosts"
printf 'Host *\n    StrictHostKeyChecking no\n    UserKnownHostsFile "%s"\n    GlobalKnownHostsFile "%s"\n' \
    "$(cygpath -am "$run/foreign/decoy_known_hosts")" "$(cygpath -am "$run/foreign/decoy_known_hosts")" > "$run/foreign/ssh_config"
owner_only "$run/foreign/ssh_config"   # Windows ssh refuses a config others can write.
pin_before=$(sha256sum < "$run/pinned_known_hosts")
if refused foreign X "$mismatch" && [[ $(sha256sum < "$run/pinned_known_hosts") == "$pin_before" ]]; then
    echo 'PASS (b) unexpected key refused despite a decoy ssh_config trusting it; pin file unchanged'
else fail '(b) unexpected key'; fi
# A pin without an entry for the configured host: the installer must be re-run.
pin_of A 192.168.1.101 > "$run/unpinned/other_host_known_hosts"
sed -i "s|^known_hosts=.*|known_hosts=$(cygpath -am "$run/unpinned/other_host_known_hosts")|" "$run/unpinned/knc_wrapper.cfg"
refused unpinned A 'no usable ED25519 key for 192.168.1.100 in the pin ' \
    && echo 'PASS pin without the host: refused with the re-run-the-installer message' || fail 'pin without the host'
# Abort while the card presents a wrong key: 202 with the orphan recorded, not a retry loop.
cygpath -am "$run/key-X" > "$run/abort/card-key.next"
printf '%s\n' poll_interval=30 snapshot_interval=30 host_checkpoint_interval=3600 >> "$run/abort/knc_wrapper.cfg"
start abort hostkey-abort A && ls "$run/abort/project"/knc_orphan-task-* >/dev/null 2>&1 \
    && echo 'PASS abort with a wrong card key: 202, orphan record kept' || fail 'abort with a wrong card key'
# (c) The owner re-runs the installer with key B's .pub; the same task resumes.
if out=$(powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(cygpath -aw tests/hostkey_installer.ps1)" \
        -Pub "$(cygpath -aw "$run/key-B.pub")" 2>&1); then
    # Bash string operations only: Git Bash rewrites path-like sed arguments.
    known=${out##*KNOWN_HOSTS=}; known=${known%%[$'\r\n']*}
    if [[ $out == *KNOWN_HOSTS=* && "$(cat "$known")" == "$(pin_of B)" ]]; then
        cfg=$run/rotated/knc_wrapper.cfg
        { grep -v '^known_hosts=' "$cfg"; printf 'known_hosts=%s\n' "$known"; } > "$cfg.new" && mv "$cfg.new" "$cfg"
        if start rotated hostkey-ok B && grep -q 'checkpoint uploaded for restart' "$run/rotated/knc_wrapper.log" &&
                grep -q 'Resumed from checkpoint' "$run/rotated/nbody_stdout.txt"; then
            echo 'PASS (c) installer re-pinned key B; the refused task resumed from its checkpoint and completed'
        else fail '(c) task did not resume after re-pin'; fi
    else fail "(c) installer pin is not key B: $known"; fi
else fail "(c) installer re-pin: $(tail -3 <<<"$out")"; fi
for slot in "$run"/*/; do
    if [[ -s $slot/transport-missing.txt ]]; then fail "$(basename "$slot"): $(sort -u "$slot/transport-missing.txt" | tr '\n' ';')"; fi
done
((failures == 0)) || { printf 'FAIL hostkey: %d failure(s); logs: %s\n' "$failures" "$run"; exit 1; }
printf 'PASS hostkey acceptance; logs: %s\n' "$run"
