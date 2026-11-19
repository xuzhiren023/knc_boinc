# Pinned upstream patches

`scripts/fetch.sh` applies these idempotently to nbody_1.96. Scalar science follows that tag.

The GCC-KNC M5 baseline applies only **Correctness/portability** patches. It
excludes both other classes. The ordinary app fetch applies all patches in
filename order; performance and instrumentation options default off in source.
S8-09's selected build options are explicit in `config/s8-09.env`.

| Patch | Class | Selector/default or purpose |
| --- | --- | --- |
| `zzzzzzzzzz-nbody-df-guard-stats.patch` | Instrumentation | DF_STATS=0 by default. Counts guarded vector comparisons and velocity replays and records the smallest outside relative distance. |
| `zzzzzzzzzzzz-nbody-walk-packet.patch` | Performance | WALK_PACKET=0. Eight spatial targets share a threaded walk with lane-specific opening decisions and ordered forces. |
| `zzzzzzzzzzzzz-nbody-packet-profile.patch` | Instrumentation | WALK_PROFILE charges each packet once in worker seconds and counts visits, hits and bodies per active lane. |
| `zzzzzzzzzzzzzz-nbody-step-overhead.patch` | Instrumentation | STEP_OVERHEAD=0 (S13-16). Two step marks in the step loop. With STEP_OVERHEAD=1 the build links the Instrumentation helper `src/nbody_step_overhead.c` and wraps libgomp entry points (`-Wl,--wrap=GOMP_*`) to split each step into region busy, fork, scheduling, barrier wait, end imbalance, join and serial gaps. Default build flags and code unchanged. |
| `zzzzzzzzzzzzzzz-nbody-serial-marks.patch` | Instrumentation | STEP_OVERHEAD=0, WALK_PROOF=0 (S13-17). Named serial markers (`NB_OVERHEAD_MARK`) in the step, tree, force and likelihood code; with STEP_OVERHEAD=1 `src/nbody_step_overhead.c` charges the master's serial time between regions to them (`OVERHEAD_SERIAL`). Proof hooks from `src/nbody_serial_proof.h` (WALK_PROOF=1 only): walk order vs the serial tree chase, window histograms dump. Both expand to nothing by default. |
| `zzzzzzzzzzzzzzzz-nbody-serial-gaps.patch` | Performance | SERIAL_GAPS=0 (S13-17), bit mask. 1: the packet walk's target order is listed while TREE_VARIANT=5 threads the tree (replaces a serial pointer chase per step). 2: likelihood window evaluates the Lua histogram parameters and parses the data histogram once, then deep-copies per step. 4: histogram per-body coordinates computed in parallel by the same out-of-line functions; serial binning and sums unchanged. 8: outlier passes over the compact per-body arrays. Results bit-identical (S13-17 report). |
| `zzzzzzzzz-nbody-generation-progress.patch` | Instrumentation | KNC_WRAPPER_FILES unset: no side files; atomic setup body counts |
| `boinc/cygwin-win32.patch` | Correctness/portability | BOINC Cygwin/Win32 API compatibility |
| `crlibm-config-path.patch` | Correctness/portability | Handwritten configuration include path |
| `nbody-king-const.patch` | Correctness/portability | Compatible read-only callback types |
| `nbody-result-contract.patch` | Correctness/portability | Stock result banner and wrapper contract |
| `nbody-wrapper-files.patch` | Correctness/portability | Wrapper checkpoint/progress/graphics file protocol |
| `popt-cygwin.patch` | Correctness/portability | Avoid duplicate Cygwin declaration |
| `nbody-force-chunk.patch` | Performance | NBODY_FORCE_CHUNK unset preserves upstream scheduling; card build selects 4 |
| `z-nbody-gen-pipeline.patch` | Performance | NBODY_GEN_PIPELINE=0; exact one-step golden-section root/search speculation |
| `zzzzz-nbody-gen-profile.patch` | Instrumentation | NBODY_GEN_PROFILE=0; generator nested wall timers and per-body counts |
| `zzzzzz-nbody-df-special.patch` | Performance | NBODY_DF_SPECIAL=0; concrete Plummer/cored nodes |
| `zzzzzzzz-nbody-df-batch.patch` | Performance | DF_BATCH=0; exact-order speculative golden-section and rejection integral batches |
| `zzzzzzz-nbody-df-vector8.patch` | Performance | DF_VECTOR8=0, DF_VECTOR8_GUARD=0; relaxed eight-node integrand and empirical exact replay |
| `../probes/s10-df-vmath/performance.patch` | Performance | NBODY_DF_VMATH=0; isolated unguarded numerical experiment |
| `z-nbody-df-reuse.patch` | Performance | NBODY_DF_REUSE=0; share identical stencil samples |
| `../probes/s9-df-vector/performance.patch` | Performance | NBODY_DF_VECTOR=0; certified eight-node experiment, requires reuse |
| `../probes/s9-df-vector/instrumentation.patch` | Instrumentation | NBODY_DF_STATS=0; vector attempts and exact replays |
| `nbody-parallel-quad.patch` | Performance | NBODY_PARALLEL_QUAD=0 |
| `nbody-static-integrate.patch` | Performance | NBODY_STATIC_INTEGRATE=0 |
| `nbody-tree-variants.patch` | Performance | NBODY_TREE_VARIANT=0 (upstream); 1 CofM, 2 pool |
| `nbody-tree3.patch` | Performance | NBODY_TREE_VARIANT=3 opts into balanced pool and parallel threading; default remains 0 |
| `nbody-tree4.patch` | Performance | NBODY_TREE_VARIANT=4 opts into stable parallel per-level partition; default remains 0 |
| `zzzzzzzz-nbody-tree5.patch` | Performance | TREE_VARIANT=5 opts into larger frontier jobs, alternating partition buffers and threading with final successors. |
| `zzzzzzzzz-nbody-tree-proof.patch` | Instrumentation | TREE_IDENTITY reports the selected frontier limit. NBODY_TREE_DUMP in an identity build writes canonical node bytes for every map. |
| `nbody-vector-gravity.patch` | Performance | NBODY_VECTOR_GRAVITY=0 |
| `zzz-nbody-walk-layout.patch` | Performance | NBODY_WALK_LAYOUT=0 |
| `zz-nbody-phase-timers.patch` | Instrumentation | NBODY_PHASE_TIMERS=0 |
| `zz-nbody-tree-instrumentation.patch` | Instrumentation | Tree subphase timers; NBODY_TREE_IDENTITY=0 |
| `zzzzz-nbody-walk-performance.patch` | Performance | WALK_PREFETCH=0, WALK_HOT=0, WALK_SCHEDULE=0; in-place hints, tree-time hot fields, force scheduling |
| `zzzzzz-nbody-walk-profile.patch` | Instrumentation | WALK_PROFILE=0, WALK_PROOF=0; per-thread counters/timers and force byte proof |
| `zzzzzzzzzz-nbody-potential-profile.patch` | Instrumentation | WALK_PROFILE=1 adds per-thread Milky Way external acceleration timing |
| `zzzzzzzzzzz-nbody-phase-io.patch` | Instrumentation | PHASE_TIMERS records checkpoint writer calls and wall time, plus the initial gravity map included in setup |
| `zzzzzzzz-nbody-walk-memory-proof.patch` | Instrumentation | WALK_MEMORY_PROOF=0; live body/tree mapping backing in a separate diagnostic build |
| `zzzzzzz-nbody-walk-memory.patch` | Performance | WALK_ORDER=0, WALK_HUGEPAGES=0; exact target permutation and native tree/body backing |
| `zzzz-nbody-walk-counters.patch` | Instrumentation | Host-only NBODY_WALK_COUNTERS=0 |

