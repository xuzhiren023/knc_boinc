# S13-16 Step overhead, thread scaling and task concurrency (fast build)

Status 2026-11-18: instrumentation, card binaries, card script, model and repros are ready; **no card
number in this note is measured yet**. Every figure marked *prediction* was written before the card run
and must be compared with the lead's run (`scripts/s13-overhead-model.py` prints the measured side).

Audience: the knc-boinc lead (what to do next) and the GCC-KNC lead (what the compiler and libgomp could
do). Sections 5-7 need no MilkyWay knowledge.

## 1. What the application does per step

One N-body step of MilkyWay@home N-body 1.96, fast build (S13-14: GCC-KNC 16.2.0-4 `-O3`, packet walk,
tree variant 5, `STATIC_INTEGRATE=1`, `FORCE_CHUNK=4`), opens **9 OpenMP parallel regions**, always in
this order (counted by the instrumentation on x86, `runs/s13-overhead/x86/core-small`, 32 steps):

| # | Region (outlined function) | Construct | Inside |
|---|---|---|---|
| 1 | `advancePosVel._omp_fn.0` | `parallel for schedule(static)` | one pass over bodies (x87 scalar) |
| 2 | `expandBox._omp_fn.0` | `parallel for reduction(max)` | bounding box |
| 3 | `nbParallelPartition._omp_fn.0` | `parallel` with per-level `single` + 4 `omp for` | octree partition by levels: **34 barrier episodes per step** |
| 4 | `nbPoolInsert._omp_fn.0` | `parallel for schedule(dynamic,1)` | frontier subtrees |
| 5-7 | `nbBalancedMoments/Thread/Quads._omp_fn.0` | `parallel for schedule(dynamic,1)` | centre of mass, threading, quadrupoles |
| 8 | `nbMapForceBody._omp_fn.0` | `parallel` + `omp for schedule(dynamic,4) nowait` | packet tree walk (the force, ~70% of the step) |
| 9 | `advanceVelocities._omp_fn.0` | `parallel for schedule(static)` | one pass over bodies |

