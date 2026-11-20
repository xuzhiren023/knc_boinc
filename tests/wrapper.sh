#!/usr/bin/env bash
# Task contracts and five control flows through the S2-01 shared-memory client.
set -euo pipefail
cd "$(dirname "$0")/.."
export OMP_NUM_THREADS=8
export PATH="/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin:$PATH"
mkdir -p build/tmp
export TMPDIR="$PWD/build/tmp" TMP="$PWD/build/tmp" TEMP="$PWD/build/tmp"
x86_out=${X86_OUT:-build/x86}
make -C mk -j8 knc-wrapper boinc-api-test graphics
make -C mk -j8 OUT="../$x86_out" x86
wrapper=$(cygpath -aw build/wrapper/knc_wrapper.exe)
client=$(cygpath -am build/boinc/boinc_fake_client.exe)
run=$(mktemp -d build/wrapper/test.XXXXXX)
scenarios=("$@")
if [[ ${#scenarios[@]} == 0 ]]; then
    scenarios=(forum-contract sample-contract normal suspend quit abort unreachable graphics graphics-launch setup-progress progress-split checkpoint-config booking booking-disabled booking-requeue booking-quit scp-options cleanup-status app-killed restart-limit directory-lost periodic-lost periodic-fail periodic-suspend setup-quit slow-copy ledger-missing latch-present bad-config abort-offline abort-same backoff-orphan orphan-invalid midrun-latch quit-dead quit-no-pid suspended-restart ledger-timeout admission-quit sibling-backoff killed-owner refused-cleanup restart-start orphan-offline collected-cleanup)
fi
# Targeted recovery tests need an uninterrupted reference too.
case " ${scenarios[*]} " in
    *" quit "*|*" app-killed "*|*" directory-lost "*|*" periodic-lost "*|*" periodic-fail "*|*" restart-start "*|*" collected-cleanup "*)
        [[ " ${scenarios[*]} " == *" normal "* ]] || scenarios=(normal "${scenarios[@]}") ;;
esac
for scenario in "${scenarios[@]}"; do
    slot="$run/$scenario"
    mkdir -p "$slot/card" "$slot/package"
    cp "$x86_out/milkyway_nbody.exe" "$slot/package/milkyway_nbody.exe"
    cp workunits/medium/params.lua "$slot/params.data"
    # Keep a real N-body run long enough to control, but bound the suite.
    sed -i -e 's/timeEvolve = 3.945/timeEvolve = 0.1/' -e 's/tstop     = 4.0/tstop     = 0.1/' "$slot/params.data"
    cp workunits/medium/input.hist "$slot/hist.data"
    # BOINC soft links exercise resolution in both directions.
    printf '<soft_link>params.data</soft_link>\n' > "$slot/params.lua"
    printf '<soft_link>hist.data</soft_link>\n' > "$slot/input.hist"
    printf '<soft_link>result.data</soft_link>\n' > "$slot/histogram.txt"
    cat > "$slot/knc_wrapper.cfg" <<CFG
package_dir=$(cygpath -am "$slot/package")
app=milkyway_nbody.exe
OMP_NUM_THREADS=1
poll_interval=0.1
connect_timeout=2
retry_limit=2
checkpoint_timeout=15
snapshot_interval=0.2
bodies=1024
card_booking=0
dma_stop_latch=$(cygpath -am "$slot/card/.dma-stop")
CFG
    if [[ "$scenario" == setup-quit || "$scenario" == setup-progress || "$scenario" == progress-split || "$scenario" == checkpoint-config || "$scenario" == booking* ]]; then
        cp tests/wrapper_science.sh "$slot/package/milkyway_nbody.exe"
        chmod +x "$slot/package/milkyway_nbody.exe"
        if [[ "$scenario" == progress-split ]]; then
            cp tests/wrapper_split.sh "$slot/package/milkyway_nbody.exe"
            printf 'app_restart_limit=0
' >> "$slot/knc_wrapper.cfg"
        fi
        interval=120
        [[ "$scenario" != checkpoint-config ]] || interval=180
        printf 'checkpoint_interval=%s\n' "$interval" >> "$slot/knc_wrapper.cfg"
        if [[ "$scenario" == booking* && "$scenario" != booking-disabled ]]; then
            python tests/wrapper_booking_fixture.py "$slot" "$scenario"
        fi
    fi
    if [[ "$scenario" == booking-disabled ]]; then touch "$slot/card/.dma-stop"; fi
    if [[ "$scenario" == slow-copy || "$scenario" == scp-options || "$scenario" == cleanup-status ]]; then
        cp tests/wrapper_transport_stub.sh "$slot/transport.exe"
        chmod +x "$slot/transport.exe"
        cat >> "$slot/knc_wrapper.cfg" <<CFG
host=local-test
user=test
ssh_key=dummy-test-key
known_hosts=$(touch "$slot/known_hosts"; cygpath -am "$slot/known_hosts")
ssh_path=$(cygpath -am "$slot/transport.exe")
scp_path=$(cygpath -am "$slot/transport.exe")
retry_limit=0
CFG
    fi
    if [[ "$scenario" == periodic-fail || "$scenario" == periodic-suspend ]]; then
        # Periodic copies go through a local scp stub; the task keeps full retries elsewhere.
        mkdir "$slot/card/task-1-1"
        cygpath -au "$slot/card/task-1-1" > "$slot/knc_remote"
        cp tests/wrapper_periodic_copy.sh "$slot/transport.exe"
        chmod +x "$slot/transport.exe"
        if [[ "$scenario" == periodic-fail ]]; then touch "$slot/periodic-fail"
        else cp tests/wrapper_periodic_copy.sh "$slot/package/milkyway_nbody.exe"; chmod +x "$slot/package/milkyway_nbody.exe"; fi
        cat >> "$slot/knc_wrapper.cfg" <<CFG
host=local-test
user=test
ssh_key=dummy-test-key
known_hosts=$(touch "$slot/known_hosts"; cygpath -am "$slot/known_hosts")
ssh_path=$(cygpath -am "$slot/transport.exe")
scp_path=$(cygpath -am "$slot/transport.exe")
remote_base=$(cygpath -au "$slot/card")
checkpoint_interval=1
host_checkpoint_interval=1
CFG
    fi
    case "$scenario" in
        periodic-lost) printf '%s\n' checkpoint_interval=1 host_checkpoint_interval=1 >> "$slot/knc_wrapper.cfg" ;;
        slow-copy)
            # Start with an empty local lease for the simulated SSH peer.
            mkdir "$slot/card/task-1-1"
            cygpath -au "$slot/card/task-1-1" > "$slot/knc_remote"
            cp tests/wrapper_slow_copy.sh "$slot/transport.exe"
            cp tests/wrapper_slow_copy.sh "$slot/package/milkyway_nbody.exe"
            chmod +x "$slot/transport.exe" "$slot/package/milkyway_nbody.exe"
            printf 'remote_base=%s\nhost_checkpoint_interval=40\n' "$(cygpath -au "$slot/card")" >> "$slot/knc_wrapper.cfg" ;;
        setup-quit) echo checkpoint_timeout=10 >> "$slot/knc_wrapper.cfg" ;;
        cleanup-status) echo '/tmp/knc-boinc/task-1-1' > "$slot/knc_remote" ;;
        collected-cleanup)
            # The app runs through this lease, but cleanup refuses the symlink.
            mkdir "$slot/science-dir"
            # Git Bash rewrites a /cygdrive argument for Cygwin ln into C:/Program Files/Git/cygdrive/...
            MSYS2_ARG_CONV_EXCL='*' ln -s "$(cygpath -au "$slot/science-dir")" "$slot/card/task-1-1"
            cygpath -au "$slot/card/task-1-1" > "$slot/knc_remote" ;;
        orphan-invalid)
            mkdir -p "$slot/project" "$slot/card/task-1-1/started"
            echo 'booking_ledger=jobs.jsonl' >> "$slot/knc_wrapper.cfg"
            for n in 1 2; do
                account=@
                [[ $n == 1 ]] || account=other@card
                printf '%s\n' "$(cygpath -au "$slot/card")/task-1-$n" "$account" '' "$(cygpath -au "$slot/jobs.jsonl")" > "$slot/project/knc_orphan-task-1-$n"
                if [[ $n == 2 ]]; then
                    printf '%s\n' "$(cygpath -au "$slot")/empty-slot" active 0 >> "$slot/project/knc_orphan-task-1-$n"
                fi
            done ;;
        ledger-timeout|admission-quit|sibling-backoff|killed-owner|orphan-offline|refused-cleanup|abort-offline|abort-same|backoff-orphan|quit-dead|quit-no-pid|suspended-restart|midrun-latch)
            if [[ "$scenario" == refused-cleanup ]]; then echo app_restart_limit=0 >> "$slot/knc_wrapper.cfg"; fi
            if [[ "$scenario" == ledger-timeout ]]; then echo ledger_fault_timeout=2 >> "$slot/knc_wrapper.cfg"; fi
            if [[ "$scenario" == ledger-timeout || "$scenario" == admission-quit ]]; then echo checkpoint_interval=1 >> "$slot/knc_wrapper.cfg"; fi
            if [[ "$scenario" == quit-* ]]; then echo 'poll_interval=8' >> "$slot/knc_wrapper.cfg"; fi
            if [[ "$scenario" == suspended-restart ]]; then echo 'booking_suspend_timeout=1' >> "$slot/knc_wrapper.cfg"; fi
            touch "$slot/jobs.jsonl"
            printf '%s\n' 'card_booking=1' 'booking_ledger=jobs.jsonl' >> "$slot/knc_wrapper.cfg" ;;
        ledger-missing)
            printf '%s\n' 'card_booking=1' 'booking_ledger=missing/jobs.jsonl' >> "$slot/knc_wrapper.cfg" ;;
        latch-present)
            touch "$slot/card/.dma-stop" "$slot/jobs.jsonl"
            printf '%s
