# S13-17 Serial gaps between parallel regions (single-task latency)

Status 2026-11-18: host attribution, changes, host identity proofs, card binaries and card script are
ready; **no card number in this note is measured with the S13-17 binaries yet**. Card figures marked
*derived* come from the S13-16 card logs (`../.work/S13-16/runs/card/s13-overhead/t240`, phase timers
against region walls); figures marked *prediction* were written before the lead's card run.

Audience: the knc-boinc lead (what changed, what to run) and the GCC-KNC lead (sections 5-6, readable
without MilkyWay knowledge).

## 1. The problem

S13-16 measured one step of the 40k-steps case (40,000 bodies, fast release build, 240 threads) at
60.3 ms, of which 29.1 ms is master-only code between the 9 OpenMP regions of the step, the same at 120
and 60 threads. Over a real 40k task (54,644 steps) that is about 26 minutes, more than the force
calculation.

## 2. Attribution (Instrumentation, off by default)

`STEP_OVERHEAD=1` now also charges every master-thread interval outside a region to a **label**: the
last named marker (`NB_OVERHEAD_MARK("name")`, 41 markers placed by
`patches/zzzzzzzzzzzzzzz-nbody-serial-marks.patch` in the step loop, tree build, force map and likelihood
code), or `after:<region>` for code after a region return with no marker yet. Labels are committed per
step, so setup and tail are excluded and the labels add up exactly to `steps wall - region wall`
(`tests/check_s13_serial.py` checks the identity and names `after:` labels from the binary).

Measured and derived serial time per step, 40k-steps, 128 steps (6 of them in the likelihood window):

| Block (label) | What it is | x86 8 threads, release (measured) | card 240 threads, release (*derived* from S13-16) | x86 with SERIAL_GAPS=15 (measured) | card with SERIAL_GAPS=15 (*prediction*) |
|---|---|---:|---:|---:|---:|
| `walk_order` | serial chase of the threaded tree listing the 40,000 targets in tree order for the packet walk | 3.595 ms | 16.6 ms (force phase minus force region) | gone (listed inside the threading region) | 0.1-0.5 ms serial (+0.1-0.3 ms inside the threading region) |
| likelihood window, per step | 6 calls of `get_likelihood` in 128 steps | 0.82 ms (17.4 ms/call) | 8.06 ms (172 ms/call) | 0.25 ms (5.4 ms/call) | 1.0-2.0 ms (22-42 ms/call) |
| of which `hist_bodies` | per-body sky coordinates, velocities, proper motions (crlibm trig), serial | 7.41 ms/call | not split | 0.11 ms/call + 1.57 ms/call parallel map region | about 1-2 ms/call incl. the region |
| of which `hist_outliers` | 7 histograms x 6 outlier passes over all bodies, dispersions | 4.59 ms/call | 73.5 ms/call (*twin*, section 6) | 0.75 ms/call | 16.6 ms/call (*twin*) |
| of which `like_info` | re-runs the whole Lua parameter script | 1.81 ms/call | not split | 0.55 ms/call (first call only; then a struct copy) | ~0 after the first call |
| of which `like_read_data` | re-parses the data histogram file | 1.66 ms/call | not split | 0.52 ms/call (first call only; then a deep copy) | ~0 after the first call |
| of which `like_system` | EMD and the other likelihood terms | 1.53 ms/call | not split | 1.31 ms/call | unchanged |
| serial binning after the map (`after:` histogram-map region) | counts and ordered sums | (inside `hist_bodies`) | not split | 0.42 ms/call | unchanged |
| tree build serial (`after:` tree regions, `tree_*`) | top-cell moments, threading and quadrupoles, frontier sort, worker init | 0.03 ms | 2.73 ms (tree phase minus tree regions) | 0.03 ms | unchanged, 2.7 ms |
| `checkpoint` + `progress` | wrapper-file checks, checkpoint timer, snapshot timer, progress | 0.43 ms | about 0.6 ms (checkpoint_write 0.49 + snapshot 0.08) | 0.58 ms | unchanged |
| integration + LMC (`lmc_posvel`, after integration regions) | LMC orbit step, dynamical friction | 0.16 ms | 0.21 ms | 0.16 ms | unchanged |
| **total serial** | | **5.05 ms** | **29.07 ms** (measured) | **0.96 ms** | **4-7 ms** |