Between regions the master runs serial code (tree allocation, likelihood histogram in the last 3.9% of
steps, progress report). Region count and barrier count per step do not depend on the team size (the
partition's level count depends on the body distribution, not on threads); the card job records them.

## 2. Instrumentation (Instrumentation class, off by default)

`STEP_OVERHEAD=1` (`patches/zzzzzzzzzzzzzz-nbody-step-overhead.patch`, `src/nbody_step_overhead.{c,h}`,
`mk/Makefile`) links a helper that wraps the libgomp entry points the program calls
(`-Wl,--wrap=GOMP_parallel,GOMP_barrier,GOMP_loop_end,GOMP_loop_end_nowait,GOMP_loop_nonmonotonic_dynamic_{start,next},GOMP_single_start,GOMP_critical_start`).
The patch only adds two step marks in the step loop. Each region body runs inside a trampoline that reads
the TSC on entry and exit; barrier and scheduling calls are timed per thread. For a region with master
call C, return R, and thread t starting at s_t, ending at e_t, waiting w_t in barriers and d_t in
scheduling calls:

    R - C = (s_t - C) + (e_t - s_t - w_t - d_t) + w_t + d_t + (max e - e_t) + (R - max e)
             fork       busy                     wait  sched  end imbalance   join

averaged over the team, exactly. `serial = step wall - sum of region walls`. Output: `OVERHEAD_SCOPE`
(setup, steps, tail), `OVERHEAD_STEP` (mean/min/max/sd of step wall), `OVERHEAD_SITE` per region with
the outlined function's address (`scripts/s13-overhead-validate.py` names it from the binary).
Assumptions: TSCs agree across cores (one card clock; skew would move time between fork/join and busy,
the identity still holds); nested regions are counted and passed through (none occur).
Perturbation: 2 TSC reads per thread per region, 2 per barrier and per dynamic chunk; S13-14's
uninstrumented-timer post-setup 7.95 s is the comparison point for t240.

Tests (host): `bash scripts/test-s13-overhead.sh` (x86 core-small at 8 threads: eight tags exact, 32 steps,
identity per scope; default build: `nbody_plain.c` card code identical with and without the patch);
`bash tests/s13-overhead-card-fixture.sh` (card script against a fake card_run and a 7120-shaped
/proc/cpuinfo). x86 numbers below are a host smoke check (Cygwin libgomp, 8 threads), not a card model.

## 3. Card experiment (lead, `scripts/card-s13-overhead.sh`)

| Variant | Threads and placement | Card minutes (estimate) |
|---|---|---|
| `t240` | 240, release default (GCC-KNC libgomp KNC default, no OMP_PLACES/OMP_PROC_BIND) | 7 |
| `t120` | 120, `OMP_PLACES` = 60 core places from /proc/cpuinfo, `OMP_PROC_BIND=spread`: 2 per core | 9 |
| `t60` | 60, same places, spread: 1 per core | 14 |
| `pair` | 2 concurrent runs x 120 threads, places cores 0-29 and 30-59, spread: 4 per core each | 10 |
| `micro` | `probes/s13_16_omp_overhead.c` at t240/t120/t60 and 120 packed on cores 0-29, wait policy default/active/passive | 3 |

Each 40k-steps run checks all eight likelihood tags against `workunits/40k-steps/reference.txt` and the
accounting identity; `OMP_DISPLAY_ENV=VERBOSE` and (non-default placements) `OMP_DISPLAY_AFFINITY=TRUE`
record what libgomp actually did. card_run `--benchmark` books the whole card; the two `pair` processes
place themselves with `OMP_PLACES` inside that one booking (card_run's `--cores` cannot be combined with
`--benchmark`, and two separate `--cores` jobs would not be timed exclusively). Total about 45-50 minutes
plus staging. Setup (348 s at 240 threads) dominates every 40k-steps run; the t60 and t120 setup times are
themselves results (setup scaling decides half the 2 x 120 question).

## 4. Model and predictions (written before the card run)

Model table (knc-optimize step 2). Times in seconds or milliseconds of wall time; TSC ticks are converted
with the measured `OVERHEAD_CLOCK`.

| Term | Formula | Counted inputs | Source | Value (240 threads) | Assumptions |
|---|---|---|---|---|---|
| Step wall T_meas | post-setup / 128 | 7.95 s | S13-14 fast-timers card log | 62.1 ms/step | 128-step sample |
| Fork + join | regions x 2 barrier-equivalents x b | 9 regions | x86 count | 0.50 ms (b = 27.5 us) | dock + team barrier per region (libgomp design, knc-libgomp.md section 4); b = counter barrier, S8-10 C11 via knc-twin profile |
| In-region barriers | episodes x b | 34 | x86 count | 0.94 ms | same b |
| Dynamic dispatch | chunks x line transfer | 1,250-10,000 force chunks (40,000 bodies in 8-body packets, chunk 4) + frontier jobs | code | 0.25-1.9 ms | one remote line per chunk, 192 ns (knc-twin `remote_l2_line_ns`); serialized worst case |
| Runtime fixed cost | sum of the three | | | **1.7-3.3 ms/step** (range 0.3-5) | lower bound 0.31 ms with a 6 us tree barrier |
| Serial gaps | master-only time | x86 0.64 ms of 21.7 ms (3%) | host smoke | **3-8 ms/step** | one KNC thread 5-12x slower than one x86 core on scalar code |
| Integration regions | twin core 4 contexts x2 | 42.0 cycles/body | knc-twin `twin/s13-16/posvel` | 2 x 56 us (card scenario incl. 27.5 us barrier) | L1-resident scenario |

**Predictions, 40k-steps at 240 threads** (T_pred): runtime fixed cost 1.7-3.3 ms/step (0.3-5), serial gaps
3-8 ms/step, end imbalance + barrier wait together < 6 ms/step, busy >= 45 ms/step. Per real 40k task
(54,644 steps, fixed costs charged once per step): runtime 1.5-3.0 min (0.3-4.6), serial gaps 3-7 min. The
feared 10 ms per step fixed cost (9 min) is **not** expected from the OpenMP runtime itself; if it appears,
it will be in serial gaps or the partition's barrier waits.

**Thread scaling (prediction):** force walk is latency-bound per thread (scalar x87 tree walk), so it needs
the 4 contexts per core: step time at 120 threads (2/core, 60 cores) 1.3-1.6x the 240-thread step, at 60
threads 2.0-2.8x. Runtime fixed cost falls with team size (counter barrier ~ linear in arrivals): about
0.6x at 120, 0.35x at 60.

**Two tasks at 120 threads on half the card each vs one at 240:** with step = P + s + o (parallel, serial,
runtime), a half-card task takes 2P + s + o120 per step, so throughput ratio = 2(P + s + o240)/(2P + s + o120).
With P = 55, s = 5, o240 = 1.7, o120 = 1.2 ms: **+7% steps per day**. Setup: ratio 2/(2 - f) with f the
serial share of setup (Lua reverse orbit, parsing): f = 0.1 gives +5%, f = 0.3 gives +18%. Prediction for
whole tasks: **2 x 120 gives 5-15% more results per day than 1 x 240**, for both 40k and 110k, provided
two processes do not contend for memory bandwidth (the walk is cache-resident) and the 16 GB card holds two
tasks. Per-task latency doubles (40k: about 57 -> 105-110 min), which BOINC deadlines tolerate.

`python scripts/s13-overhead-model.py` turns the card logs into: the measured step split (busy, runtime,
barrier wait, end imbalance, serial), the region-family split, the micro table, the predicted minutes per
40k and 110k task for 1 x 240, 1 x 120, 1 x 60 and 2 x 120 with results/day, and the ranked shares.
Task mapping (assumptions): 40k setup 15.0 min at 240 threads; walk-proportional work maps to the real task
by K = 71 min / 13.55 s (S13-10/S13-11: the real step phase vs 40k-steps post-setup, same build); per-step
fixed costs are charged per real step (54,644); 110k: setup 17.0 min and post-setup 4.5 min at 240 threads
(S13-09/S13-14 split of 1,294 s). S13-07 may cut setup to 3-5 min; then the step phase decides alone and
the pair advantage shrinks to the step term (about +7%).

**Ranking rule for the next speed tickets** (to apply to the measured shares): a term above 5% of the
240-thread step is worth a ticket (knc-optimize step 6); serial gaps -> move the serial step work into the
existing regions or overlap it; partition barrier waits -> fewer barriers per level (`nowait` where the
next loop does not read what the previous wrote, fused level loops); runtime fork/join -> one persistent
region per step; imbalance -> scheduling. If 2 x 120 measures >= 5% more results per day, a wrapper ticket
(two concurrent tasks with core halves) comes before any further single-task tuning.

## 5. knc-twin evidence

- Capabilities (`twin/s13-16/capabilities`): locked RMW instructions are functional but the cross-core
  coherence, contexts communicating through memory and futex/syscalls are not modeled, so **barriers,
  fork/join and dynamic dispatch are outside the twin**; they are measured by the micro-benchmark.
- Integration loop `advancePosVel._omp_fn.0` (main unrolled loop 0x423400-0x423574, 86 instructions,
  imported from the linked card binary with `from_binary.py --block`, 166-body slices = 40000/240):
  1 context 116.5 cycles/body (x87 serial and same-context spacing bind); **4 contexts 42.0 cycles/body,
  issue-bound (utilization 1.00)**; without its 26 prefetch instructions per 2 bodies 29.0 cycles/body
  (ratio 0.69). result_class `unvalidated_scenario_estimate`; scenario: data L1-resident (prefetches
  useless by construction), memory level fixed `l1`; no stubs; functional exactness exact.
- Card scenario (`bounds --scale card`, counter barrier 27.5 us, read-modify-write 179.4 GB/s):
  56 us per integration region at 240 threads (memory 28.5 us + barrier 27.5 us); unvalidated scenario.
  Both integration regions together are < 0.2% of the step: not a speed target, but a clean compiler repro.

## 6. Lessons for GCC-KNC (classification A/B/C)

A: the compiler could remove it by a transformation on the original source. B: possible with information
the compiler lacks (named). C: algorithmic or scheduling policy no compiler should choose. "Runtime": what
GCC-KNC's libgomp could do. Measured shares come from the card run; the column "expected" is the prediction.

| Cost | Where | Class | What the compiler / runtime could do | Expected share at 240 |
|---|---|---|---|---|
| Fork + join per region (9/step) | every region | Runtime; C for fusion | libgomp: one dock release + one team barrier per region; a cheaper join (tree/dissemination barrier at 240) or a single combined barrier for back-to-back regions (regions 2-7 all run inside `nbMakeTree`, separated by short serial code). Fusing regions across functions/files is a program change (C) | ~0.5 ms (0.8%) |
| Barrier episodes in tree partition (34/step) | region 3 | B (removing some), C (fewer levels), Runtime (cost) | Two consecutive `omp for` over the same tiles whose second loop reads only its own iteration's data could be `nowait`; the compiler would need inter-loop dependence through pointer-linked tiles (B: alias/ownership information). Runtime: barrier cost at 240 threads | ~0.9 ms + waits |
| Dynamic dispatch, `schedule(dynamic,4)` | force | C (chunk), Runtime | libgomp implements `nonmonotonic:dynamic` as one shared counter (`GOMP_loop_nonmonotonic_dynamic_next`); a per-thread or per-core work-stealing implementation (allowed by nonmonotonic) would avoid 240 threads hitting one line | 0.25-1.9 ms |
| Serial gaps | between regions | C | Not a compiler matter; Runtime: spinning team members on the master's core take issue slots from the serial master (measured by `serial_chain_after_region` vs `serial_chain_before_team`); KNC spin with `delay` should keep this near zero | 3-8 ms (prediction) |
| Integration loops: scalar x87, 26 prefetches per 2 bodies | regions 1, 9 | A (prefetch), B (residency), A/B (vector form) | Prefetch insertion on a loop whose per-thread trip is 167 under `schedule(static)` and whose data the previous loop touched: twin -31% cycles without prefetches (L1 scenario). Needs residency knowledge to be sure (B). Vectorizer: "unsupported grouped load" for 3 doubles at a 96-byte stride (A with gather or masked 4-lane loads; FP order unchanged) | < 0.2% of step |
| Thread placement / wait policy | all | Runtime | Default KNC placement packs 4 per core at 240; measured t120/t60/h120 and active/passive tell whether the default spin (200 ms, `delay`) is right for a program with ms-scale serial gaps between regions | micro + t120/t60 |

What GCC-KNC's libgomp could change, to be confirmed by the micro table (section 3, `micro`):
1. **Fork/join cost vs team size**: `parallel_empty` at 60/120/240 threads. Each region pays the dock
   barrier and the team barrier (two flat-counter barriers). If `parallel_empty` at 240 is more than 2x
   `barrier`, the dock path has extra cost worth a ticket.
2. **Barrier**: `barrier` vs `for_static_nowait_n40000_in_region` (no barrier) isolates the barrier; compare
   with S12-13's grouped-barrier result (1.5-1.7x slower) and the 6.0 us synthetic tree barrier (S8-10 C11).
3. **Wait policy**: `region_after_gap_{100us,1ms,10ms,300ms}` show where workers fall asleep (KNC spin
   200 ms); passive shows the futex wake cost an application pays after every serial gap.
4. **Spinning siblings**: `serial_chain_after_region / serial_chain_before_team` > 1 means spinning team
   members on the master's core slow the master's serial work; the application has ms of serial work per step.
5. **Dynamic dispatch**: `parallel_for_dynamic4_n40000` and `for_dynamic4_n40000_in_region` vs `static`
   (10,000 chunks) give the per-chunk shared-counter cost at 60/120/240.
6. **Placement**: t120 (2 per core over 60 cores) vs h120 (4 per core over 30 cores): same team size,
   different core count, isolates the per-core sharing from the arrival count.

## 7. Repros under probes/ (no MilkyWay knowledge needed)

- `probes/s13_16_omp_overhead.c`: libgomp micro-benchmark, 19 constructs, output
  `OMPBENCH label= threads= wait= construct= us= min= max= ops=` (median of 7 trials). Build line in its
  header; card binary `build/s13-overhead/card/omp_overhead.mic` (GCC-KNC 16.2.0-4, `-O2 -fopenmp`, lint clean).
  Host smoke (Cygwin libgomp, 4 threads): `parallel_empty` 148 us, `barrier` 141 us, dynamic4 over 40000
  781 us vs static 159 us; Windows/Cygwin numbers, not card.
- `probes/s13_16_integrate.c`: the leapfrog update with the application's 96-byte body layout.
  `-O3 -march=knc -fopt-info-vec-missed`: "couldn't vectorize loop", "unsupported grouped load",
  "vectorization is not profitable"; x87 code with 14 vprefetch in the function. Twin numbers in section 5.
- The instrumentation itself (`src/nbody_step_overhead.c`) is a reusable drop-in for any OpenMP program
  built with GCC: link it with the same `-Wl,--wrap` list and call `nbOverheadStepMark()` at step boundaries.

## 8. Not proven

All card behaviour: region and barrier counts at 40k bodies, every time split, thread scaling, the pair
result, and the micro table. The x86 core-small run proves the accounting and the unchanged likelihoods on
the host only. The 2 x 120 model ignores memory-bandwidth contention between the two processes and
assumes the setup scales as measured in 40k-steps; the real-task mapping K is from the previous build.