' card_booking=1 booking_ledger=jobs.jsonl >> "$slot/knc_wrapper.cfg" ;;
        bad-config) echo 'poll_interval=mistyped' >> "$slot/knc_wrapper.cfg" ;;
        restart-limit) echo 'app_restart_limit=1' >> "$slot/knc_wrapper.cfg" ;;
    esac
    if [[ "$scenario" == unreachable ]]; then touch "$slot/card/.unreachable"; fi
    export KNC_FAKE_CARD=$(cygpath -am "$slot/card")
    export KNC_GRAPHICS_EXE=$(cygpath -aw build/graphics/knc_nbody_graphics.exe)
    export KNC_TASK_ARGS=
    mode="$scenario"
    if [[ "$scenario" == real-contract ]]; then
        mode=real
        # Owner's files were captured read-only by real_task.py. Use real
        # logical/physical names and exact ordered argv, with the BOINC suffix
        # before Lua positional operands (upstream POSIX option parsing).
        python - "$slot" <<'PY'
import json, pathlib, shutil, sys
slot = pathlib.Path(sys.argv[1])
real = pathlib.Path('runs/real')
task = next(t for t in json.loads((real / 'tasks.json').read_text())['tasks']
            if t['name'].endswith('_117676'))
for logical, physical in task['inputs'].items():
    shutil.copyfile(real / 'inputs' / physical, slot / physical)
    (slot / logical).write_text('<soft_link>' + physical + '</soft_link>\n')
