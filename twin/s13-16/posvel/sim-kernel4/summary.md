# knc-twin timing_prediction: OK

- Engine 0.4.0, 2026-11-19T01:38:35Z
- Profile card-7120-measured v0.3.0 (hash 0c733355acdb...)
- Calibration: imported_microbenchmarks_with_compiled_heldout_check. Core timing is inherited from core-x100-measured (measured or derived on this card: S6-03, S8-01, S8-12, S12-31). Predictions were compared with 119 characterization rows (held-out median error 0.9/0.4/1.6% at 1/2/4 threads, ranking 0.989) and with 105 held-out compiled rows from the binaries that ran on the card (S12-31 row loops, HPCG kernels L2-resident and memory-bound, S12-30 sparse products): median error 3.1%, right winner 39 of 39 pairs more than 5% apart. The decision bar's error and ranking criteria are met; its breadth (loops from at least five M4 programs) is not: shapes outside validated_shapes are unvalidated_scenario_estimate. Recording run of the final engine (profile hash 2058f0ec...).
- Input C:\Users\xuzhi\Documents\knc-boinc\.work\S13-16\twin\s13-16\posvel\kernel4.json (sha256 452720e25bf5...)
- Scale: core; representation: normalized-records
- Functional check: not_specified

**predicted 27560 core cycles (42.012 per unit) for 28212 dynamic instructions on 4 context(s); unvalidated_scenario_estimate**

## Result
- result_class: unvalidated_scenario_estimate
- predicted_cycles: 27560
- predicted_cycles_per_unit: 42.0122
- issue_span_cycles: 27560
- unit_of_work: bodies advanced by the unrolled main loop (82 iterations x 2) per context, 166-body slice = 40000 bodies / 240 threads
- unit_count: 656
- dynamic_instructions: 28212
- issue_events: 27556
- core_issue_utilization: 0.9999
- pair_fraction: 0.0465
- kind: timing_prediction_core_cycles
- functional_exactness: exact

| context | dynamic_instructions | issued | pairs | first_issue | last_issue | completion |
|---|---|---|---|---|---|---|
| 0 | 7053 | 7053 | 164 | 0 | 27548 | 27549 |
| 1 | 7053 | 7053 | 164 | 1 | 27552 | 27553 |
| 2 | 7053 | 7053 | 164 | 2 | 27556 | 27557 |
| 3 | 7053 | 7053 | 164 | 3 | 27559 | 27560 |

## Limiting constraints
- constraint=core_issue_slots, detail=issue utilization 1.00: the core issues nearly every cycle
- constraint=not_picked, context_cycles=35070
- constraint=x87_serial, context_cycles=21648
- constraint=spacing, context_cycles=19680
- constraint=resource, context_cycles=2657

## Assumptions
- fixed_level memory scenario: access levels are asserted by the scenario, so software prefetches change no access level and only cost issue slots
- front end: instruction bytes come from the listing; each two-cycle prefix (66, 67, lock, segment, rep: R02 p.56) delays that instruction's issue to 2 cycles per prefix after the previous issue of its context, which the 2-cycle same-context spacing hides for one prefix (S12-31 padding rows); an instruction with such a prefix does not pair (assumed)
- front end: crossing a 16-byte or 64-byte boundary and the loop-head offset cost nothing (S12-31 mis_4..mis_60 within 0.45 ns per row)
- instruction cache: code is assumed resident in the L1 instruction cache (steady-state hot region)
- a taken forward branch, call or return costs the core 1 issue cycle(s) for the prefetch-buffer refill (R02 ch.4; S8-01 C10 fixed-direction row at four threads); loop back-edges pay nothing (S8-01 C9 at two threads); hidden at one thread by the same-context spacing
- register results are available to any context's dependent instruction exactly latency cycles after issue; no bypass penalties beyond the measured latencies
- x87 instructions issue on U only (register-file diagram, R01) and alone (S12-31); a memory-operand x87 load or arithmetic instruction holds its context until its result is complete; x87 stores retire like scalar stores

## Parameters consulted
| parameter | value | status | unit |
|---|---|---|---|
| core.contexts | 4 | documented | hardware threads per core |
| core.min_issue_gap_same_context | 2 | documented | cycles between two issue events of one context |
| frontend.slow_prefix_decode_cycles | 2 | documented | decode cycles per prefix |
| frontend.taken_branch_core_bubble_cycles | 1 | derived | core issue cycles lost after a taken branch |
| l1.accesses_per_cycle | 1 | documented | L1 data accesses per core cycle (loads and stores, not prefetches) |
| l1.demand_load_miss_stalls_context | True | documented | boolean |
| l1.outstanding_demand_misses_per_core | 8 | documented | cache lines |
| latency.agi_cycles | 3 | measured | cycles |
| latency.branch_taken_bubble | 0 | derived | cycles |
| latency.scalar_alu | 1 | documented | cycles |
| latency.scalar_load_l1 | 3 | measured | cycles |
| latency.store_to_load_same_line | 7 | derived | cycles after a store issues before a load of the same line sees the data |
| latency.x87_add | 3 | measured | cycles |
| latency.x87_load | 3 | derived | cycles from issue until the loaded value is on the x87 stack |
| latency.x87_mem_operand_load | 1 | derived | cycles for the memory operand of an x87 arithmetic instruction before the operation starts |
| latency.x87_move | 3 | assumed | cycles |
| latency.x87_mul | 3 | measured | cycles |
| occupancy.vprefetch_l2_core_cycles | 2 | measured | core cycles between vprefetch1 issues |
| occupancy.x87_mul | 2 | measured | core cycles |
| pairing.dependent_pairs_allowed | [['cmp', 'jcc'], ['test', 'jcc']] | documented | U/V pairs allowed despite a flag dependency |
| pairing.encoding_rules | {'max_bytes': 8, 'no_displacement_and_immediate': True, 'no_vex_mvex_with_disp32': True} | documented | rules |
| pairing.load_store_pair | True | derived | boolean |
| pairing.v_eligible_classes | ['scalar_alu', 'scalar_rmw', 'scalar_load', 'scalar_store', 'branch', 'mask_op', 'vector_store', 'vector_packstore', 'prefetch_l1', 'prefetch_l2'] | documented | instruction classes that may issue on the V pipe |
| pairing.v_nop_pairs | False | measured | boolean |
| pairing.x87_pairs_with_scalar | False | measured | boolean |
| store.load_after_store_interlock_cycles | 4 | derived | cycles after a store before the same context may issue a load |
| x87.mem_operand_serializes | True | derived | boolean |

Invocation: `C:/Users/xuzhi/.claude/skills/knc-twin/scripts/knc_twin.py simulate twin/s13-16/posvel/kernel4.json --profile card-7120-measured --out twin/s13-16/posvel/sim-kernel4 --force`
Artifacts: C:\Users\xuzhi\Documents\knc-boinc\.work\S13-16\twin\s13-16\posvel\sim-kernel4
Python execution time: 1.944 s (not KNC time)
