# S13-07 star setup: how each gain was obtained

For the GCC-KNC compiler lead. No MilkyWay knowledge is assumed. Card figures are predictions until the lead
runs `scripts/card-s13-setup.sh`; nothing here was measured on the card by the engineer.

## 1. The code in five sentences

"Star setup" creates N bodies one after another (N = 40,000 or 110,000 in real tasks). For each body it draws a
radius from a random number generator (dSFMT), then finds the maximum of a function d(v) by a golden-section
search (about 12 evaluations, each needing the previous comparison), then draws candidate velocities v and
accepts the first with u < d(v)/max (2.6 evaluations on average). One evaluation of d is a numerical integral:
about 112 quadrature intervals, 336 integrand values computed in 42 eight-lane vector blocks ("node blocks"),
then one sum over the intervals. Bodies are linked only through the generator's state: the number of draws a
body uses decides where the next body starts.

The numerical contract is absolute: every body and every generator state must equal the scalar program's, bit
for bit, because a server compares results between hosts. So the additions of the sum keep their source order,
every comparison is made on the same values, and the generator advances by the same draws in the same order.

Terms used below. *Wave*: one OpenMP parallel region that evaluates several integrals at once. *Release*: the
shipped build (`config/release.env`), which already evaluates 6 to 12 integrals per wave by speculating on both
branches of the search two levels deep (S10-10). *Exact scalar profile*: the same program with the vector
kernel off (`config/release-exact.env`), the reference for every identity test here. *Cut block*: a node block
with a sample beyond the dark component's cutoff radius, where the integrand needs pow, exp and an incomplete
gamma function; other blocks ("inner") need log, atan and algebra only.

## 2. Result

Two off-by-default options, both exact:

- `DF_AHEAD=1` (`src/nbody_df_ahead.h`, `patches/zzzzzzzzzzzzzz-nbody-df-ahead.patch`): each wave carries work
  for a predicted chain of following bodies instead of both branches of one body's search.
- `DF_HOIST=1` (`src/nbody_df_hoist.h`, needs `DF_AHEAD=1`): model-constant vector math of the cut branch is
  computed once per run instead of in every block.

| x86, 8 threads, star setup only | exact scalar | release | DF_AHEAD | DF_AHEAD + DF_HOIST |
| --- | ---: | ---: | ---: | ---: |
| core-small, 4,000 bodies, seconds (two runs each) | 26.6, 29.0 | 33.0, 37.7 | 14.4, 16.4 | 9.8, 10.6 |
| real-steps, 20,000 bodies, seconds | 160.2 | 171.7 | 77.9 | 41.4 |
| 40k-steps, 40,000 bodies, seconds | 312.0 | 365.9 | 165.9 | 82.1 |
| integrals evaluated per body (40k-steps) | 15.0 | 39.0 | 17.9 | 17.9 |
| evaluated but never used | 0% | 61.6% | 16.1% | 16.1% |
| waves per body (40k-steps) | one region per integral | 5.45 | 1.30 | 1.30 |
| bodies and generator states vs exact scalar | reference | identical | identical | identical |

Timings are single runs on a shared workstation (`OMP_NUM_THREADS=8`); the two core-small runs show the spread.
Counters are deterministic. Identity was checked on core-small, real-steps and 40k-steps (all bodies and all
generator states) and on the 110,000-body workunit 117676 with seven seeds (bodies), for both options.

Card, 240 threads, 40k-steps (frozen prediction, `docs/pilot-study/predictions.json` id `s13-07-setup-ahead`):
star setup about 350 s with the release; predicted about 100 s (75 to 140) with `DF_AHEAD`, about 70 s (50 to
105) with `DF_AHEAD` + `DF_HOIST`. The model and its inputs are in `docs/research/s13-setup-parallelism.md`.

## 3. Every technique, with its class

Classes: **A** a compiler could do it on the original source. **B** a compiler could do it with information it
lacks today (the missing fact is named). **C** algorithmic or contract-level; no compiler should do it alone.

