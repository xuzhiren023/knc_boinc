# knc-boinc plan

Lead: Claude (plans, writes tickets, reviews, merges to `main`, runs the card; pushes to origin only at the owner's
request). Engineers: Codex sessions started
by `tools/codex_run.sh`, one per ticket. Owner: decides scope, card time and anything sent to a BOINC project.
Started 2026-11-15 (EST) on the owner's laptop; on the workstation (BluePower) since 2026-11-18.

## Goal

One MilkyWay@home N-body workunit runs on the KNC card as a single BOINC task using all 240 threads, started by the
BOINC client on the owner's Windows host (laptop until 2026-11-17, workstation since), with suspend/resume/quit working and a screensaver showing the simulation.

## Done when (project acceptance)

1. The card build of `milkyway_nbody` and the x86 build produce the same result on the same workunit, within a tolerance
   stated and justified before the comparison (Sprint 1).
2. The knc-twin skill's `functional` check of the compiled force-loop kernel matches the host reference, and its
   `simulate`/`bounds` give a per-core prediction the card run can be held to (Sprint 1, before card time).
3. `knc_wrapper.exe` runs the workunit end to end on the card from the laptop: inputs staged, progress reported,
   suspend/resume/abort forwarded to the card process, checkpoint and restart, outputs returned (Sprint 2, 4).
4. `knc_nbody_graphics.exe` shows live particles from the card in a window and full screen (Sprint 3).
5. `docs/TRY-IT.md` takes the owner from a clean laptop to a running task, step by step (Sprint 4).

Results go to the MilkyWay@home server only through the owner's BOINC client, which the owner starts and stops. The
original rule here was "nothing is returned by us"; since Sprint 7 the owner's goal is a validated real result, and
one was reported on 2026-11-17 (validation pending). Open owner decision (2026-11-18): which release profile may
return results before S13-02's evidence exists.

State of the acceptance points, 2026-11-18: 1 met on the card for 1.96 including real workunit 117676 (receipts on
the laptop); 2 partly (functional checks tracked, predictions not scored); 3 met once on the laptop with a wrapper
swap mid-task, not yet with the current wrapper or on the workstation; 4 proven against a fake card only; 5 guide
rewritten for the installer, never followed word for word. Sprint 13 closes 3, 4 and 5.

## Architecture and decisions

| # | Decision | Why |
|---|---|---|
| D1 | Card app = standard upstream `milkyway_nbody` **1.96**, tag `nbody_1.96`, commit `1e640779f1cabf88aaa49e4db569cfe7e09016c4`, built **without** BOINC (standalone), OpenMP, no OpenCL, `-O2 -march=knc -fopenmp` with GCC-KNC; shared runtimes in `lib/` beside `bin/` (RPATH `$ORIGIN/../lib`). | BOINC lives on the host; the card app only computes. -O2 is GCC-KNC's safe default (open -O3 ICEs). |
| D2 | No CMake on the laptop: a hand-written Makefile plus a checked-in config header replaces upstream's CMake for both builds. | Only compilers present: GCC-KNC (k1om) and Cygwin g++ (x86). |
| D3 | x86 reference = same sources built with Cygwin g++ (SSE2 double). | Same code, other ISA: the comparison isolates the compiler and FP model. |
| D4 | Host wrapper = Windows exe built with Cygwin g++ and the BOINC API library. Sprint 2 starts with a spike on whether the BOINC API built this way uses the Win32 shared-memory protocol the Windows client expects. If not, the fallback is a portable MinGW-w64 toolchain, which needs the owner's OK to download. | No MinGW or MSVC on the laptop. |
| D5 | Transport = Windows OpenSSH (`ssh`, `scp`) with the owner's card key from a config file; remote run dir per task under `/tmp/knc-boinc/` (the installer writes `/tmp/claude/claude-knc-boinc`: one base to be settled in S13-04); remote PID file; suspend/resume/abort = `kill -STOP/-CONT/-KILL` over ssh. | The stock BOINC wrapper would suspend only the local ssh process. |
| D6 | Progress, checkpoint and snapshot files written by a small patch to the card app; the wrapper polls them (default every 10 s) and relays progress to BOINC. | Standalone build has no BOINC API on the card. |
| D7 | Screensaver = our own `knc_nbody_graphics.exe` (Win32 + legacy OpenGL, Cygwin build) reading BOINC graphics shared memory that the wrapper fills from card snapshots. | The 2012 MilkyWay viewer needs GLFW and OpenGL 3.2, neither available here, and was unstable. |
| D8 | Pre-card validation uses the knc-twin skill (owner 2026-11-15): `functional` on the compiled force kernel with recorded inputs and host-reference outputs, `simulate`/`bounds` for a per-core prediction. The real card gives the final whole-program result. | The twin covers functions and loops, not whole programs; the card is shared and often busy. |
| D9 | Card runs: the lead, through our own `tools/card_run` (project `knc-boinc`, S9-02/S10-04/S10-08) in turns booked on the shared ledger; the wrapper books its own turn for a BOINC task (S11-03); never during another project's timed job, never while the DMA latch exists. Timing runs allowed inside our turn since Sprint 8. | Shared card rules; owner 2026-11-17: knc-boinc books its own windows. |
| D10 | Release build = `config/release.env` (-O2, tree variant 4, derivative reuse, parallel quadrature, static integrator, force chunk 4, S10-10 batched 8-lane star setup with libknc_vmath exp/pow, exact scalar log/atan and a guard margin). Its exactness is measured, not proven; an exact scalar profile is added in S13-02 and the owner chooses which one returns results. | Owner 2026-11-17 adopted the batched build (-23% on full 117676). |