Performance patches contain no numerical correctness fix. S8-09 separated the
static integrator from phase timers, tree algorithms from tree timers/identity
checks, and walk layout from debug counter hooks. Applying the complete new
sequence reconstructs the already-tested source unchanged. Counter helpers in
`src/nbody_walk_layout.h` are enabled only by the separate instrumentation
hooks/option; they are compiled out of card timing binaries. The timer patch
precedes tree instrumentation and layout; walk counters are applied last.

- `popt-cygwin.patch`: do not redeclare Cygwin's existing `glob_pattern_p` (S1-01).
- `crlibm-config-path.patch`: include `crlibm_config.h` through the include
  path rather than requiring a generated header inside the upstream tree.
  This allows the checked-in handwritten configuration in `config/`.

Histogram capture uses upstream `--print-histogram`; no histogram output patch is needed.

- `nbody-wrapper-files.patch` (S2-02): opt-in `KNC_WRAPPER_FILES=1` publishes
  progress at safe simulation steps and acknowledges requested checkpoints
  only after upstream's checkpoint writer succeeds. No science or checkpoint
  layout changes. Version 1.96 stores its fixed
  softening array inline in checkpoints; the 1.97 pointer-repair helper is
  removed. Both x86 and k1om use the same patch. S3-01 adds opt-in
  wall-clock snapshots at safe steps, using the shared S3-02 wire header,
  deterministic subsampling and atomic rename. No body evolution changes.
