# S13-07 star setup: model, bounds, ranking and what was built

Card figures in this note are either reported by earlier lead runs (source named) or model output. The
engineer ran nothing on the card. x86 runs: `OMP_NUM_THREADS=8`, generation only, single observations on a
shared workstation (two core-small runs differ by up to 15%).

## 1. Unit of work and counters

Unit: one body of star setup (radius, maximum search, velocity rejection). In the release (S10-10) every
integral is evaluated inside a wave: one OpenMP region that prepares n integrals (a scalar root search each),
evaluates their node blocks (42 eight-lane blocks per integral), and sums each integral in source order on the
calling thread.

| Per body (x86 counters, deterministic) | core-small | real-steps | 40k-steps |
| --- | ---: | ---: | ---: |
| integrals the scalar program needs | 14.8 | 14.8 | 15.0 |
| release: integrals evaluated | 38.6 | 38.6 | 39.0 |
| release: evaluated and never used | 61.6% | 61.6% | 61.6% |
| release: waves | 5.38 | 5.38 | 5.45 |
| release: waves of 6 / 8 / 12 integrals | 78.7% / 2.7% / 18.6% | 78.7% / 2.7% / 18.6% | 78.7% / 3.0% / 18.3% |
| release: x86 seconds between waves, per body | 13 us | 12 us | 20 us |

The x86 time between waves (radius sampling, generator draws, search bookkeeping, memory allocation) is
0.05 to 0.8 s per run: 0.2% of x86 time. One card thread runs this x87 code about 12 times slower than a host
core (S10-03), so it is about 0.16 to 0.24 ms per body on the card, 2 to 3% of the release's 8.75 ms.

## 2. Card inputs

| Input | Value | Source |
| --- | --- | --- |
| star setup, release, 40k-steps | about 350 s = 8.75 ms per body | ticket S13-07 (lead, 2026-11-18) |
| root search and range on the caller, per integral | 184 us | S10-03 window 6: 10.9 s for 59,181 integrals |
| node recurrence plus ordered sum on the caller, per integral | 39 us (upper value for the sum) | same run: 2.3 s |
| one ordered sum, 112 intervals, one card thread | 4,630 to 8,999 core cycles = 3.7 to 7.3 us | knc-twin 0.4.0, `sum_original`, data in L1 to cold from memory; `unvalidated_scenario_estimate` |
| one inner node block | 26,081 cycles alone; 10,149 per block with four threads on the core | knc-twin on the linked card kernel with real blocks; `unvalidated_scenario_estimate`; cut blocks unsupported |
| scalar code, card thread against host core | about 12 times slower | S10-03 ticket text |
| team start, mid-wave barrier and join with 240 threads | unknown | no measurement exists (knc-optimize machine table: `openmp_barrier_cost` unknown) |

## 3. Model

Per wave with n integrals:

    T_wave = P + J + k * t_block + (n * s  if sums are serial, else s)
    T_body = waves_per_body * T_wave + O

P preparation (the slowest of n root searches, each on its own thread), J team start + barrier + join, k the
largest number of node blocks any thread executes in that wave (42 n blocks dealt to 240 threads by the build's
own rule), t_block one node block on a card thread whose three siblings are also busy, s one ordered sum, O the
serial time between waves (x86 measurement times 12).

Only the release's total is known on the card, so one term has to be fitted. t_block is fitted to 8.75 ms per
body for three settings of the terms nobody has measured apart:

| Term | node-bound | central | overhead-bound |
| --- | ---: | ---: | ---: |
| P, us (input) | 184 | 250 | 368 |
| s, us (input) | 3.7 | 25 | 39 |
| J, us (assumed) | 0 | 150 | 600 |
| t_block, us (fitted) | 618 | 450 | 144 |
| release: k, mean over waves | 2.2 | 2.2 | 2.2 |
| DF_AHEAD: k, mean over waves | 2.9 | 2.9 | 2.9 |

The twin's inner block (10,149 cycles = 8 us per block with four threads per core) is far below every fitted
t_block. The x86 measurement in section 6 explains most of the gap: 70% of the blocks are cut blocks that cost
ten times an inner block. Scaled by that mix an average block is about 60 us of pure compute on a card thread,
still below the fit, so the overhead-bound column (a large J) is at least as plausible as the node-bound one.
The card `-stats` variants staged by this ticket print the preparation, team and after-team time per wave for
both builds and will decide it.

## 4. The three bounds the ticket asked for (40k-steps counters)