## Sprints (one-week cadence compressed: each sprint = plan, build, review, demo, retro note)

| Sprint | Goal | Tickets |
|---|---|---|
| 1 | N-body runs on the card and matches x86 | S1-01 sources, x86 build, sample workunit, compare tool; S1-02 card build and card-run package; S1-03 knc-twin kernel check |
| 2 | One task from the host | S2-01 BOINC API spike (D4); S2-02 `knc_wrapper` with a fake-card test mode; S2-03 `app_info.xml` and package layout |
| 3 | Screensaver | S3-01 card snapshots and wrapper relay to graphics shared memory; S3-02 `knc_nbody_graphics` |
| 4 | End to end and guide | S4-01 lead end-to-end card run (standalone BOINC API mode) and x86 comparison; S4-02 TRY-IT guide |
| 5 | Speed on the card, twin first (owner 2026-11-16: card busy, use knc-twin) | S5-01 twin ranking of gravity compile flags; S5-02 KNC OpenMP chunk size (results unchanged) |
| 6 | Vector gravity, bit-exact (owner 2026-11-16) | S6-01 one body per vector lane tree walk, twin first |
| 7 | First validated MilkyWay@home result from the card (owner 2026-11-16) | S7-01 re-pin to N-body 1.96 (the server's standard app); S7-02 real task contract and stock-app comparison (after the owner captures a task); card A/B; long card window for the real task |
| 8 | Card beats x86, results bit-identical (owner 2026-11-17) | S8-01 phase timers; S8-02 parallel tree (5x slower on card); S8-03 parallel quadrature (card 2.4x stock on core-small); S8-05 guarded fast DF; S8-07 pool tree (best: large 23.7 s); S8-08 walk layout (negative); S8-09 integration; S8-10 stopped (laptop) |
| 9 | Card beats x86 on the CPU algorithm, bit-identical (owner 2026-11-17) | Done: S9-01 PGO (-4% setup) and thread settings (libgomp defaults hold); S9-02 own card_run/turn rows; S9-04 balanced tree; S9-05 derivative reuse (core-small 62 -> 47.6 s); S9-06 parallel exact partition: large 30.9 -> 15.9 s, beats best x86 18.0 s. Vector integrand rejected (81% replays) |
| 10 | Faster card on both workunit types, one release build (owner 2026-11-17) | Goal: full 117676 and the real-task cases (core-small, real-steps) faster on the card than the best x86 build, bit-identical; `large` is a correctness case only. Done: S10-01 combined release; S10-02 force walk (no gain; 75% of the large force phase is the external potential); S10-03 generator pipeline (-9%); S10-04 own card_run state; S10-05 exact specialization (no card gain); S10-06 real-task benchmark set (x86 references never measured); S10-07 walk order and huge pages (negative / noise); S10-08 TCP upload; S10-09 8-lane star setup (slower alone); S10-10 batched vector star setup: full 117676 1,673 -> 1,294 s. Open: S10-11 affinity in the wrapper launch (not implemented; gated on the S13-04 A/B). The goal against x86 is not established: no x86 baseline exists for the real-task cases |
| 11 | BOINC integration and first real task (owner 2026-11-17) | Done: S11-01 graphics through BOINC Manager's Show graphics and the screensaver (fake-client test); S11-02 double-click installer; S11-03 wrapper setup progress, 120 s card checkpoint interval, automatic card booking (offline tests only); S11-04 installer adopts an existing install. First real task 117676 reported 2026-11-17 (pre-S11-03 wrapper). Carried into Sprint 13: S11-05 portability; card proof of S11-03; owner end-to-end check |
| 12 | Stretch and study (owner 2026-11-17); postponed behind Sprint 13 | S12-01 vectorize the per-star Milky Way potential across 8 stars (backlog; first measure the potential's share of the force phase on real-steps); S12-02 exact vector log/atan (blocked on the GCC-KNC M6 library, deferred by the owner); GCC-KNC S14-44 flag set (delivered: no-go); pilot-study report. "Full 117676 measured on the card" is done; "2x best x86 on large" is dropped (large is not a speed case) |
| 13 | Workstation bring-up (lead proposal 2026-11-18, owner said to write it): one real task runs unattended from the workstation with a result we can defend; no speed work | Step zero (owner, GCC-KNC lead, lead): one shared ledger, card reachable with the known host key. S13-01 rebuild here, Codex path, records (lead); S13-02 exactness evidence and an exact release profile; S13-03 wrapper: no computation error, no endless retry; S11-05 portability; S13-04 card proof: smoke, transfer times, affinity A/B, phase split, fault drills (lead); S13-06 checkpoints that reach the host, quit during star setup (after S13-04's transfer time); S13-05 unattended real task through the installer (owner and lead) |
| 14 | Next (order, not yet ticketed) | x86 baselines on the workstation with an x86 option set of its own; generator profile of the batch build; star-setup parallelism (setup is the largest share of a real task); S12-01; licence and notice files in the package; patch series file and correctness-only series; test tiers and a pre-merge check; pilot-study report |

Each ticket: acceptance written before work, red-then-green where a test can fail first, engineer report in the ticket,
lead review against the acceptance (tests read, doubtful steps rerun), merge, sprint review note in `docs/sprints/`.

## Risks

- N-body is chaotic: card and x86 results may drift apart on long runs. Sprint 1 measures drift against run length
  and sets the tolerance from MilkyWay's own validator rule, not from our result.
- BOINC API under Cygwin (D4) may not interoperate with the Windows client: the spike decides early.
- Card availability: card steps wait for free turns; knc-twin covers the kernel meanwhile.
- MilkyWay's real workunits carry parameters chosen by the server; the guide's offline check uses a sample workunit from
  the upstream test suite.