| # | Technique | Kept | Class | Measured effect (x86 unless stated) | Why the results cannot change | Repro |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Integral memo keyed by the bits of (velocity, radius, component), filled ahead for a predicted chain of following bodies | yes, `DF_AHEAD` | C | waves per body 5.38 to 1.27; evaluated integrals 38.6 to 17.7 per body; core-small 33.0 to 14.4 s | The committing body runs the original search and rejection loops on the real generator; a memo value is the value the same routine returns for the same bits; predictions only decide what to compute early | `src/nbody_df_ahead.h` (no reduced form: it is a policy, not a loop shape) |
| 2 | One search point per body per wave instead of both branches two levels deep | yes (part of 1) | C | alone (chain of one body): evaluated 38.6 to 16.9 per body but 11.2 waves per body, 33.5 s; it pays only with technique 1 | Same comparisons on the same values | variant `ahead-depth1` in `scripts/s13-setup.py` |
| 3 | Rejection attempts requested 4 ahead of the last decided one | yes (default 4) | C | 1 / 2 / 4 / 8 ahead: waves per body 2.65 / 1.69 / 1.27 / 1.14, unused share 2% / 7% / 16% / 32%, 17.9 / 16.4 / 14.4-16.4 / 19.0 s | Attempts are drawn from a copy of the generator; the real one advances by the original two draws per attempt | variants `ahead-blind1`, `-blind2`, `-blind8` |
| 4 | Prediction state kept between waves (first 8 attempts drawn once per body, search replay continued instead of restarted) | yes | C | time outside waves, core-small: 0.130 to 0.097 s (first to final form, traced runs); planning itself 0.03 s of 14 s | Prediction only | `dfa_entry`, `dfa_search` |
| 5 | The ordered sum of each integral runs inside the wave, on the thread that finishes that integral's last block, instead of one after another on the calling thread | yes | B: the dependence "sum j needs only the blocks of integral j" (an OpenMP `task depend`, or a per-job completion count) | caller-thread time after the team: 0.104 to 0.001 s on core-small (release 154,260 sums); knc-twin: one sum 4,630 to 8,999 core cycles (3.7 to 7.3 us), 39 of them per body in the release | The same loop, same order, on another thread with the same x87 control word | `probes/s13_07_wave_schedule.c` (`wave_original`, `wave_flat`); twin on `sum_original` |
| 6 | Node blocks of all integrals as one list, cut into equal contiguous shares in thread order | yes | B: inner trip counts known only at run time, so no `collapse(2)`; a prefix sum is needed | not visible at 8 threads; arithmetic at 240 threads: largest per-thread share 4 to 3 blocks at 17 integrals, 6 to 5 at 24, equal at 6, 8, 12, 14 | Blocks are independent; each is computed once | `probes/s13_07_wave_schedule.c` prints the shares |
| 7 | The per-integral preparations (a scalar root search each) placed on different cores: thread 61*j mod 240 | yes | B: core topology of the team (`OMP_PLACES`) | not measurable on x86; card only | Scheduling only | `dfa_evaluate` |
| 8 | Seven vector math results per cut sample that depend on model constants only (2 pow, 1 exp, 2 log-gamma, 2 exp of it) computed once per run | yes, `DF_HOIST` | B for the scalar source: `restrict` (GCC-KNC then hoists them itself, see 4.1). B for the vector library ABI: purity and lane independence of the entry points | cut-block time 36.2 to 18.3 us per block (thread time), all node time x 0.525; core-small 14.4 to about 10 s, real-steps 77.9 to 41.4 s | Same entry point, same input bits per lane; 2,971,710 blocks of one run compared bit for bit by `S13_HOIST_CHECK` | `probes/s13_07_invariant_math.c` |
| 9 | log(x) shared by the two incomplete-gamma evaluations of one sample | yes (in `DF_HOIST`) | A for scalar code (GCC-KNC already does it when both calls are visible, see 4.1); B for the lane ABI | about 6% of cut-block time (12.7 to 11.9 relative to inner blocks), inside run-to-run noise | Same function, same input bits | `DFH_SHARE_LOG=0` variant `hoist-nolog-class` |
| 10 | Ordered sum with the multiplications split off and vectorized (three forms) | no | A (loop distribution, strided loads), plus a value-range fact for x87 (B) | knc-twin, one sum, data in L1 / cold: original 4,630 / 8,999 cycles; distributed 7,155 / 15,542; strided 7,965 / 16,453; flat arrays 2,734 / 12,000. Not built: after technique 5 the sum is off the critical path | Identical bits when no product leaves the binary64 range | `probes/s13_07_ordered_sum.c` |
| 11 | Reuse of integrals between bodies | no | C | none to reuse: every body has a new radius, so no (velocity, radius) pair repeats; the memo only reuses work when a prediction is revised | n/a | n/a |

