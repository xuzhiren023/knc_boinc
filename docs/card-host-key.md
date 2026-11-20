# Card host key: persistent key and project pin

The wrapper trusts one card host key: the line in the project's `knc_known_hosts`
(`C:\ProgramData\BOINC\projects\milkyway.cs.rpi.edu_milkyway\knc_known_hosts`), for example
`192.168.1.100 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAA...`. `knc_wrapper.cfg` names it in `known_hosts=`.
Every ssh and scp call checks the card against that file only, with strict checking.

Stock MPSS 3.8.6 boot images contain no SSH host key. The card generates a new ED25519 key at
every boot (`/etc/init.d/sshd`, `check_keys()`), so a card or host reboot breaks the pin. The fix
is a persistent key that the owner provisions once in mic0's MPSS file list (ticket S13-08, step 2).

## Symptom

Each task stops at its first card connection. `knc_wrapper.log`, the task's stderr and a BOINC
notice name one of two causes.

The card presents a different key than the pinned one, usually after a card or host reboot
without the persistent key:

```text
card host key does not match the pinned key in <file> (card offered SHA256:...); the card was
probably rebooted without the persistent key: see docs/card-host-key.md
```

Provision the persistent key (section 1), then pin it (section 2).

The pin has no usable entry for the configured host: the file lacks an ED25519 line for `host=`,
names another host, or cannot be read by the BOINC login:

```text
no usable ED25519 key for 192.168.1.100 in the pin <file> (missing entry, host name that does
not match the pin, or unreadable file); re-run the installer: see docs/card-host-key.md
```

Re-run the installer (section 2) and check that the BOINC login can read the file.

Either way the task makes a one-hour temporary exit. It keeps its checkpoint and is not reported
as a computation error. An abort during this state reports the task aborted and leaves the card
directory to a later task's orphan cleanup. Do not edit the pin by hand, and never disable
host-key checking.

## 1. Provision the persistent key (once per card, administrator)

Run in an elevated PowerShell on the host, at the host itself: UAC prompts cannot be approved over
remote control. Close BOINC first (Manager, File, Exit, with "stop running tasks"), because the
card reboots.

**If the key is already staged, skip steps 1–3.** On this workstation the owner staged it on
2026-11-19 under `C:\Users\xuzhi\.ssh\mic0-hostkey\` (public key `ssh_host_ed25519_key.pub`,
fingerprint `SHA256:9j2NDNiL1KVmdw5tDS/zy6FMXurumTTtKai4+O01aGA`), with the overlay and file-list
entries installed. Continue with step 4.

1. Generate a dedicated, passphrase-free ED25519 host key pair outside the repository and the
   BOINC tree:

   ```powershell
   New-Item -ItemType Directory -Force C:\ProgramData\knc-card-keys\mic0 | Out-Null
   & "$env:WINDIR\System32\OpenSSH\ssh-keygen.exe" -q -t ed25519 -N '""' -C mic0 `
       -f C:\ProgramData\knc-card-keys\mic0\ssh_host_ed25519_key
   ```

   Limit read access to the private key and its folder to the owner, Administrators and the
   MPSS service identity. Keep a backup with the same access limits.

2. Copy both files, unchanged, into the MPSS overlay for mic0:

   ```powershell
   $mpss = 'C:\Program Files\Intel\MPSS\filesystem'
   Copy-Item C:\ProgramData\knc-card-keys\mic0\ssh_host_ed25519_key* "$mpss\mic0\etc\ssh\"
   ```

3. Add these two lines to `$mpss\mic0.filelist` next to its existing `/etc/ssh` directory entry.
   The fields are card path, overlay path, mode, UID and GID:

   ```text
   file /etc/ssh/ssh_host_ed25519_key etc/ssh/ssh_host_ed25519_key 600 0 0
   file /etc/ssh/ssh_host_ed25519_key.pub etc/ssh/ssh_host_ed25519_key.pub 644 0 0
   ```

4. Reset mic0, regenerate its file system (this picks up the staged key) and boot it. This is
   the sequence in the staged `C:\Users\xuzhi\.ssh\mic0-hostkey\reboot-mic0.cmd`, which logs to
   `reboot-mic0.log` beside it. Run it elevated, in a booked card turn:

   ```powershell
   $micctrl = 'C:\Program Files\Intel\MPSS\bin\micctrl.exe'
   & $micctrl -r mic0; & $micctrl -w mic0; & $micctrl -s mic0   # expect ready
   & $micctrl -g mic0
   & $micctrl -b mic0; & $micctrl -w mic0; & $micctrl -s mic0   # expect online
   ```

   After every boot, restore the card's run settings as root on the card (they live in the
   card's RAM file system):

   ```sh
   for g in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do echo performance > "$g"; done
   echo 4096 > /proc/sys/vm/nr_overcommit_hugepages
   mkdir -p /mnt/huge && mount -t hugetlbfs none /mnt/huge
   ```

   The generated `mic0.image` contains the private key, so it needs the same restricted access.
   `micctrl --resetdefaults` and MPSS reinstalls discard file-list changes. Repeat steps 2–4
   after either.

5. Check the fingerprint, then check it again after a second card reboot (use the staged
   `.pub` path if you skipped steps 1–3):

   ```powershell
   & "$env:WINDIR\System32\OpenSSH\ssh-keygen.exe" -l -f C:\ProgramData\knc-card-keys\mic0\ssh_host_ed25519_key.pub
   & "$env:WINDIR\System32\OpenSSH\ssh-keyscan.exe" -t ed25519 192.168.1.100 | & "$env:WINDIR\System32\OpenSSH\ssh-keygen.exe" -l -f -
   ```

   Both commands must show the same `SHA256:` fingerprint.

## 2. Pin the key with the installer

Run `Install KNC BOINC.cmd` from the installer folder again. In the settings form, set
`host_key_pub` to the card's public key file: on this workstation
`C:\Users\xuzhi\.ssh\mic0-hostkey\ssh_host_ed25519_key.pub`, or
`C:\ProgramData\knc-card-keys\mic0\ssh_host_ed25519_key.pub` after step 1. Give only the `.pub`;
the installer never needs the private key. The installer:

- rejects anything that is not one OpenSSH `ssh-ed25519` public key line,
- checks the card with the new key before changing anything,
- writes `<host> ssh-ed25519 <base64>` to the project's `knc_known_hosts`, using the `host=`
  value from `knc_wrapper.cfg`,
- sets `known_hosts=` in `knc_wrapper.cfg` to that file and keeps all other settings,
- keeps this owner key on later updates when `host_key_pub` is left empty.

Rotate the key the same way: replace both halves in steps 1–4, then re-run the installer with
the new `.pub`.

## Transitional fallback

If `host_key_pub` is empty and the project has no owner key yet, the installer copies the
card's current ED25519 entry from the GCC-KNC lead's hand-kept
`C:\Users\xuzhi\Documents\gcc_knc\.work\_state\card\known_hosts`. Its completion dialog and log
say "Transitional fallback". That copy is only as trustworthy as the person who updated the
shared file. Until the persistent key exists, each card reboot needs that file updated and the
installer re-run. After step 1, re-run the installer with the `.pub`.