Host runs: `runs/s13-serial/x86/release-overhead/40k-steps` and `runs/s13-serial/x86/new-overhead-dyn/40k-steps`
(`stderr.txt`), `OMP_NUM_THREADS=8`, one run at a time on the 14 pinned CPUs. A first candidate run
(`new-overhead`, static schedule in the histogram map) showed the map region 8 ms per call with 47 ms of end
imbalance: the 5,000 light bodies are contiguous in the body table, so one of eight threads got them all;
`schedule(dynamic, 32)` fixed it (1.57 ms per call). Step wall 139.3 -> 128.7 ms on x86, but the busy
time also moved (118.9 -> 112.4 ms) on a shared workstation: the host serial share was only 3.6%, and only
the serial column is the host evidence. The card is where it matters: one KNC thread is 5-10x slower than one x86 core on
this code (walk order 4.6x, likelihood 9.8x), while the parallel work is spread over 240 threads.

Card attribution with the same labels is staged (`new-overhead`, `release-overhead`; section 4).

## 3. Changes (Performance, `SERIAL_GAPS`, off by default; release candidate `SERIAL_GAPS=15`)

`patches/zzzzzzzzzzzzzzzz-nbody-serial-gaps.patch`, helpers `src/nbody_walk_order.h`. Bit mask:

1. **Walk order listed while the tree is threaded (bit 1, requires `TREE_VARIANT=5`).** The packet walk
   needs the bodies in threaded-tree order. Before: after the tree is built, the master follows
   `More`/`Next` links over all ~60,000 nodes, one dependent cache miss per node (16.6 ms on the card).
   After: when variant 5 threads the tree, the serial part (cells above the frontier) also assigns each
   frontier subtree its offset in the order (offsets are the bucket body counts, located by a small
   pointer hash of the frontier roots), and each worker, right after threading its subtree, lists that
   subtree's bodies in octant order (= the order `threadTree` links them) into its slice. Any
   inconsistency (count mismatch, index out of range, massless bodies absent from the tree) leaves the
   fused order invalid and the force map falls back to the original serial chase, so behaviour in
   unusual trees is unchanged. The order buffer is owned by the tree pool (no 160 KB malloc/free per
   step). Custom Lua potentials still get no order (as before).
2. **Likelihood inputs read once (bit 2).** Every likelihood-window step re-ran the Lua parameter script
   (`nbGetLikelihoodInfo`) and re-parsed the data histogram file. Both are run inputs that do not change:
   the first call caches them; later calls get a struct copy and a private deep copy of the data
   histogram (the likelihood code writes into it). Failures are not cached. Assumption: the Lua script
   is deterministic for fixed arguments (the program already assumes this, it evaluates the script
   several times during setup). Side effect: a histogram-reader warning, if a file triggered one, is
   printed once instead of per window step.
3. **Histogram map in parallel (bit 4).** The histogram loop computed, per light body, sky coordinates
   (atan2, asin), line-of-sight velocity, distance and two proper motions (several crlibm calls each),
   then binned and summed. Now a parallel loop computes those six values per body by calling the **same
   out-of-line functions** (other translation units, values returned as binary64), and the original
   serial loop reads them; binning, counts and every sum keep their body order. Values for bodies
   outside the histogram are computed and discarded. Chunks are `dynamic, 32`: the light bodies are
   contiguous in the body table, so a static split hands them to one thread.
4. **Outlier passes over compact arrays (bit 8).** Each outlier pass walked the whole 96-byte body
   table only to skip dark-matter bodies while stepping a counter through the compact per-light-body
   arrays. `nbRemoveOutliersCompact` loops over the compact arrays directly: the same operations in the
   same order. In 40k-steps 5,000 of the 40,000 bodies are light; with 7 histograms in use and
   `IterMax = 6` there are 42 passes per call, each streaming the 3.84 MB body table (161 MB per call
   by one thread) where the compact arrays are 2 x 40 KB. No measurable host gain (the body table stays
   in the x86 L3); on the card one thread streams it from memory, so this may be a large part of the
   172 ms call. The card run decides.

Identity (section 7): bit-identical accelerations at every map, histograms and likelihood components
at every window step, the walk order at every map, and the eight likelihoods, on 40k-steps,
core-small and real-steps; default build object code unchanged.

## 4. Card run (lead): `scripts/card-s13-serial.sh`

