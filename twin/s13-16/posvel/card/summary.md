# knc-twin analytical_scenario_estimate: OK

- Engine 0.4.0, 2026-11-19T01:39:01Z
- Profile card-7120-measured v0.3.0 (hash 0c733355acdb...)
- Calibration: imported_microbenchmarks_with_compiled_heldout_check. Core timing is inherited from core-x100-measured (measured or derived on this card: S6-03, S8-01, S8-12, S12-31). Predictions were compared with 119 characterization rows (held-out median error 0.9/0.4/1.6% at 1/2/4 threads, ranking 0.989) and with 105 held-out compiled rows from the binaries that ran on the card (S12-31 row loops, HPCG kernels L2-resident and memory-bound, S12-30 sparse products): median error 3.1%, right winner 39 of 39 pairs more than 5% apart. The decision bar's error and ranking criteria are met; its breadth (loops from at least five M4 programs) is not: shapes outside validated_shapes are unvalidated_scenario_estimate. Recording run of the final engine (profile hash 2058f0ec...).
- Input C:\Users\xuzhi\Documents\knc-boinc\.work\S13-16\twin\s13-16\posvel\card-params.json (sha256 8af4601be1b7...)
- Scale: card; representation: None
- Functional check: not_run

**card analytical scenario estimate (1 scenario(s)); not a cycle simulation; unvalidated_scenario_estimate**

## Result
- result_class: {'total': 'unvalidated_scenario_estimate', 'memory_term': 'conditional_bound given the stated sustained bandwidth (a byte-count over a measured or declared rate)', 'note': 'no pair/card prediction has been compared with a native run'}
- kind: card_analytical_scenario

| bandwidth_gbs | compute_seconds | memory_seconds | barrier_seconds | imbalance_factor | total_seconds | binding | achieved_bandwidth_gbs_if_total |
|---|---|---|---|---|---|---|---|
| 179.4 | 2.26237e-05 | 2.85396e-05 | 2.75e-05 | 1 | 5.60396e-05 | memory | 91.364 |

## Assumptions
- card scale is an analytical scenario, not a simulation: T = max(compute, memory) x imbalance + barriers
- compute term: per-core cycles per unit (from a core-scale result or given) x units / cores / clock; perfect static division of units over cores
- memory term: bytes per unit x units / sustained bandwidth of the named traffic type; bandwidth is treated as a flat ceiling independent of access pattern and core count
- barrier cost: measured or literature all-core barrier time per barrier; no other synchronization
- no modeling of ring contention, tag-directory placement, TLB, page size, frequency or thermal effects
- cores = profile card.usable_cores (60)

## Parameters consulted
| parameter | value | status | unit |
|---|---|---|---|
| card.barrier_ns | {'tree': 6000, 'counter': 27500} | measured | ns per 240-thread barrier |
| card.clock_hz | 1238000000 | measured | Hz |
| card.sustained_bandwidth_gbs | {'read_only': 186.1, 'read_modify_write': 179.4, 'write_normal': 82.4, 'write_ngo': 169.7} | measured | GB/s of useful bytes by traffic type, whole card, best measured configuration |
| card.usable_cores | 60 | measured | cores |

Invocation: `C:/Users/xuzhi/.claude/skills/knc-twin/scripts/knc_twin.py bounds --scale card --params twin/s13-16/posvel/card-params.json --out twin/s13-16/posvel/card --force`
Artifacts: C:\Users\xuzhi\Documents\knc-boinc\.work\S13-16\twin\s13-16\posvel\card
Python execution time: 0.005 s (not KNC time)