Counts: A 2 (9, 10), B 4 (5, 6, 7, 8), C 5 (1, 2, 3, 4, 11).

Also considered and stopped on the model, not built: filling each wave up to a whole number of blocks per thread
with extra speculative work, and trimming a wave to the previous whole number (C). Both trade waves against
unused integrals; the model gives under 10% either way with its present uncertainty
(`docs/research/s13-setup-parallelism.md`, "What is left").

## 4. The A and B items in detail

### 4.1 Invariant math calls (techniques 8 and 9)

Original shape, scalar (`probes/s13_07_invariant_math.c`, `nodes_original`): a loop over nodes that evaluates

```c
out[i] = 4.0*M_PI*m->pcut * pow(m->rcut, -m->delta) * exp(m->rcut/m->rdecay) * pow(m->rdecay, m->delta+3)
       * (((m->gamma1 - upper_gamma(m->delta+3, r[i]/m->rdecay)) * (1.0/r[i]))
       + (upper_gamma(m->delta+2, r[i]/m->rdecay) * (1.0/m->rdecay)));
```

where `upper_gamma(a,x)` computes a log-gamma of `a` (two logs), its exponential, `log(x)`, one more exp and an
iteration. The model `m` is read through a pointer and the result is stored through another double pointer.

Compiler output today (GCC-KNC 16.2.0, `-O2 -march=knc -ffp-contract=off -fno-math-errno`), counted by running
the compiled code in knc-twin with the library calls as stubs (64 evaluations; call counts only, no timing):

| Form | Dynamic instructions | exp | log | pow |
| --- | ---: | ---: | ---: | ---: |
| `nodes_original` | 12,954 | 320 | 320 | 128 |
| `nodes_restrict` (the same source with `restrict` on the three pointers) | 4,894 | 131 | 68 | 2 |
| `nodes_hoisted` (by hand) | 4,957 | 131 | 68 | 2 |

So GCC-KNC already performs the whole transformation, including sharing `log(x)`, once it knows that the
stores do not modify the model. In the real program three more things stand in the way:

1. The scalar integrand reaches this code through `get_potential()`, a switch on the model type in another
   translation unit, called through a function pointer from a five-point stencil. Hoisting needs inlining across
   that call; LTO is not available on k1om (binutils 2.22 cannot load the plugin, USING.md section 9).
2. The release uses an eight-lane hand kernel (`src/nbody_df_vector8.h`) that calls the vector math library
   through its lane entry points: `int __knc_vmath_core_pow_8(const uint64_t* x, const uint64_t* y, unsigned mask,
   const uint64_t* passthrough, uint64_t* out)`. Arguments and result go through memory and the mask differs from
   block to block (`block_lane_abi` in the probe), so nothing can be shared or hoisted. Two facts are missing: the
   entry point is a pure function of its inputs, and the result of a lane does not depend on the mask or on the
   other lanes. A by-value vector ABI with `__attribute__((const))`, or `declare simd` variants the vectorizer
   knows, would carry both.
3. No IMCI intrinsics header exists (`immintrin.h` does not compile with `-march=knc`), so hand vector code can
   only use GCC vector extensions and library calls.

Hand-written form: `src/nbody_df_hoist.h`, generated from the S10-09 kernel text by `scripts/s13-setup-hoist.py`
(seven vectors computed once with all lanes active, `log(x)` taken once per sample).

Where the time is (x86, core-small, thread seconds summed over 8 threads, same 2,971,710 blocks):

| Kernel | inner blocks (884,522) | cut blocks (2,087,188) |
| --- | ---: | ---: |
| S10-09 kernel | 3.28 s, 3.7 us per block | 75.56 s, 36.2 us per block |
| `DF_HOIST` | 3.20 s | 38.21 s, 18.3 us per block |
| `DF_HOIST` without sharing log(x) | 3.88 s | 49.18 s (that run was slower overall; relative to its inner blocks 12.7 against 11.9) |