`bash scripts/build-s13-serial.sh card` (done: four lint-clean binaries, `build/s13-serial/card-*`,
GCC-KNC 16.2.0-4 -O3, release runtimes), then `bash scripts/card-s13-serial.sh`:
`VARIANTS="release-timers new-timers release-overhead new-overhead"`, one `--benchmark` booking each,
40k-steps at 240 threads with the release placement, about 6.5 min each (setup ~6 min of it), **about
26 card minutes**. Each job checks the eight likelihoods; overhead jobs also check the accounting and
print the serial table by label; the summary prints post-setup ms/step and the projected minutes per real
40k task (2,142 likelihood calls charged per call, the rest per step). If short of time:
`VARIANTS="release-timers new-timers"` (13 min) gives the answer; the overhead pair gives the table.
The card job is plain `sh` with no `awk` (BusyBox pitfalls of S13-16 avoided).

**Prediction (t240, 40k-steps, written before the card run):** serial 29.1 -> 4-7 ms/step; step
60.3 -> 36-40 ms in the overhead build (walk_order -16.6 ms, likelihood -6.1 to -7.1 ms per step
average over 128 steps); timers build post-setup about 7.7 -> 4.7-5.2 s. **Per real 40k task: 19-21
minutes saved** (walk order 16.6 ms x 54,644 steps = 15.1 min; likelihood (172 - 22..42) ms x 2,142
calls = 4.6-5.4 min) of about 64 min (S13-16 projection). Falsifiers: a remaining `walk_order` label
above 1 ms (fused order not used on the card), or a likelihood call above 60 ms (the twin's outlier
estimate or the parallel map wrong).

## 5. Lessons for GCC-KNC (A/B/C)

A: the compiler could do it from the original source. B: possible with information the compiler lacks
(named). C: program/algorithm change no compiler should make.

| Change | Class | Why / what the compiler would need | Card share before (*derived*) |
|---|---|---|---|
| Walk order: serial pointer chase -> listed inside the existing parallel threading of the same subtrees | C | A linked-list traversal is a dependent chain of cache misses; splitting it needs the tree's subtree structure and the knowledge that the order equals an octant-order DFS built elsewhere (different file, different phase). Fusing work into another module's parallel loop is a program decision. KNC lesson: a single KNC thread chasing pointers costs ~280 ns per node (16.6 ms / ~60k nodes), 4.6x an x86 core; any serial O(N) pointer chase per step is a large share at 240 threads | 16.6 ms (28% of step) |
| Likelihood: Lua script and data file re-evaluated per window step | C | I/O and an interpreter; redundancy is only visible to the program | part of 8.1 ms |
| Histogram: expensive per-element map (out-of-line pure functions) + cheap in-order accumulation, run serially | **B** | GCC's autopar (`-ftree-parallelize-loops`) would have to (1) know the callees are pure (they are in another TU: needs LTO or `__attribute__((const))`), and (2) distribute the loop into a parallel map and a serial ordered reduction. GCC-KNC 16.2.0-4 refuses even with `const` callees: "FAILED: data dependencies exist across iterations" (reduction into indexed bins). Repro `probes/s13_17_hist_map.c` (build lines in its header; `-DMAP_PARALLEL=1` is the hand version). A distribution of a pure map out of a loop with an ordered reduction is legal without reassociation | most of 8.1 ms (host: 42% of the call) |
| Outlier passes walk 96-byte records to test a flag that only advances a compact counter | C | The predicate reads memory per record; replacing the walk needs the invariant "counter = rank among non-ignored bodies", a data-layout fact | part of 8.1 ms |
| Remaining compact outlier loop: `(int)` of a double costs an x87 control-word switch per element (fnstcw, fldcw, fistpl, fldcw through memory) | **A** | K1OM has no SSE truncation; GCC could truncate in a vector register (IMCI `vcvtfxpntpd2dq` with round-to-zero, low lane) or hoist the control-word change out of the loop. Twin: the compact pass is bound by x87 serialization and same-context spacing (98 cycles per light body). Repro `probes/s13_17_dtoi.c` (2 `fldcw` per element in the loop) | ~17 ms of the remaining likelihood call (twin) |
| Tree build top-cell serial work (not changed) | C | postorder dependencies; 2.7 ms/step on the card, a candidate for a follow-up (level-parallel top moments) | 2.7 ms (4.5%) |

