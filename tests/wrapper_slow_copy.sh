#!/bin/bash
# Both ends of the slow-copy test run inside the fake client's private slot.
set -euo pipefail
case "$1" in
    -T)
        # Model one poll between app exit and the supervisor publishing status.
        # Let the client inspect the committed slot file before completion.
        if [[ "${!#}" == *"echo live 1"* && -f replacement-published && ! -f exit-delayed ]]; then
            /bin/bash -c "${!#}" | sed '/^exit /d'
            if [[ -f copy-verified ]]; then touch exit-delayed; fi
            exit 0
        fi
        exec /bin/bash -c "${!#}" ;;
    -O)
        [[ "$2" == -T ]]
        src=${@: -2:1} dst=${!#}
        remote="test@local-test:'"
        if [[ "$src" == "$remote"* ]]; then
            src=${src#"$remote"}; src=${src%\'}
            dst=$(cygpath -u "$dst")
            if [[ "$dst" == *knc_checkpoint.tmp && ! -f copy-started ]]; then
                touch copy-started
                sleep 34 # connect_timeout + the old fixed allowance = 32 s
            fi
        else
            [[ "$dst" == "$remote"* ]]
            dst=${dst#"$remote"}; dst=${dst%\'}
            src=$(cygpath -u "$src")
        fi
        exec cp -- "$src" "$dst" ;;
esac

# Science fixture. Publish a new inode while scp is waiting to open the old one.
while (($#)); do
    case "$1" in
        --checkpoint) shift; checkpoint=$1 ;;
        -z) shift; histogram=$1 ;;
    esac
    shift
done
dd if=/dev/zero of=image.tmp bs=1M count=21 status=none
printf A | dd of=image.tmp bs=1 seek=$((21*1024*1024-1)) conv=notrunc status=none
mv image.tmp "$checkpoint"
echo .2 > progress
slot=../..
for ((n=0;n<120;++n)); do
    [[ ! -f "$slot/copy-started" ]] || break
    sleep 1
done
echo B > image.tmp
mv image.tmp "$checkpoint"
touch "$slot/replacement-published"
# Normal N-body completion also removes its checkpoint by default.
rm -- "$checkpoint"
echo 'fixture histogram' > "$histogram"
echo '<search_likelihood>-1</search_likelihood>' >&2