- `nbody-result-contract.patch` (S7-02): when `KNC_WRAPPER_FILES` is enabled,
  emit upstream's `<search_application>` banner in standalone science stderr.
  The wrapper forwards that stream to BOINC, whose captured 196/mt results
  declare no output files. Ordinary standalone output and science arithmetic
  are unchanged.
- `boinc/cygwin-win32.patch` uses the compiler's `__CYGWIN__` guard consistently
  for its compatibility changes, including upstream header/CRT branches; no
  synthetic `__CYGWIN32__` build definition is required.

- `nbody-force-chunk.patch` (S5-02): exposes `NBODY_FORCE_CHUNK` in the two
  gravity loops, two integration loops and guided shared-memory loop. Each
  translation unit retains its original `4096 / sizeof(...)` default; schedule
  kinds and per-body calculations are unchanged. `mk/Makefile` selects 4 for
  card builds and leaves x86 at the upstream default.

- `nbody-vector-gravity.patch` (S6-03, rebased S7-01): opt-in eight-body walk,
  default off. Softening follows 1.96 exactly: sum node/body types and select
  LM/cross/DM from `eps2[3]`, including tree cells. Arithmetic order and
  quadrupoles match the scalar walk. Host chunk4/vector identity is checked
  by `tests/nbody_196_matrix.py`.
- `nbody-king-const.patch` (S7-01): make the King read-only model arguments
  const through its ODE callbacks, matching gauss_quad's callback type.
  GCC 16 otherwise rejects the incompatible function pointer in 1.96.
  No function bodies, constants or arithmetic are changed.

CORE-MATH portability patches were removed: that code does not exist in 1.96.
All remaining patches were checked against pristine 1.96 and regenerated
with its context/line numbers. Fetch also verifies the fully patched state.

- `zz-nbody-phase-timers.patch` (S8-01): `NBODY_PHASE_TIMERS=1` measures
  tree, force, integration, per-step likelihood, final results, setup and
  whole-run wall times using OpenMP. Default off. PHASE records are emitted
  to stderr after results; steps is a count (seconds is zero). Setup includes
  the initial gravity evaluation and overlaps tree/force totals.
  `nbody-static-integrate.patch` separately selects static scheduling for the
  two independent per-body integrator loops with `NBODY_STATIC_INTEGRATE=1`;
  default off. Build with make variables
  `PHASE_TIMERS=1 STATIC_INTEGRATE=1`; `scripts/build-s8.sh` builds the
  requested three variants, `tests/phase_timers.py` checks large-case outputs.
- `nbody-parallel-quad.patch` (S8-03): `NBODY_PARALLEL_QUAD=1` records the
  original mixed-dwarf quadrature recurrence, evaluates its nodes with an
  OpenMP static loop, then accumulates in the original order. The original
  decimal constants, counter exit, sign and expression grouping are retained.
  Nested parallel calls, uninitialized lazy models and unsupported profiles
  use the original serial routine. Default off (`PARALLEL_QUAD=0` in make).
  `scripts/build-parallel-quad.sh` enables it for the scalar chunk-4 card
  binary; `scripts/test-parallel-quad.sh` checks the actual generator against
  pristine 1.96. Capture hooks live only in the test translation units.