70% of the blocks are cut blocks and they took 96% of the node time. This had not been measured before: earlier
notes assumed the exact scalar log and atan per lane were the main cost.

knc-twin on the linked card kernel (`df8_nodes` of the `DF_AHEAD` card binary, crlibm `log_rn` and `atan_rn` in
the region, real blocks captured from the x86 run, results checked against x86 bit for bit):

| Region | Status | Core cycles |
| --- | --- | ---: |
| one inner block, one context | ok, `unvalidated_scenario_estimate` | 26,081 (10,481 instructions) |
| two contexts of one core, one inner block each | ok | 27,989 total, 13,995 per block |
| four contexts of one core, one inner block each | ok | 40,597 total, 10,149 per block |
| any cut block | unsupported | call to `__knc_vmath_core_pow_8` (not convertible, as in S10-10) |
| one inner block that reaches crlibm's accurate phase | unsupported | call to `p_accu` |

So the twin can now time the inner kind (four threads on a core finish four blocks in 1.56 times the cycles of
one) but not the kind that dominates. A twin comparison of the two kernels is therefore not available.
Assumption recorded by the run: one 64-byte `memcpy` stub per block with an assumed cost (56 cycles).

### 4.2 The ordered sum (techniques 5 and 10)

Original (`sum_original` in `probes/s13_07_ordered_sum.c`):

```c
for (size_t i = 0; i < count; ++i) {
    double coef1 = nodes[i].coef1;
    intv = intv + c1*nodes[i].f[0]*coef1 + c2*nodes[i].f[1]*coef1 + c3*nodes[i].f[2]*coef1;
}
```

Compiler output today: an x87 loop, four loads, six multiplies and three adds per interval,

```
.L4: fldl (%rdi); addq $1,%rax; fldl 8(%rdi); vprefetch1 1792(%rdi); fmul %st(3),%st; vprefetch0 896(%rdi)
     ... fmul %st(1),%st; addq $56,%rdi; faddp %st,%st(4); fldl -40(%rdi); fmul %st(2),%st; fmul %st(1),%st
     faddp %st,%st(4); fldl -32(%rdi); fmul %st(3),%st; fmulp %st,%st(1); faddp %st,%st(3); cmpq %rax,%rsi; jne .L4
```

`-fopt-info-vec-missed`: "couldn't vectorize loop", "unsupported SLP instances" (the reduction is in order, as
it must be). With the multiplications split into their own loop (`sum_distributed`) the product loop is still
not vectorized: "no array mode for V8DF[7]", "permutation not supported, using elementwise access", "not
falling back to elementwise accesses" (the record is seven doubles; a group load of four of them with stride
seven is not supported and no gather is tried). With four flat arrays (`sum_flat`) the product loop vectorizes
("loop vectorized using 64 byte vectors").

knc-twin, one sum of 112 intervals, profile `card-7120-measured`, all functional results equal to the host's:

| Form | data in L1 | first touch from L2 | first touch from memory |
| --- | ---: | ---: | ---: |
| `sum_original` | 4,630 | 7,596 | 8,999 |
| `sum_distributed` | 7,155 | 11,231 | 15,542 |
| `sum_strided` | 7,965 | 12,151 | 16,453 |
| `sum_flat` | 2,734 | 7,010 | 12,000 |

All `unvalidated_scenario_estimate` (no declared validated shape). The original costs 41 cycles per interval in
L1; the twin's limiting constraints are the two-cycle issue spacing of one thread and x87 serialization, then
the dependency through the sum. Splitting the loop on x87 only adds stores and reloads. The flat layout wins
1.7 times in L1 and nothing when the data arrives from another core's cache, which is the real case (the node
values were just written by other threads; the twin does not model cache-to-cache transfers, the two cold
columns bracket it). The x87 caveat: a vector multiply and an x87 multiply with 53-bit precision control round
the same way only while no product leaves the binary64 exponent range.

What was done instead (technique 5): the sum is unchanged, but each integral's sum runs on the worker that
completes that integral, so sums of different integrals overlap. Reduced form: `probes/s13_07_wave_schedule.c`.
The same probe shows technique 6. Both are scheduling facts a compiler or the OpenMP runtime lacks: there is
no way to say "parallel over j, inner trip count `count[j]` known at run time, split evenly" or "run this
serial tail per j as soon as j's iterations are done" short of tasks with dependences.

