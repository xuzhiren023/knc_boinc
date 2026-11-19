# Hand optimizations and compiler gaps (for GCC-KNC, 2026-11-18)

MilkyWay N-body 1.96 on KNC: hand changes, compiler gaps, exactness, flags
Repo: C:/Users/xuzhi/Documents/knc-boinc. Card numbers come from STATUS.md lead notes. Receipts before S13 are on the laptop only (runs/card/*); the S13 receipts are in docs/receipts/.
The exact baseline drifts by about 5 s between card windows, so only compare numbers from the same window.

(1)+(2) CHANGES. Each entry gives: change, why, card result, exact or not. "C:" is what the compiler failed to do.

STAR SETUP (dist_fun -> gauss_quad -> fun)
- PARALLEL_QUAD (S8-03, patches/nbody-parallel-quad.patch): serial node recurrence, then OpenMP parallel fun calls, then the original serial sum. Why: generation was serial and one card thread is about 10x slower than a laptop core. Card: not measured (the card never ran without it). x86: 140.2 -> 36.9 s at 12 threads. Exact by construction. Adopted.
  C: none. The recurrence is serial, and fun is an indirect call with lazy init (a hidden write), so autoparallelization is illegal.
- DF_REUSE (S9-05, patches/z-nbody-df-reuse.patch): computes the 5 stencil samples once, so 29 sampler calls -> 15 per node. Card core-small 62.45 -> 47.61 s (-23.8%, STATUS window 3). Exact. Adopted.
  C: GCC already CSEs pure calls (df-readonly.s has 15 calls, df-opaque.s has 29). Lazy set_model_params makes the samplers impure. The GCC-KNC lead decided: no ticket.
- DF_SPECIAL (S10-05, patches/zzzzzz-nbody-df-special.patch): replaces the function pointer and type switch with inline concrete stencils. Card 52.61 -> 52.31 s (-0.6%, noise). Exact. Adopted.
  C: no devirtualization or specialization. Afterwards the loop still reports "unsupported control flow": crlibm and incomplete-gamma calls clobber memory (build/s10/df-special/card-special-vec.txt).
- GEN_PIPELINE (S10-03): speculative root/search on node-team workers. Card setup 47.99 -> 43.71 s (-9%). Exact. Not adopted (DF_BATCH superseded it).
  C: none (algorithmic).
- FAST_DF (S8-05, branch ticket/S8-05 only): blocked guarded DF with SIMD weighting only. Card: not measured. x86: slower than the exact quad (49.0 vs 38.1 s). Exact on x86 through replay. Not adopted.
  C: fun stays scalar (indirect call, crlibm, scalar gamma).
- DF_VECTOR ball arithmetic (S9-05, probes/s9-df-vector/): certified error bound plus exact replay. Card: no binary, the KNC compile failed. x86: 2.3x slower, 81% of velocities replayed. Rejected.
  C: by-value struct of two 64-byte vectors gives "unsupported KNC register ABI mode" (probes/s9_df_ball_abi.c).
- DF_VMATH (S10-05, probes/s10-df-vmath/): unguarded 1-ULP libknc_vmath in one lane. Card 52.22 vs 52.31 s (no gain). Not exact by construction; 0 bodies changed. Not adopted.
  C: plain atan gives "unsupported SLP instances"; there is no double atan entry and no correctly rounded (CR) vector math (probes/s10_df_vmath_repro.c).
- DF_VECTOR8 + SCALAR_LOG_ATAN + GUARD (S10-09, patches/zzzzzzz-nbody-df-vector8.patch): hand 8-lane integrand with masked gamma and an empirical replay guard. Unbatched card, core-small / real-steps: exact 54.3/246.1 s, vector 57.3-58.2/279.8-290.3 s (slower; about 42 vectors per integral for 240 threads). Measured identical only. Adopted only inside DF_BATCH.
  C (probes/s10_df_vector8_repro.c):
  * mixed log/atan/exp/pow loop gives "unsupported SLP instances";
  * per-lane gamma convergence gives "unsupported outer-loop form";
  * a 3-vector aggregate return is rejected by the ABI even with always_inline.
- DF_BATCH (S10-10, patches/zzzzzzzz-nbody-df-batch.patch): runs 6-12 speculative integrals per wave. Card core-small 52.1 -> 41.5 s (-20%), real-steps 251.5 -> 181.9 s (-28%), full 117676 1,678 -> 1,294 s (-23%) (runs/card/real-117676/). Measured identical only. Adopted.
  C: none new (algorithmic). It inherits the S10-09 items.
- STATIC_INTEGRATE (S8-01): schedule(static) for the integrators. Card 0.18 -> 0.08 s of a 27.4 s run. Exact. Adopted.
  C: none.
- S12-02 CR vector log/atan: blocked on GCC-KNC M6 (deferred). S13-07 wave efficiency: not started.

FORCE WALK
- FORCE_CHUNK=4 (S5-02): no isolated card A/B. Exact. Adopted.
- VECTOR_GRAVITY (S6-01/S6-03, patches/nbody-vector-gravity.patch): 8 targets with independent cursors. About 2% on force; whole run 30.7 vs 30.9 s. Measured identical only. Not adopted.
  C: cannot vectorize the walk; gathers are scalar through the stack; masks compile to vpandq/vpxorq instead of k-registers; the opening compare stays on x87.
- WALK_LAYOUT (S8-08): per-step copy into walk order. Force +58% (20.51 vs 12.98 s). Exact. Not adopted.
- WALK_PREFETCH (S10-02): force 12.71 -> 12.82 s (no gain). Exact. Not adopted.
  C: -fprefetch-loop-arrays emits zero hints for a linked successor (probes/walk-prefetch.c).
- WALK_HOT (S10-02): hot-field layout, 12.70 vs 12.71 s. Exact. Not adopted.
- WALK_SCHEDULE (S10-02): card not measured. Not adopted.
- WALK_ORDER (S10-07): DFS permutation. Force +8% on large, +27% on real-steps. Exact. Not adopted.
- WALK_HUGEPAGES (S10-07): -0.4% / -1.3% (noise). Exact. Not adopted.
- WALK_PACKET (S13-11, patches/zzzzzzzzzzzz-nbody-walk-packet.patch): 8 spatial targets share one cursor, with per-lane masks and a resume stack. Card 40k-steps: force map 9.412 -> 6.607 s (-29.8%), post-setup -20.8% (docs/receipts/2026-11-18-s13-11-card-*-timers.json). Exact by argument plus 7,872,000 byte-identical triples. Adopted.
  C: "unsupported control flow in loop" (probes/s10_walk_scalar.c); no cross-target packetization; masked compare/blend was written as inline asm.
- Scalar walk items left to GCC-KNC (S10-02, S13-10): eps2 rematerialized on the stack per interaction; accumulators in stack slots; 6 fxch; fsqrt -> div chain not scheduled. Not measured.

TREE BUILD
- S8-02 parallel tree (malloc per thread): 13.2 -> 70.4 s (5x slower). Not adopted.
- TREE_VARIANT=2 pool (S8-07): large case whole 27.45 -> 23.72 s. Superseded.
- TREE_VARIANT=3 (S9-04): 23.99 -> 20.95 s. Superseded.
- TREE_VARIANT=4 (S9-06, parallel exact partition): 20.95 -> 15.89 s, tree 2.07 s. Exact (34,710 identity checks). Adopted.
- TREE_VARIANT=5 (S13-12): in progress, not measured.
- No compiler items were claimed for the tree.
- POTENTIAL_VECTOR8 (S12-01): stopped at the gate (under 3% of runtime); not measured.
- Instrumentation only, off in the release: GEN_PROFILE, DF_STATS, TREE_IDENTITY, phase-io, potential-profile.

(3) NOT BIT-EXACT BY CONSTRUCTION
- DF_VMATH, DF_VECTOR8, DF_BATCH (in the release):
  * libknc_vmath is within 1 ULP but not correctly rounded;
  * the finite-difference stencils amplify that error (one of 512 lanes was off by 6,065,920 ULP);
  * the guard margin is empirical: 1000x the observed maximum, and the closest outside comparison was only 1.0039x the margin (S13-02, 7 seeds);
  * config/release.env says "measured, not proven". The exact alternative is config/release-exact.env.
- S9-05 certified bound: rigorous but too loose to use.
- VECTOR_GRAVITY / WALK_PACKET versus the card x87 path: IMCI uses the binary64 exponent range, x87 PC53 keeps an extended range. Counterexample in docs/vector-gravity.md (mass 2^900 at 2^600). They match stock x86 SSE2 behaviour.
- Lane-0 IMCI scalar double (GCC-KNC S14-44): exponent range and exceptions differ from x87.

(4) FLAGS
- Release: -O2 -g -fopenmp -fno-strict-aliasing -ffp-contract=off -fno-math-errno -march=knc.
- DF_VECTOR8 adds -mveclibabi=knc and -lknc_vmath. No fast-math. PGOFLAGS is empty.
- PGO (S9-01): core-small -4.2%, large 0%. Not adopted. Profile IDs depend on object paths.
- -O3 (S8-09): no clean card A/B (confounded by the layout change). docs/PLAN.md D1: -O2 kept because of open -O3 ICEs.
- S5-01 twin sweep: -O2 and -O2 -funroll-loops tied; -O3 and -mphinix not extractable; no card run.
- GCC-KNC S14-44: no flag beats -O2 -march=knc -ffp-contract=off by more than 0.7%.
- -fprefetch-loop-arrays: no hints emitted.
- LTO: never tried.
- x86 -march=native faulted (exit 2816).
- OpenMP settings (S9-01): libgomp defaults hold (about 4% spread, single runs). DF_BATCH windows use GOMP_CPU_AFFINITY=1..240 with OMP_PROC_BIND=TRUE.

S13-17 SERIAL GAPS PER STEP (card-proven 2026-11-19, sent to GCC-KNC lead 12:15 AM ET)
Card 40k-steps, 240 threads: step 61.03 -> 38.53 ms (-36.9%); serial time 29.1 -> 7.3 ms per step; likelihood call 172 -> 58 ms; eight likelihoods exact.
- B: a serial map over pure out-of-line functions, then an ordered serial bin reduction. Autopar refuses it even with const callees; the hand split (parallel map, serial in-order binning) took the per-body coordinate block from 86 to 0.36 ms per call. Repro: probes/s13_17_hist_map.c.
- A: double-to-int truncation emits fnstcw/fldcw/fistpl/fldcw per element and now bounds the compact outlier loop (19 ms per call on the card). Repro: probes/s13_17_dtoi.c.
- C: walk order built during parallel tree threading (16.5 ms per step serial chase removed); Lua and histogram file read once; outlier passes on compact arrays instead of 96-byte body records (knc-twin: 2.17 M -> 0.49 M cycles per pass).

GENERAL LESSONS FOR THE COMPILER
- Pointer-chasing loops: offer outer-loop or cross-iteration packetization with per-lane masks. Without it, every tree-style walk stays scalar.
- Lazy-initialization callees defeat purity and CSE. Interprocedural specialization on a "ready" state, or clone-and-version, would recover it.
- Devirtualize and specialize indirect callbacks inside hot loops.
- Treat known math calls as non-clobbering so the loop stays vectorizable.
- Ship correctly rounded vector log/exp/atan/pow (and a double atan entry). 1 ULP is not enough when results are differenced.
- Support data-dependent per-lane loop exits (masked convergence loops).
- Pass and return aggregates of 2-3 512-bit vectors in registers.
- Scalar x87: hoist invariants, keep accumulators in registers, schedule around fsqrt/fdiv.
- Generate k-register predication for masked select and compare, so hand inline asm is not needed.
- Provide a next-node (linked-successor) prefetch.
- Vectorized code only pays when there are enough lanes in flight: about 42 vectors per job on 240 threads was slower than scalar. Expect algorithmic batching to be needed.
- Make profile IDs independent of object paths.
- -O3 ICEs block flag exploration.