- `nbody-tree-variants.patch` (S8-07/S8-09): serial insertion with parallel
  moments or a persistent contiguous arena, stable depth-three partition and
  slab allocation. TREE_VARIANT=0 keeps the upstream algorithm. Pool ownership
  is reset when states are initialized/cloned/restored and released on teardown.
  Its separate instrumentation patch supplies subphase allocation accounting
  and the every-build serial-tree comparison used by the acceptance proof.
- `zzz-nbody-walk-layout.patch` (S8-08/S8-09): a transient walk-order cell/body
  view, guarded successor prefetch, exact original-index force scatter and
  original storage restoration. Allocation/packing/scatter stay inside the
  existing force phase. `zzzz-nbody-walk-counters.patch` adds only debug hooks
  for host traversal/force counters; no timing build enables those counters.

- `nbody-tree3.patch` (S9-04): variant 3 extends the pool with a stable adaptive
  frontier capped at max(2, nbody/(4*threads)) bodies per job. Largest jobs run
  first with dynamic scheduling. Serial top cells preserve octant arithmetic;
  parallel threading uses local boundaries followed by serial successor repair.
  All new algorithm paths require TREE_VARIANT=3. Frontier balance counts and
  model diagnostics belong to `zz-nbody-tree-instrumentation.patch` and require
  TREE_IDENTITY=1; the card timing build excludes them.
- `z-nbody-df-reuse.patch` (S9-05): explicitly reuse the five distinct samples of
  initialized read-only models, retaining all stencil expressions and their
  evaluation order. Center potential samples are shared too. Other profiles
  retain upstream sampling. `DF_REUSE=1`, off by default.
- `../probes/s9-df-vector/performance.patch` (S9-05): separate eight-node vector/ball arithmetic
  experiment using libknc_vmath log/atan and S8-05-style guarded comparisons
  with full RNG replay on uncertainty. Requires `DF_REUSE=1`; off by default.
  See `docs/research/s9-df-bound.md` for the enclosure argument and selection
  rule. Its incomplete-gamma tail samples are exact scalar calls. The final
  selected options and measurements are in the S9-05 Engineer report.
- `../probes/s9-df-vector/instrumentation.patch` (S9-05): instrumentation only, optional
  `DF_STATS=1` counts guarded velocity attempts and exact replays. It is
  separate from both performance patches and does not affect decisions.

The S9-05 vector/stats patches are archived **outside the fetch sequence** after
81.1% core-small exact replay and a host slowdown. They apply after all ordinary
patches, to an isolated experiment tree generated by `scripts/s9-df.py experiment`.
They are not part of the selected card/full-generation source. The named class
for each archived patch remains exclusive. `DF_VECTOR=1` builds require that
isolated source; they cannot silently select an absent implementation.

- `nbody-tree4.patch` (S9-06): variant 4 keeps variant 3's frontier cap,
  insertion, moments and successor repair. Per-level octant paths are computed
  in parallel from exact parent midpoints. Contiguous 64-body tiles count keys;
  per-group prefixes in tile order and ordered local scatters preserve body
  order independently of thread scheduling. Persistent grouping scratch is
  released with the pool. Upper cells are stored child-before-parent after
  reversing breadth order; per-cell octant arithmetic is unchanged. expandBox
  retains variant 3's exact max reduction. No instrumentation is in this patch.

- `z-nbody-gen-pipeline.patch` (S10-03): overlap both possible next
  golden-section root/search preparations with the current quadrature node
  team. Keep the original decision, bisection and RNG order; consume only
  bitwise matching velocity keys. Initialized read-only non-King models only;
  all other paths remain original. `GEN_PIPELINE=1` requires parallel quadrature
  for an active path; default off. This is speculative algorithmic parallelism.
- `zzzzz-nbody-gen-profile.patch` (S10-03): `GEN_PROFILE=1`, default off,
  partitions caller wall time into exclusive generator subphases and reports
  inclusive max/rejection times plus integral/attempt/RNG counts. Node dispatch
  includes team overhead and the implicit barrier. See
  `docs/research/s10-gen.md` for timer semantics, measurements and predictions.