## 5. What this says to GCC-KNC

1. Math calls with loop-invariant arguments: GCC-KNC hoists and shares them when aliasing allows (4.1). The
   star setup needed `restrict`-like knowledge across a function-pointer call in another file. Cross-file
   inlining (LTO) or an IPA pure/const pass that sees the callee would have removed half of the node time of the
   release (node time x 0.525 on x86) with no source change.
2. `libknc_vmath` lane entry points are opaque to the optimizer. A declaration the compiler can reason about
   (const, by value, lane-independent) would allow the same hoisting in vector code.
3. Scalar double arithmetic on x87 is the cost of every serial piece here: the ordered sum (41 cycles per
   interval against a 9-cycle dependency bound for three additions) and the per-integral root search (184 us
   per integral on the card in S10-03, now run once per wave on one thread per integral and the largest fixed
   cost of a wave in the model). "Scalar double off x87" would shorten both.
4. Strided group loads from an array of 56-byte records are not vectorized and no gather fallback is tried
   (4.2). Not worth much here; reported because the message is easy to reproduce.
5. The correctly rounded vector log and atan asked for in S10-09 matter less than assumed for this program: 96%
   of node time is in the cut blocks, whose cost is pow, exp and the incomplete-gamma iteration.
6. knc-twin: the node kernel with crlibm in the region now converts and matches x86 bit for bit; the vector math
   lane cores and crlibm's accurate phase are the remaining blockers for timing the dominant block kind.

## 6. Earlier star-setup techniques, for context (not re-measured here)

From `docs/gcc-knc-lessons.md` and the tickets named; classes assigned by this engineer.

| Technique (ticket) | Class | Recorded effect | Repro |
| --- | --- | --- | --- |
| Parallel node evaluation with the node recurrence and the ordered sum kept serial (S8-03, `PARALLEL_QUAD`) | B: the integrand is an indirect call with lazy initialization (a hidden write), so the loop cannot be proven parallel | x86 140.2 to 36.9 s at 12 threads; the card never ran without it | `tests/quad_kernel.c` |
| The five stencil samples computed once for both derivatives, 29 sampler calls to 15 per node (S9-05, `DF_REUSE`) | B: purity of the samplers (GCC already shares pure calls; lazy `set_model_params` makes them impure) | card core-small 62.45 to 47.61 s | `probes/s8_df_reuse.c` |
| Concrete Plummer/cored stencils instead of the function pointer and type switch (S10-05, `DF_SPECIAL`) | A: devirtualization and specialization | card 52.61 to 52.31 s (noise); base of the vector kernel | `tests/s10_df_special_kernel.c` |
| Eight nodes per vector with masked incomplete gamma, exact scalar log/atan per lane, replay guard (S10-09, `DF_VECTOR8`) | A/B: outer-loop vectorization with per-lane convergence, vector math | card, unbatched: 54.3 to 57.3-58.2 s (slower: 42 vectors per integral for 240 threads) | `probes/s10_df_vector8_repro.c` |
| Six to twelve speculative integrals per wave (S10-10, `DF_BATCH`) | C | card core-small 52.1 to 41.5 s, full 117676 1,678 to 1,294 s | `src/nbody_df_batch.h` |

## 7. Reproduce

```bash
bash scripts/s13-setup.sh build exact batch ahead hoist hoist-check ahead-class hoist-class
bash scripts/s13-setup.sh run exact core-small          # also: batch, ahead, hoist; real-steps, 40k-steps, seed-34086709..15
bash scripts/s13-setup.sh compare core-small hoist      # bodies and generator states against the exact scalar profile
bash scripts/s13-setup.sh run hoist-check core-small 0  # every block through both kernels
bash scripts/s13-setup.sh table
python tests/test_s13_setup.py                          # acceptance (reads the retained runs)
bash scripts/s13-setup-twin.sh                          # probes: compiler reports, knc-twin, call counts
bash scripts/s13-setup-twin.sh nodes                    # knc-twin on the linked node kernel
bash scripts/build-s13-setup.sh                         # card binaries
bash scripts/card-s13-setup.sh                          # lead only
```