| Card model, ms per body (share of the release) | node-bound | central | overhead-bound |
| --- | ---: | ---: | ---: |
| release (fit) | 8.75 (100%) | 8.75 (100%) | 8.75 (100%) |
| (a) no integral wasted, same waves | 4.67 (53%) | 5.25 (60%) | 6.89 (79%) |
| (b) every wave fills all 60 cores with used integrals (3 blocks per thread) | 2.08 (24%) | 2.14 (24%) | 2.04 (23%) |
| (c) serial part beside the waves (sums and between-wave work off the caller) | 8.37 (96%) | 7.53 (86%) | 6.99 (80%) |
| (a) + (b) + (c) | 1.79 (20%) | 1.55 (18%) | 1.26 (14%) |
| DF_AHEAD, from its x86 counters | 2.84 (32%) | 2.52 (29%) | 2.15 (25%) |
| DF_AHEAD + DF_HOIST (x86 node time x 0.525 applied to t_block) | 1.75 (20%) | 1.73 (20%) | 1.89 (22%) |

Regenerate: `python scripts/model-s13-setup.py 40k-steps` (also `core-small`). These are model values with one
fitted term, not lower bounds in the strict sense; (a) to (c) are what the model gives when the named loss is
removed and nothing else changes. `DF_HOIST` changes the node kernel, so it can go below (a)+(b)+(c).

## 5. Ranking made before coding, and the decision

From the counters and the first fit (the release as fixed cost per wave plus cost per integral), before any
code was written:

1. **Body lookahead (option a)** ranks first because it is the only option that attacks (b): the search of one
   body cannot use more than one or two integrals per wave without speculation, so filling the cores needs work
   from other bodies. The generator dependence looked like a blocker, but the next body's radius depends on the
   current body only through its number of rejection attempts, and that number can be predicted as soon as the
   attempts' integrals and a lower bound of the maximum are known (the search keeps its best point, so the
   running best never exceeds the final maximum). One wave per body is then enough to extend the chain.
2. **Cheaper speculation (option b)**: the release evaluates both branches of a comparison whose outcome is
   already known when the wave is built (4 of 6 integrals per later wave can never be used). Removing that alone
   gives about 20% in the model; with lookahead no branch speculation is needed at all, so it was folded into 1.
3. **Serial work off the critical path (option c)**: 4 to 20% in the model. Done for the ordered sums (inside
   the wave). The between-wave work stays on the caller.
4. **Cache across bodies (option d)**: nothing to reuse. Each body has a fresh radius, so no (velocity, radius)
   pair repeats; the memo of option a reuses values only when a prediction is revised.

Built: option a (with b folded in and the sums of c), as `DF_AHEAD`. Later, on the measured node split of
section 6, `DF_HOIST`. Not built: wave filling and wave trimming policies (section 8).

## 6. Counters before and after (x86, 8 threads)

| Case | Build | Setup s | Evaluated | Used | Unused | Waves | Waves per body | Integrals per wave | Caller seconds after the team (sums) | Seconds between waves |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| core-small | exact scalar | 26.6, 29.0 | | 59,181 | | | | | | |
| core-small | release | 33.0, 37.7 | 154,260 | 59,181 | 61.6% | 21,516 | 5.38 | 7.2 | 0.104 | 0.063 |
| core-small | DF_AHEAD | 14.4, 16.4 | 70,755 | 59,181 | 16.4% | 5,099 | 1.27 | 13.9 | 0.001 | 0.078 |
| core-small | DF_AHEAD + DF_HOIST | 9.8, 10.6 | 70,755 | 59,181 | 16.4% | 5,099 | 1.27 | 13.9 | 0.001 | 0.096 |
| real-steps | exact scalar | 160.2 | | 296,328 | | | | | | |
| real-steps | release | 171.7 | 771,750 | 296,328 | 61.6% | 107,648 | 5.38 | 7.2 | 0.446 | 0.239 |
| real-steps | DF_AHEAD | 77.9 | 354,828 | 296,328 | 16.5% | 25,653 | 1.28 | 13.8 | 0.006 | 0.345 |
| real-steps | DF_AHEAD + DF_HOIST | 41.4 | 354,828 | 296,328 | 16.5% | 25,653 | 1.28 | 13.8 | 0.005 | 0.381 |
| 40k-steps | exact scalar | 312.0 | | 599,259 | | | | | | |
| 40k-steps | release | 365.9 | 1,561,724 | 599,259 | 61.6% | 218,120 | 5.45 | 7.2 | 0.957 | 0.796 |
| 40k-steps | DF_AHEAD | 165.9 | 714,590 | 599,259 | 16.1% | 51,996 | 1.30 | 13.7 | 0.013 | 1.011 |
| 40k-steps | DF_AHEAD + DF_HOIST | 82.1 | 714,590 | 599,259 | 16.1% | 51,996 | 1.30 | 13.7 | 0.010 | 0.880 |