S10-02 performance helpers: `src/nbody_walk_prefetch.h`; instrumentation helpers:
`src/nbody_walk_profile.h` and `src/nbody_walk_snapshot.h`. Each new patch and
helper has exactly one class.
WALK_HOT reuses common-node padding for rcrit2, puts mass beside position and
quad immediately after the node; More follows it. FP64 node/body/cell sizes
stay 64/96/160. Existing pool construction writes this layout directly. Body
checkpoint offsets change: resume with the same build options. WALK_SCHEDULE=1
selects dynamic1; 2 guided with FORCE_CHUNK minimum; 0 preserves existing
dynamic scheduling. Profiling requires OpenMP and scalar gravity. All new
options default off.

- `zzzzzz-nbody-df-special.patch` (S10-05), **Performance**: `DF_SPECIAL=0` by
  default. With reuse and parallel quadrature enabled, dispatch once per
  integral to concrete Plummer-light/cored-dark stencils and direct node calls.
  Original expressions, crlibm, gamma routine, node recurrence and accumulation
  order are retained. Other models, uninitialized models, arbitrary callbacks,
  nested quadrature and active generator pipelining keep the original path.
- `../probes/s10-df-vmath/performance.patch` (S10-05), **Performance** experiment:
  `DF_VMATH=0`, isolated source only, never fetched or selected by the release.
  Replaces only the specialized log/atan/exp with actual libknc_vmath lane
  cores; the installed double atan is expressed as atan2(x,1). The incomplete
  gamma implementation and its crlibm calls stay scalar and unchanged.
  No certified bound or replay. See `docs/research/s10-df-special.md`.
S10-07 performance helpers are `src/nbody_walk_order.h` and `src/nbody_walk_pages.h`.
`WALK_ORDER=1` uses threaded-tree DFS indices and static four-body chunks; pin
OpenMP threads in groups of four actual siblings. Per-target arithmetic, nodes,
body storage order and force slots stay unchanged. Custom Lua potentials and
incomplete permutations (including massless targets) use generation order.
`WALK_HUGEPAGES=1` uses paired native allocation/free for the pool and all live
body-array ownership paths, including clone/checkpoint restore. It uses Linux
2 MiB-aligned allocations, sizes rounded to 2 MiB, and THP advice with ordinary
free, following the lead's current MPSS state note. It never changes kernel policy; no mapping success is promised.
The separate `src/nbody_walk_memory_proof.h` is Instrumentation and is compiled
only into the card diagnostic binary. Both performance options default off.

- `zzzzzzz-nbody-df-vector8.patch` (S10-09), **Performance**: opt-in
  `DF_VECTOR8=1` requires `DF_SPECIAL=1` and evaluates eight independent
  Plummer/cored quadrature nodes with IMCI vector arithmetic, libknc_vmath
  log/exp/pow/atan2, and lane-masked gamma convergence. The serial quadrature
  recurrence and sum order are unchanged. `DF_VECTOR8_GUARD=1` optionally
  replays uncertain velocities from saved dSFMT state with exact nodes using
  an empirical margin. Both default off. `src/nbody_df_vector8.h` is a
  Performance helper. Counters, real-node/body/RNG capture and diagnostic
  wrappers live exclusively in tests/probes, outside this patch. See
  `docs/research/s10-df-vector8.md` and the S10-09 Engineer report.
  The owner comparison `DF_VECTOR8_SCALAR_LOG_ATAN=1` keeps exact crlibm
  log_rn/atan_rn per active lane while retaining vector arithmetic,
  libknc_vmath exp/pow and masked gamma convergence; its default is 0.

- `zzzzzzzz-nbody-df-batch.patch` (S10-10), **Performance**: `DF_BATCH=0` by default; requires vector8 and disables the older generator pipeline. `src/nbody_df_batch.h` contains only scheduling, speculative value caches and copied-state RNG lookahead. Counters are injected only into diagnostic translation units.

- `zzzzzzzzz-nbody-generation-progress.patch` (S11-03), **Instrumentation**: opt-in `KNC_WRAPPER_FILES` atomic `generation` body counts every 64 completed mixed-dwarf bodies and at both endpoints. No science arithmetic or RNG changes.
