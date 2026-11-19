# knc-twin comparison: OK

- Engine 0.4.0, 2026-11-19T01:38:52Z
- Input None (sha256 ...)
- Functional check: not_run

**predicted_cycles_per_unit: baseline 42.0122, candidate 29.0076 (ratio 0.6905); same engine, profile and scenario**

## Result
- result_class: {'baseline': 'unvalidated_scenario_estimate', 'candidate': 'unvalidated_scenario_estimate', 'note': 'a ranking between two unvalidated estimates is itself unvalidated; see the held-out ranking reliability in references/validation.md'}
- baseline_status: ok
- candidate_status: ok
- compatible: True

| metric | baseline | candidate | delta | ratio_candidate_over_baseline |
|---|---|---|---|---|
| predicted_cycles | 27560 | 19029 | -8531 | 0.690457 |
| predicted_cycles_per_unit | 42.0122 | 29.0076 | -13.0046 | 0.690457 |
| issue_span_cycles | 27560 | 19029 | -8531 | 0.690457 |
| dynamic_instructions | 28212 | 19684 | -8528 | 0.697717 |
| issue_events | 27556 | 19028 | -8528 | 0.690521 |
| core_issue_utilization | 0.9999 | 0.9999 | 0 | 1 |
| pair_fraction | 0.0465 | 0.0667 | 0.0202 | 1.43441 |

## Assumptions
- baseline functional check: not_specified (its timing stands without a verified result)
- candidate functional check: not_specified (its timing stands without a verified result)

Invocation: `C:/Users/xuzhi/.claude/skills/knc-twin/scripts/knc_twin.py compare twin/s13-16/posvel/sim-kernel4/result.json twin/s13-16/posvel/sim-kernel4-nopf/result.json --out twin/s13-16/posvel/compare-nopf --force`
Artifacts: C:\Users\xuzhi\Documents\knc-boinc\.work\S13-16\twin\s13-16\posvel\compare-nopf
Python execution time: 0.012 s (not KNC time)
