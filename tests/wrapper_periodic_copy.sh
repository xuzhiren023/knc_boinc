#!/bin/bash
# Local transport for periodic-fail and periodic-suspend; science fixture for periodic-suspend.
# Both ends run inside the fake client's private slot. No external transport.
set -euo pipefail
case "$1" in
    -T) exec /bin/bash -c "${!#}" ;;
    -O)
        [[ "$2" == -T ]]
        src=${@: -2:1} dst=${!#}
        remote="test@local-test:'"
        if [[ "$src" == "$remote"* ]]; then
            src=${src#"$remote"}; src=${src%\'}
            dst=$(cygpath -u "$dst")
            if [[ "$dst" == *knc_checkpoint.tmp ]]; then
                head -c 4096 -- "$src" > "$dst" # leave a partial download behind
                if [[ -f periodic-fail ]]; then echo failed >> copy-failures; exit 1; fi
                if [[ ! -f copy-started ]]; then touch copy-started; sleep 60; fi
            fi
        else
            [[ "$dst" == "$remote"* ]]
            dst=${dst#"$remote"}; dst=${dst%\'}
            src=$(cygpath -u "$src")
        fi
        exec cp -- "$src" "$dst" ;;
esac

# periodic-suspend science: publish one checkpoint, then wait for the client's resume marker.
while (($#)); do
    case "$1" in
        --checkpoint) shift; checkpoint=$1 ;;
        -z) shift; histogram=$1 ;;
    esac
    shift
done
head -c $((1024*1024)) /dev/zero > image.tmp
mv image.tmp "$checkpoint"
echo .2 > progress
slot=../..
for ((n=0;n<240;++n)); do
    [[ ! -f "$slot/resumed" ]] || break
    sleep .5
done
echo 1 > progress
rm -f -- "$checkpoint"
echo 'fixture histogram' > "$histogram"
echo '<search_likelihood>-1</search_likelihood>' >&2