Runtime note for GCC-KNC's libgomp: after the change the step still opens 9 regions (+1 in the 3.9% of
steps in the likelihood window); fork+join stays ~3 ms/step at 240 threads (S13-16), now about 7-8%
of the predicted step: one persistent region per step becomes the next runtime-sized item.

## 6. knc-twin

**Outlier pass (bit 8), one core, card-7120-measured, `twin/s13-17/outliers/`.** Both body loops taken
from the card assembly of `nbody_mass.c` as built (GCC-KNC 16.2.0-4 -O3 -march=knc, release flags,
`from_gcc_s.py --loop nbRemoveOutliers:.L315` and `--loop nbRemoveOutliersCompact:.L207`), inputs shaped
like 40k-steps: 40,000 96-byte records with the type at offset 48, the 5,000 light bodies first (as the
x86 imbalance of the first histogram-map attempt showed: they are contiguous), 27 bins, 80% of light
bodies in the histogram, generated values (`make` script in the JSON inits; integers so the expected
sums are exact). Memory `line_tracking`, cold in memory, TLB + L2 hardware prefetcher + memory-service
sub-models. Functional check `ok` (bin sums and squares exact) for both.

| Loop (one pass) | dynamic instructions | predicted cycles | at 1.238 GHz | binding constraint | x 42 passes per call |
|---|---:|---:|---:|---|---:|
| original (walks all body records) | 424,792 | 2,165,698 | 1.75 ms | outstanding misses (1.28 M context cycles), 80,000 software prefetches, 964 TLB misses | 73.5 ms |
| compact (light-body arrays only) | 149,791 | 488,707 | 0.39 ms | core busy / same-context spacing / x87 serialization | 16.6 ms |

result_class `unvalidated_scenario_estimate` (no validated shape; scenario estimate), status `ok`.
Assumed/derived parameters used: `latency.memory` 328 (derived), `latency.x87_control` 7 and
`latency.x87_compare` 3 (assumed), `l2.hw_prefetch_depth_lines` 16 (derived). Assumptions recorded by the
twin: LRU for pseudo-LRU, private L1/L2 without coherence, 64-entry DTLB with a 29-cycle miss and no
page walks, one memory fill per 20 cycles for this core, no code layout (assembly input). The generated
data have no outliers (the region from the label ends at its last backward branch; the outlier branch
would leave it), so every in-histogram body takes the accumulate path. Twin prediction: bit 8 removes
**about 57 ms of the 172 ms likelihood call** on the card (4.4x per pass), about 2.0 min per real 40k
task.

Not modeled: the walk-order chase (a dependent chain of misses over a data-dependent tree; the result
is a function of the tree's memory image per step), the Lua interpreter and file parsing, and the
parallel histogram map (work moved between threads, outside the core-scale twin).

## 7. Tests (host)

- `python tests/check_s13_serial.py LOG --binary BIN --steps 128`: labels add up to the serial time
  (red on the S13-16 logs, which have no labels; green on both S13-17 x86 runs).
- `bash scripts/test-s13-serial.sh` (about 40 min): builds `x86-release-proof` and `x86-new-proof`
  (`WALK_PROOF=1`), runs 40k-steps, core-small, real-steps with `NBODY_WALK_FORCE_DUMP`,
  `NBODY_HIST_DUMP`, `NBODY_SERIAL_PROOF_LOG`, then `tests/test_s13_serial.py`. Result: PASS on all
  three (eight tags; 129/33/129 acceleration maps byte-identical; every window histogram and the eleven
  likelihood components byte-identical, 84,240/28,080/84,240 bytes; walk order equal to the serial chase
  at every map). Negative control: one flipped histogram byte is reported as FAIL. Stage `default`
  compiles the five patched upstream C files for the card with the release flags with and without the
  S13-17 patches and compares the disassembly.

## 8. Not proven

Every card number of the new build (sections 2 and 4 card columns are derived or predicted). The card
split of the likelihood call. The bit-identity of bits 4 and 8 on the card rests on the card's eight
likelihoods (the byte-level histogram proof runs on x86 only; the card computes scalar double in x87,
but the moved values cross a function return as binary64 and the remaining arithmetic is the same
source in the same function). The wrapper-file per-step costs (`KNC_WRAPPER_FILES` set in production:
a `fopen` probe and a progress file per step) are not exercised by the card job.