Rows without the generator trace (timing runs). The unused 16% are rejection attempts requested ahead (four
past the last decided one) and work for predictions that were revised. DF_AHEAD waves hold 12 to 16 integrals
in 81% of the cases (40k-steps), against 6 in 79% of the release's waves. Guard replays (whole-velocity exact
replays of the S10-09 kernel) are unchanged: 50 on 40k-steps in all three vector builds.

Policy variants of `DF_AHEAD` on core-small (same source, other compile-time limits):

| Variant | Waves per body | Unused | Setup s |
| --- | ---: | ---: | ---: |
| chain of 1 body (no lookahead) | 11.24 | 12.7% | 33.5 |
| chain of 4 bodies | 2.91 | 14.5% | 20.7 |
| chain of 16 bodies (default) | 1.27 | 16.4% | 14.4, 16.4 |
| attempts 1 ahead | 2.65 | 2.1% | 17.9 |
| attempts 2 ahead | 1.69 | 7.1% | 16.4 |
| attempts 4 ahead (default) | 1.27 | 16.4% | 14.4, 16.4 |
| attempts 8 ahead | 1.14 | 31.6% | 19.0 |

Node time by block kind (core-small, thread seconds summed over 8 threads, 2,971,710 blocks):

| Kernel | inner blocks, 884,522 | cut blocks, 2,087,188 |
| --- | ---: | ---: |
| S10-09 kernel (release and DF_AHEAD) | 3.28 s (3.7 us per block) | 75.56 s (36.2 us per block) |
| DF_HOIST | 3.20 s | 38.21 s (18.3 us per block) |

Cut blocks are the blocks with a sample beyond the dark component's cutoff radius. They are 70% of the blocks
and 96% of the node time. `DF_HOIST` removes the seven of thirteen library results per cut sample that depend on
model constants only.

## 7. Prediction, frozen before any card run

`docs/pilot-study/predictions.json`, id `s13-07-setup-ahead`. Card, 240 threads, 40k-steps:

- release star setup about 350 s (baseline to be re-measured by `release-stats` or `release-timers`);
- `DF_AHEAD`: 100 s (75 to 140);
- `DF_AHEAD` + `DF_HOIST`: 70 s (50 to 105);
- body hash of every variant equal to the x86 exact scalar profile (`tests/references/s13-setup.json`), the
  eight likelihood tags of the timer variants equal to `workunits/40k-steps/reference.txt`, the `hoist-check`
  job reports zero mismatching blocks;
- waves per body 1.30 and 17.9 integrals per body for both new variants (deterministic, same as x86).

The ranges are wider than the three model columns because the columns share one fit and because the x86 node
ratio of `DF_HOIST` (0.525) may differ on the card. The model predicts nothing about power.

Amdahl: star setup is about 97% of the 40k-steps case (350 of 360 s), about 27% of a real 40,000-body task and
about 79% of a real 110,000-body task with the release (ticket figures). At the central prediction the 40k-steps
case goes from about 360 s to about 80 s with both options; a real 40,000-body task loses about 22% of its time.

## 8. What is left, and where to stop

With both options the three model columns split a wave very differently: node blocks 18 to 83%, preparation
16 to 31%, team overhead 0 to 50%; the between-wave serial work is about 0.3 ms per body in all of them.
Candidates, none built:

- Wave filling or trimming to whole blocks per thread (k is 3 for 14 integrals but would also be 3 for 17, or 2
  for 11): under 10% either way in the model and it depends on the unknown J. Decide after the `-stats` runs.
- The remaining cost of a cut block: two incomplete-gamma iterations and pow/exp of the density per sample. No
  exact shortcut found; a recurrence between the two gamma values would change bits.
- Preparation: a scalar x87 root search per integral (184 us on the card). It could overlap the previous wave's
  node work for bodies already in the chain; not modeled, not built.
- The knc-optimize stop rule (under 5% of the whole program) is not reached by any of these on 110,000-body
  tasks, so the next step is the card measurement, not more host work.