(slot / 'task-args.txt').write_text('--nthreads 12 ' + task['command_line'].strip())
cfg = slot / 'knc_wrapper.cfg'
cfg.write_text(cfg.read_text().replace('OMP_NUM_THREADS=1', 'OMP_NUM_THREADS=240')
               .replace('poll_interval=0.1', 'poll_interval=5')
               .replace('snapshot_interval=0.2', 'snapshot_interval=5'))
PY
        KNC_TASK_ARGS=$(cat "$slot/task-args.txt")
    elif [[ "$scenario" == *-contract ]]; then
        mode=normal
        printf '<soft_link>bodies.data</soft_link>\n' > "$slot/bodies.out"
        printf '<soft_link>checkpoint.data</soft_link>\n' > "$slot/task.chk"
        if [[ "$scenario" == forum-contract ]]; then
            mode=quit
            mv "$slot/params.lua" "$slot/nbody_parameters.lua"
            mv "$slot/input.hist" "$slot/histogram.txt"
            printf '<soft_link>result.data</soft_link>\n' > "$slot/generated.hist"
            printf '<soft_link>extra.data</soft_link>\n' > "$slot/extra name.txt"
            printf 'extra input\n' > "$slot/extra.data"
            KNC_TASK_ARGS='-f nbody_parameters.lua -h histogram.txt --seed 123456 -z generated.hist -o bodies.out --checkpoint=task.chk --nthreads 1 -np 4 -p 1024 1.25 -2.5 "extra name.txt"'
        else
            KNC_TASK_ARGS='--input-file=params.lua --histogram-file=input.hist --histoout-file=histogram.txt --output-file=bodies.out --seed 670828913 --nthreads=12 --checkpoint=task.chk --no-clean-checkpoint --checkpoint-interval=2 1024'
        fi
    fi
    (cd "$slot"; "$client" "$wrapper" local "$mode")
    if [[ "$scenario" == scp-options ]]; then
        test -f "$slot/scp-options-ok"
        printf 'PASS wrapper scp-options: real transport arguments contain -O -T (local stubs only)\n'
    fi
    if [[ "$scenario" == booking || "$scenario" == booking-requeue || "$scenario" == booking-quit || -f "$slot/jobs.jsonl" ]]; then
        python tests/wrapper_booking_fixture.py "$slot" check
    fi
    if [[ "$scenario" == graphics-launch ]]; then
        python tests/capture_slot_graphics.py "$slot"
    fi
    if [[ "$scenario" == *-contract ]]; then
        python tests/test_wrapper_contract.py "$slot" "$scenario"
    fi
done
for recovered in quit app-killed directory-lost periodic-lost periodic-fail restart-start collected-cleanup; do
    if [[ -d "$run/$recovered" ]]; then
        python - "$run/normal/nbody_stderr.txt" "$run/$recovered/nbody_stderr.txt" <<'PY'
from pathlib import Path
import sys
from scripts.compare import load_run

normal, recovered = map(Path, sys.argv[1:])
expected = load_run(normal)
assert expected == load_run(recovered), f"{recovered}: recovered science output differs"
print(f"PASS {recovered.parent.name}: likelihood {expected[0]}, {len(expected[1])} histogram rows and metadata equal uninterrupted output")
PY
    fi
done
printf 'PASS wrapper acceptance; logs: %s\n' "$run"
