# Status

Lead-maintained. Last update: 2026-11-18 EST (workstation). Evidence marks: PROVEN = can be re-checked from this
checkout; CLAIMED = recorded by the lead, receipts in gitignored `runs/` or `.work/` on the laptop.

## Now

- Host: the project runs on the workstation (hostname BluePower, 48 logical CPUs) since 2026-11-18. The checkout
  carries the laptop's `.git` (all `ticket/*` branches) but no `third_party/`, `build/`, `dist/`, `runs/`, `.work/`.
  Built here 2026-11-18: release package and installer (`dist/`, check_package PASS); wrapper, packaging and
  installer tests pass; 44 of 87 unit tests fail for missing laptop evidence (S13-01 report).
- HOLD: no real BOINC task on this machine until the shared ledger exists and the S13-04 card smoke has passed. Do not
  install the laptop-built package here.
- Blocking, owner: shared ledger `Documents/card-coordination/jobs.jsonl` is missing (wrapper, our card_run and
  GCC-KNC's card config all point at it); card reachability and host key from this machine not checked; OK to run
  `scripts/fetch.sh`; engineer core cap for 48 threads; which release profile may return results (S13-02).
- Sprint 13 "workstation bring-up" is the current sprint (docs/PLAN.md). Sprint 12 stretch items wait behind it.

| Sprint | State |
|---|---|
| 1 | Done. Card matches x86 bit for bit (1.97 pin at the time; redone on 1.96 in Sprint 7). docs/sprints/sprint-1.md |
| 2 | Done. S2-01..S2-04 merged: BOINC API under Cygwin, knc_wrapper with fake card, package layout |
| 3 | Done. S3-01, S3-02 merged: card snapshots, knc_nbody_graphics (offline demo snapshots) |
| 4 | Scripts and guide merged (S4-01..S4-03). TRY-IT never followed word for word (S13-05) |
| 5 | Done. S5-01 twin flag ranking (no winner); S5-02 force chunk 4 |
| 6 | Done. S6-03 vector gravity walk, bit-identical, ~2% on the card: off in the release |
| 7 | Done. Re-pin to 1.96 (S7-01); real task contract, stock comparison on 117676 (S7-02) |
| 8 | Closed. Merged: S8-01, S8-03, S8-06, S8-09 (carries S8-07 pool tree, S8-08 walk layout). Negative or stopped: S8-02 (5x slower), S8-04 (twin unsupported), S8-05 (superseded), S8-10 (stopped by the owner). Reports of S8-05/07/08 live only on unmerged local branches |
| 9 | Closed. S9-01 PGO (-4% setup), S9-02 own card_run, S9-04/S9-06 tree (large 30.9 -> 15.9 s), S9-05 derivative reuse. S9-03 blocked (twin `--block`), unmerged |
| 10 | Closed except S10-11. S10-01..S10-10 merged; release = S10-10 batched vector star setup. S10-06 x86 references never measured. S10-11 (affinity) not implemented, gated on the S13-04 A/B |
| 11 | Open. S11-01..S11-04 merged (graphics via BOINC, installer, setup progress / 120 s checkpoint / booking, adoption). S11-03 has offline proof only. S11-05 not started. Owner end-to-end check not done |
| 12 | Postponed behind Sprint 13. S12-01 backlog; S12-02 blocked on GCC-KNC M6, deferred by the owner |
| 13 | Tickets written 2026-11-18: S13-01..S13-06, plus S11-05 and S10-11 carried over |

## Proven

- PROVEN (tracked): pins MilkyWay N-body 1.96 `1e640779`, BOINC 8.2.8; x86 references for 1.96 in
  `tests/references/nbody-1.96.json` (small -448.32648945358238, large -4980.4452402155885); knc-twin evidence under
  `twin/`; knc-twin 0.4.0 matches x86 bits on the fildl repro and all 16 crlibm log_rn cases.
- CLAIMED (laptop receipts): card (7120, 240 threads) likelihoods bit-identical to x86 on small, medium, large,
  core-small, real-steps and the full real workunit 117676 (-92.418153851030638, all 8 tags equal to the stock 1.96
  app).
- CLAIMED: full 117676 on the card 1,294 s with the current release (2026-11-17, includes staging); 1,673 s and
  1,678 s with the previous release; stock 1.96 on the laptop 5,859 s (12 threads, contended).
- CLAIMED: first real MilkyWay task computed on the card through BOINC Manager and our wrapper, 2026-11-17
  22:11-22:33Z, reported with exit status 0. It ran on the wrapper before S11-03 and needed a wrapper swap (scp -T)
  to fetch the result.
- PROVEN (owner's screenshot of the project results page, 2026-11-18): that task, `..._117676_0`, is "Completed and
  validated", credit 177.68 (sent row 17 Nov 22:58:23 UTC, run time 34.82 s = last wrapper session only, CPU 0.17 s).
  The server accepted a result from the release build (S10-10 batched vector setup). One workunit; it does not
  replace S13-02.
- CLAIMED: knc_wrapper passes finish, suspend/resume, quit/checkpoint/restart, abort, card-unreachable, setup
  progress and booking scenarios against a fake card through real BOINC Win32 IPC (16 scenarios, S11-03).

## Not proven yet

- On the workstation: the installer on the live BOINC, card login (host key changed), a card run.
- The wrapper on main (S11-03) against a real card and a real ledger: zero runs.
- Card beats the best x86 build on real-task cases. docs/benchmarks.md x86 rows are "Pending"; the only laptop
  figures (4 threads, exact build) are faster than the card on core-small (28.4 vs 41.5 s) and real-steps (154.6 vs
  181.9 s). All x86 baselines must be re-measured on this host, with an x86 option set of its own
  (`scripts/run-real-benchmarks.sh` builds x86 from the card's release.env).
- Exactness of the release beyond one workunit family: `config/release.env` says "measured, not proven" (S13-02).
- Unattended running: card app death gives a computation error; a lost card directory or a missing ledger gives an
  endless 60 s temporary-exit loop (S13-03); the 120 s card checkpoint reaches the host only on quit, and star setup
  has no checkpoint (S13-06).
- Suspend/resume and checkpoint/restart on the real card; live card graphics on the real client; TRY-IT followed
  word for word (S13-04, S13-05).
- Phase split of the 1,294 s run (only the 1,673 s run has one: setup 1,319 s, force 292 s, tree 40.7 s).
- Whether compact affinity matters through the wrapper launch (S10-11's figures equal the S10-09 unbatched run).

## Open, unscheduled

- Owner's 2026-11-16 goal (time-to-solution of a 1-2 TFLOPS GPU): no GPU reference time or Model table was ever
  recorded. Restate or withdraw.
- Laptop-only evidence: `runs/`, `.work/`, `.codex-logs/`, `build/s8..s10`; unmerged branches ticket/S8-05, S8-07,
  S8-08, S9-03 exist only on local disks (origin has main only).
- Filings: compiler items from S10-02, S10-09, S10-10 to GCC-KNC; knc-twin gaps (list in the lead notes) to the twin
  lead; rerun of the 128-body chunk scaling and six gravity bodies on twin T1-06.
- Package ships GPL/LGPL binaries (card app, GCC runtimes, Cygwin DLLs, libknc_vmath) with no licence or notice
  files; SOURCES.md does not list them. Needed before the installer goes to anyone else.
- Patch order uses z-prefixes; the setup-progress patch is classed Instrumentation and applied after Performance
  patches, so a correctness-only baseline cannot carry it.
- Pilot-study report not written (ledger frozen at Sprint 8, 14 predictions unscored); sprint notes 4-11 missing.

## Lead notes

- 2026-11-18 ~02:00 EST, owner (going to bed): all work by Codex engineers, proper model and effort, fast mode; goals:
  finish N-body optimization, and a MilkyWay task uses the card automatically with no command line.
  Dispatcher fixed for this host (npm Codex, `TIER=priority`, `SLOT=0|1|2`, 14 logical CPUs each); AGENTS.md host
  rule raised to 14 CPUs / `make -j8`. Sources fetched (pins verified). Dispatched 01:56 EST: S13-01 (build and
  tests, medium), S13-03 (wrapper faults, high), S13-02 (exactness, high), all gpt-6.1-sol, priority tier.
- 2026-11-18 ENGINEERS BLOCKED (Codex 0.170 sandbox on this host). All three sessions ended in seconds with no
  change: every shell command "rejected: blocked by policy" (sandbox backend disabled; the `projects...trust_level`
  flag is ignored by this version). With GCC-KNC's fix (`-c windows.sandbox="unelevated"`, their commit 806c00c6)
  commands start, but no Cygwin or MSYS program runs under the restricted token: Git Bash, the toolchain's bash,
  make and g++ all die with "CreateFileMapping ... Win32 error 5", and a fresh Cygwin copy with "couldn't create
  signal pipe, Win32 error 5". Our whole build is bash + Cygwin g++ + the Cygwin-hosted k1om compiler, so a sandboxed
  engineer cannot build or test here. The lead did not run engineers with `--sandbox danger-full-access` (no
  sandbox, `approval_policy=never`): that is the owner's decision. Way out, owner: (a) one-time admin setup of
  Codex's elevated Windows sandbox (the laptop had it; a `codex-windows-sandbox-service` from the Store app is
  running here, and a UAC prompt, `consent.exe`, was open at 02:10 EST, possibly from the lead's one probe of
  `windows.sandbox="elevated"`), then add that key to `tools/codex_run.sh`; or (b) allow unsandboxed engineers in
  their worktrees; or (c) Claude engineers for these tickets. GCC-KNC's engineers on this host will hit the same
  Cygwin failure. Worktrees `.work/S13-01..03` exist, empty; tickets S13-02, S13-03, S13-06, S13-07, S12-01, S11-05
  are ready to dispatch: `MODEL=gpt-6.1-sol EFFORT=high TIER=priority SLOT=n bash tools/codex_run.sh <ID>`.
- 2026-11-18 8:45 PM ET S13-07 CARD-PROVEN, LESSONS FILED AT GCC-KNC: star setup 364.7 -> 67.6 s on 40k-steps (DF_AHEAD +
  DF_HOIST, card, bodies/likelihoods exact). GCC-KNC placed the lessons: hoisting across files -> S14-07 (LTO without
  the linker plugin, IPA pure/const through lazy init); opaque libknc_vmath lane ABI -> S15-05 (declare simd on KNC,
  const by-value math entries); strided 56-byte record loads -> new S15-13; scalar double off x87 -> S14-44 evidence
  to reopen. OPEN for the owner: the knc-twin gap (`__knc_vmath_core_pow_8` not convertible, so the twin cannot time
  the dominant setup block) belongs in the knc-twin repository, which both leads may only read.
- 2026-11-18 5:25 PM ET FINAL INSTALLER READY: `dist/knc-boinc-installer-fast/` (owner to run). Card binary sha256 5b85d7ac...
  (gcc-knc-16.2.0-4 -O3, packet walk, tree 5; code identical to the S13-14 card-validated binary), wrapper 6f03a938...
  (S13-03 fault handling, S13-06 host checkpoints, S13-09 progress bar). Card smoke through the wrapper PASS at
  5:07 and 5:25 PM ET (core-small likelihood exact, turn closed, remote cleaned; progress file: setup 32.3 s, steps
  10.6 s). Packaging and installer tests pass. Projected 40k task about 57 min (87.7 this morning), not yet measured
  on a real task.
- 2026-11-18 3:50 PM ET OWNER: Codex quota used up; future engineer tickets run as Claude Code subagents (Agent tool, opus for
  deep tickets, sonnet for medium), same worktree and AGENTS.md rules. `tools/codex_run.sh` stays for when Codex returns.
- 2026-11-18 3:15 PM ET SPEED WORK ON THE 40k BASELINE (card, `workunits/40k-steps`, 128 steps, 240 threads, all eight
  likelihoods exact in every run): step phase 13.55 s (release) -> 10.73 s packet walk (S13-11, owner "New walk is
  go": in release.env) -> 9.17 s + TREE_VARIANT=5 (S13-12, merged off, owner to decide); refreshed GCC-KNC prefix
  gcc-knc-16.2.0-4 at -O3: force -19.4%, step phase -11.7%, setup -3.2% (S13-13, not shipped; S13-14 validates).
  New release package (walk + S13-03 wrapper) sha256 95a4fa22...: core-small card smoke through the wrapper PASS
  (2:58 PM ET); installer `dist/knc-boinc-installer-walk/` ready for the owner. Lead error found and fixed: merged
  patches had not been applied to main's `third_party` (fetch.sh cannot apply overlapping patches forward); the
  earlier "release binary unchanged" checks after S12-01/S13-02/S13-10/S13-11 were vacuous. Owner: MilkyWay before
  PhiWeather's Fairborn run; no push.
- 2026-11-18 10:30 FIRST TASK THROUGH THE INSTALLED PACKAGE (S13-05): `..._core_fitting_40k_bodies__data__1_
  1794499202_153768_2`, resumed by the owner 13:57Z, queued 5.5 min behind a GCC-KNC job, on the card 14:02:49Z to
  15:30:30Z (87.7 min: about 16 min star setup, about 71 min steps at 1.41%/min), ledger turn
  `claude-turn-knc-boinc-20261118T135716131325Z` closed success, BOINC elapsed 5,599 s. Not yet seen: report to the
  server and validation. Card step phase at 159 W, 60 cores 100% (owner's monitor). OWNER DECISION: this 40k task is
  the card baseline; no per-type x86 measuring (S13-09). Consequences: the step phase is about 80% of the baseline
  (force/tree before star setup; S13-07 moved down); the wrapper's 75/25 progress split showed 90% for an hour.
  It blocked PhiWeather for an hour (their 14:23Z launch was refused; lead's run-time guess was 4x too low).
- 2026-11-18 08:53 OWNER INSTALLED the package into the live BOINC (`dist/knc-boinc-installer`, log
  `KNC-Install-20261118-085304-...log`, full backup under `backups/`). Read-only check by the lead: installed
  `milkyway_nbody.mic` and `knc_wrapper.exe` hashes equal the smoke-tested ones; cfg uses remote_base
  `/tmp/claude/claude-knc-boinc`, booking on by default. Seven tasks suspended by the owner at 08:28, work fetch
  suspended; no task has run through the installed wrapper yet. Unknown: what the wrapper does with slot 0's
  half-done stock-x86 task `..._160988_0` (14.9 MB x86 checkpoint in the slot).
- 2026-11-18 08:50 CARD SMOKE PASS (S13-04 step 1): core-small through the S11-03 wrapper and the release package
  built here, real ssh/scp and real ledger: likelihood -2357.216400957532642 (expected), turn
  `claude-turn-knc-boinc-20261118T134922907416Z` 52 s, remote cleaned, turn closed. First run of the wrapper on main
  against a real card. Receipt: `docs/receipts/2026-11-18-s13-04-smoke.md`. Steps 2-5 open.
- 2026-11-18 08:50 CARD REACHABLE (supersedes the next note): the owner re-imaged the card with MPSS 3.8.6 and
  installed our login key; GCC-KNC's lead keeps `gcc_knc/.work/_state/card/known_hosts` current (fingerprint now
  `SHA256:S2k57LbJpG7xUzwbr0skhb/APXR3BozbKcwFPYv3SxE`, checked by keyscan). The ledger exists
  (`Documents/card-coordination/jobs.jsonl`). `python tools/card_run --transfer ssh --threads 4 build/tmp/hello/hello.mic`
  printed "hello from mic", exit 0, job `claude-cd3f1245...`; ssh upload 3.3 MiB/s on a 3.3 MB file. No DMA helpers on
  this host. NEW RISK for unattended running: under 3.8.6 the card's host key changes on every card boot (GCC-KNC saw
  it twice), so a known_hosts pinned at install time breaks the wrapper after each boot: needs a fix (persistent
  host keys in the MPSS image, or a verified refresh). GCC-KNC libs are not on the card; each job ships its own.
  Queue today per GCC-KNC's lead: a GCC-KNC window, then two 1-hour exclusive PhiWeather slots.
- 2026-11-18 CARD BLOCKED: 192.168.1.100 answers ping, but ssh with the copied known_hosts
  (`gcc_knc/.work/_state/card/known_hosts`) fails: "REMOTE HOST IDENTIFICATION HAS CHANGED", new ED25519 fingerprint
  `SHA256:K5C5dPgvIMk6HiJTjxM0Pb2BkgYv6zp7pkQyn5Aj6so` (MPSS on the workstation re-created the card image, most
  likely). The lead does not accept a changed host key and does not write to gcc_knc: the owner (or the GCC-KNC lead)
  confirms the key and replaces the known_hosts line; whether root's authorized_keys survived is unknown. The shared
  ledger is still missing. No card job, smoke or A/B until both are fixed; every card number tonight is host-only.

- 2026-11-18 workstation, repository evaluation (read-only, no card contact). Findings are in the sections above.
  Sprint 13 tickets written (S13-01..S13-06); lead notes added to S10-11 (never implemented: b780cef is the ticket
  only) and S11-05 (not started; ~78 code files in scope). GCC-KNC already works on this machine (its commits
  59136aa5 Codex lookup, 0b51de04 no user paths): reuse both. Notes below this line were written on the laptop;
  their sections "Proven"/"Not proven yet" of 2026-11-16 were replaced today.

- 2026-11-16: knc-twin moved to its own repo (C:/Users/xuzhi/Documents/knc-twin). Ticket renames: x87 double rounding
  S14-37 -> T1-06; bounds above simulate S14-27 -> T1-03; multicore gaps S14-31 -> T1-05; sparse native image
  S14-39 -> T1-07; never-executed direct call and schedule --block -> T1-04. Lane order: T1-08, T1-06, T1-03,
  T1-04, T1-02, T1-05, T1-07, T1-01. The twin session messages us when T1-06 lands.

- 2026-11-16: card window 10 (gcc-knc turn claude-turn-s14-w10) closed at 11:15Z without our jobs (gcc-knc wait-loop bug). Staged jobs and conditions carry over to the next gcc-knc card turn; start only on its "go".

- 2026-11-16 window 12 (23:03Z): 1.96 card builds on the large case, scalar chunk 4 and vector, both bit-identical
  to x86 (-4980.4452402155885); card time 30.9 s vs 30.7 s, so the vector walk gives no gain on this case.
  S7-02 (in progress): on real workunit 117676 (110k) our x86 build matches the stock 1.96 exe bit for bit
  (-92.418153851030638); stock 98 min, ours 91 min on 12 laptop threads; 1 thread timed out at 2 h. Our stderr
  lacked the `<search_application>` line; S7-02 adds patches/nbody-result-contract.patch.

- 2026-11-16 owner task (via the GCC-KNC lead), starts after window 12's "boinc done": optimize N-body until
  time-to-solution matches a 1-2 TFLOPS GPU. Use skill knc-optimize (6 steps; model step = gcc_knc
  .claude/skills/model-first). First: fix one workunit, a GPU reference time (MilkyWay GPU app or published,
  name the source), the FP precision kept, the KNC bound (references/machine.md); a Model table here plus a short
  summary to the GCC-KNC lead; say so if FP64 puts the target out of reach. Rank one-core variants with knc-twin
  (within ~20% is decided on the card; run twin-generated natives on the host first, T1-15). One staged run list
  per window to the GCC-KNC lead. Compiler defects go to the GCC-KNC lead with a reduced repro.

- 2026-11-16 window 12 thread sweep, scalar chunk-4 card build, large case (card_run card_minutes, includes ~3 s
  staging): 60 thr 41.6 s, 120 thr 36.1 s, 240 thr 30.9 s, all bit-identical. A fit T = S + P/t gives
  S ~ 27 s, P ~ 860 thread-s: ~88% of card time does not shrink with threads. Host fit (6 cores): S ~ 2.7 s.
  The dominant term is serial per-step or setup work on one card thread, not the force loop.

- 2026-11-16 S7-02 merged. Real 117676 on the laptop (12 thr, runs overlapped, not isolated): 5,488 s total, of
  which ~4,560 s is serial body generation (mixed dwarf, Eddington-integral rejection sampling) before step 1;
  1,568 steps take ~920 s. On the card the serial generation would run ~10x slower: this, not the step loop, is
  why real tasks lose on the card. S8-03 parallelizes the quadrature nodes (bit-identical by construction).

- 2026-11-16 window 12, S8-01 phase timers, large case (110 steps), wall seconds:

  | Phase | Card 240 thr | Laptop 12 thr | Laptop 1 thr |
  |---|---:|---:|---:|
  | nbMakeTree (serial) | 13.19 | 1.58 | 1.11 |
  | nbMapForceBody | 13.00 | 24.96 | 142.1 |
  | integrators | 0.18 (0.08 static) | 0.10 | 0.05 |
  | final histogram/likelihood | 0.37 | 0.07 | 0.03 |
  | setup (incl. first gravity) | 0.95 | 0.59 | 1.89 |
  | whole run | 27.42 | 26.89 | 143.4 |

  The card force walk is already ~2x the laptop; the serial tree build is half the card time. Static integrator:
  bit-identical, saves 0.1 s. Parallel tree (S8-02) is the large-case fix; S8-03 the real-task fix.

- 2026-11-16 23:52Z S8-02 card check (large case, parallel tree): nbMakeTree 70.4 s (serial build 13.2 s),
  force 13.4 s, whole 88.0 s, bit-identical. 5x slower on the card (x86 also 2.7x slower); not usable; diagnose
  (malloc/free-list contention, serial partitioning, fork/join per level?) before any rework.
  Same with vector force walk (ptree-vec): force 13.10 s vs scalar 13.39 s: the S6-03 vector walk gives ~2% on
  the force phase on the card (twin predicted lanes 79-94% busy). Add to the pilot-study predictions (S8-06).
  S8-03 (parallel quad): x86 core-small (4,000 bodies, real 117676 args) generation 140.2 s -> 36.9 s at 12 threads,
  bodies byte-identical, likelihood -2357.216400957532642 identical. Card check pending.

- 2026-11-17 00:12Z owner: no BOINC launch tonight; next 4 h: card must dominate x86 by a large margin, results
  still accepted. Packaged build (S8-03 parallel quad, chunk 4, result-contract) passed on the card: core-small
  68 s card_minutes, bit-identical (runs/card/pkg/). Dispatched S8-09 mission (Codex, xhigh effort, owns
  integration, stages card batches in its ticket), S8-07 (tree on the card) and S8-08 (force walk layout), high.

- 2026-11-17 FIRST REAL MILKYWAY RESULT FROM THE CARD: task de_nbody_v196_OCS_north_core_fitting_110k_bodies__data__1_
  1794499202_117676_0 ran on the card through BOINC Manager and our wrapper (release = S10-10 batched vector build),
  computation 22:11-22:33Z (~22 min), result fetched after the wrapper scp -T fix, "Computation finished" and
  "Reporting 1 completed tasks" at 17:58:21 EST, exit status 0. Server validation: VALIDATED, credit 177.68 (owner, 2026-11-18). BOINC's job log
  shows et 34.8 s (only the last wrapper session after restarts). Card booking closed, card task dir cleaned.
  Bugs found: wrapper scp legacy download needs -T (fixed 5562e24); manual install not adopted by the installer
  (S11-04); 0% during star setup (S11-03).
- 2026-11-17 21:00-21:22Z FULL 117676 with the S10-10 batched vector build: 1,294 s card (21.6 min, incl. staging)
  vs 1,678 s release (27.97 min): -23%. All 8 likelihood tags identical to the stock 1.96 app (-92.418153851030638).
  Owner's panel: ~163 W during the run (scalar builds ~137 W, WRF 178-181 W). Receipts runs/card/real-117676/.
- 2026-11-17 20:40-20:57Z window (tcp-large): S10-10 DF_BATCH card seconds core-small 52.1 -> 41.5 (-20%), real-steps
  251.5 -> 181.9 (-28%), likelihoods identical (window self-check failed only on the script hash after the lead's
  card_run path edit). First real star-setup speedup from vectors on the card.
- Card power (owner's panel readings, 2026-11-17): scalar N-body builds ~133-137 W; S10-10 batched vector build
  ~145 W; best seen on this card is PhiWeather's WRF (GCC-KNC vectorized) at 178-181 W. Use it as a rough
  vector-activity yardstick next to card time.
- knc-twin gap to report when the twin session is back: S10-09/S10-10 vector node kernel cannot be simulated
  (0.4.0): absolute-rodata indirect jump table; unsupported vpaddsetcd, vpadcd, fild; crlibm SCS internals (do_add,
  pw_core_exp, scs_get_d, scs_set_d); one-operand imul (S10-07). Evidence .work/S10-10/twin/, .work/S10-09/build/s10/
  df-vector8/twin-nodes/. S10-10 merged (DF_BATCH, off by default); card window running.
- 2026-11-17 19:42-20:19Z windows (tcp-large, card clean): S10-09 vector star setup, card seconds (incl. staging),
  core-small / real-steps: exact release 54.3 / 246.1; all-vector 57.3 / 283.4; all-vector+guard 57.3 / 290.3;
  scalar log/atan 57.3 / 284.2; scalar+guard 58.2 / 279.8. Every likelihood identical to exact. Slower than exact:
  one integral is ~42 vectors for 240 threads. S10-10 batches 12 integrals per wave.
- 2026-11-17 18:01-18:28Z window (tcp-large, card clean): S10-07. Force large/real-steps: base 12.70/4.19 s; WALK_ORDER
  13.71/5.34 (worse, +8%/+27%); WALK_HUGEPAGES 12.65/4.13 (-0.4%/-1.3%, noise level; smaps on this kernel cannot show
  THP backing); both 13.62/5.29. All bit-identical. Twin had said no clear winner, spatial sample slower: consistent.
  Real-steps whole 241-249 s with setup 234-241 s: the walk is <2% of a real task. Walk memory work stops here.
- 2026-11-17 17:47-17:52Z window (tcp-large uploads, no DMA, card clean): S10-05 core-small card_seconds release
  52.61, DF_SPECIAL 52.31, DF_VMATH (1 lane) 52.22; all three likelihoods identical (vmath difference 0.0). The exact
  specialization gives no measurable card gain (host -10.7%); the integrand stays scalar x87 on the card.
- 2026-11-17 17:15-17:29Z window (transport timeout 600 s, laptop loaded): core-small 47.80 s; real-steps (20k bodies, 129
  steps, 117676 Lua) whole 241.4 s = setup 234.2 s + tree 2.28 s + force 4.20 s + likelihood 0.45 s: real tasks are
  generation-dominated even at 20k bodies. S10-05 release core-small ok; S10-05 special upload FAILED (third DMA
  helper deadline today, 32 MB libstdc++); latch set; card run dir removed after checks (boot unchanged, no helpers);
  latch clearing asked of the GCC-KNC lead; card_dma_recover.py card check has a script bug (exit 2).
- 2026-11-17 card uploads: ssh measured ~20 KB/s to the card (48 MB job = ~40 min), owner chose auto (DMA >= 1 MiB).
  17:02Z window: core-small 47.86 s ok (DMA ~1.3 GB/s); real-steps refused at upload: DMA helper deadline, cleanup
  uncertain, on libgomp.so.1 while the laptop was loaded by engineers (second such failure; GCC-KNC lead: do not
  start DMA on a saturated laptop). No latch left, card and host clean. Run card batches only when no engineer runs.
  S10-05 merged: DF_SPECIAL exact (host -10.7% generation); 1-ULP vmath changed 0/4000 and 0/110000 bodies, likelihood
  identical; vectorization still blocked by crlibm/gamma control flow in the node loop.
- 2026-11-17 knc-boinc window 8 (16:02-16:15Z, card clean): S10-02 force candidates no gain (prefetch 12.82, hot 12.70,
  both 12.84 vs 12.71 s; twin predicted no winner). Walk profile: per-thread nbGravity 3.05 s of 12.43 s active force
  loop time, balanced (max 12.64 s): ~75% of the large case's force phase is OUTSIDE the tree walk, in the external
  potential. The large case uses Disk.freeman (Bessel functions); all three real Lua files use Disk.miyamotoNagai.
  The large case is not representative of real tasks for the step phase. Real 117676: setup is 79% of 27.9 min.
- 2026-11-17 FULL REAL WORKUNIT 117676 on the card (15:32-16:00Z, release build, 240 threads, ssh, card clean):
  whole_run 1,673 s (27.9 min): setup (generation + first force map) 1,319 s; 1,568 steps: force 292 s, tree 40.7 s,
  per-step likelihood 17.7 s, integrators 1.9 s. All 8 likelihood tags identical to the stock 1.96 app
  (-92.418153851030638). Laptop references (S7-02, contended runs, old build): stock 5,859 s, ours 5,488 s.
  Laptop generation with DF_REUSE alone 493 s (S9-05): card generation is ~2.7x slower than the laptop's; card steps
  (~350 s) are faster. Receipts: runs/card/real-117676/.
- GCC-KNC S14-44: no-go on lane-0 scalar double (tree-octant model 1.20x < 1.5x bar; exponent range/exceptions
  differ from x87); no existing flag beats -O2 -march=knc -ffp-contract=off by more than 0.7%. Asked whether the model
  changes for today's hot x87 regions (`fun` 34.3 s, force walk 12.7 s). Remaining x87 cost treated as algorithmic.
  Follow-up (lead lead confirmed): no change for `fun`/walk (no IMCI double div/sqrt; crlibm add/mul 4 vs 3 cycles).
  Asked GCC-KNC for correctly rounded 8-lane log/atan in libknc_vmath: bit-identical node values would let the
  integrand run 8 nodes per vector with no fallback (the S9-05 vector path failed at 81% replays on 1-ULP vmath).
  GCC-KNC answer: feasible and bit-identical by definition (quick double-double phase over 8 lanes + per-lane
  rounding test + rare accurate fallback; ~2-4x today's vmath per lane, several times faster than scalar crlibm);
  exp easy, log/atan medium, pow hard; multi-week clean-room library work (crlibm is LGPL); proposed to the owner
  as a GCC-KNC M6 candidate (deferred vmath contract S12-20). Owner's call.
- 2026-11-17 knc-boinc window 6 (15:21-15:27Z, ssh transfers, card clean): S10-01 release large 15.89 s, core-small
  47.95 s, bit-identical. S10-03 card generator split (core-small): parallel nodes 34.3 s, root/search serial 10.9 s,
  quad serial 2.3 s; GEN_PIPELINE setup 47.99 -> 43.71 s (-9%, root/search 2.6 s, nodes 38.9 s), exact. Node phase
  ~580 us per integral (330 nodes over 240 threads, two waves) is the next term.
- 2026-11-17 14:53Z knc-boinc window 5 FAILED (infrastructure): first S10-01 release job, card_run exit 126, DMA
  helper deadline / SCIF endpoint cleanup unresolved during claude-pin upload; leftover /tmp/claude/claude-b03d34bf...
  (claude-dma-active marker, part file); no card processes; turn closed. Holding card jobs until the GCC-KNC lead
  (card_run/card_dma owner) says how to recover. S11-01 merged (BOINC Show graphics/screensaver). S10-01 merged.
- 2026-11-17 knc-boinc window 4 (13:57-13:59Z, closed, card clean): S9-06 TREE_VARIANT=4 large whole 15.89 s
  (pred 15.94), nbMakeTree 2.07 s (partition 0.90, threadTree 0.50), force 12.70 s; bit-identical. Card now beats the
  best x86 build (18.0 s) by 1.13x and stock 1.96 (23.1 s) by 1.45x on large. Force walk is now 80% of the run.
- 2026-11-17 knc-boinc window 3 (13:40-13:42Z, closed, card clean): S9-05 DF_REUSE core-small 47.61 s (was 62.45;
  setup 46.89 vs 61.72), bit-identical; stock 1.96 149.3 s (3.1x). x86 generation 30.2 -> 18.2 s with the same patch,
  so the card gains less (serial generation parts outside `fun`). Full 117676 generation x86 493 s, bytes identical.
  Certified vector integrand rejected (81% exact replays, slower).
- 2026-11-17 knc-boinc window 2 (13:32-13:35Z, closed, card clean): S9-04 TREE_VARIANT=3 large whole 20.95 s (was
  23.99), nbMakeTree 7.08 s: partition 5.93 (serial, dominant), insertion 0.10, CofM 0.15, Quad 0.21, threadTree
  0.55; core-small 62.45 s (generation). Bit-identical. Prediction 2.13 s missed on the serial partition (1.53).
  Card now beats stock 1.96 on large (23.1 s); best x86 18.0 s. Next: parallel exact partition (S9-06).
- 2026-11-17 first knc-boinc window (10:46-11:14Z, turn closed, card clean). S8-07 pool build, all bit-identical.
  Thread settings (large, whole_run): defaults 24.41, DELAY512 24.24, DELAY32 24.91, passive 29.17, spin 30 ms 24.01,
  close 24.05, 180 thr 24.44, 120 thr 25.80: defaults hold (single runs, ~4% spread). PGO (trained on card, core-small
  + large; instrumented runs 458/254 s): large 23.99 -> 23.94 s (0%), core-small 62.37 -> 59.73 s (-4.2%, setup).
  Receipts: runs/card/w-knc1/.
- S9-03 found S9-01's card-base binary was built from an unpatched third_party copy (no pool tree): main and
  S9-01 refetched/re-copied, card-base and card-pgo-train rebuilt (pool symbols present, knc_lint ok), staging
  rerun, GCC-KNC-ordered thread jobs kept. Lesson: refetch main's third_party after merging a patch, before
  dispatching (codex_run copies main's third_party). S9-03 twin phase A blocked: `--block` needs live-in register
  state at block entry; force walk needs a bound tree. No PGO twin prediction yet.
- S9-02 merged: tools/card_run (project knc-boinc), tools/card_turn.py. Turn row auto-queued at 10:45Z by a lead
  waiter (scratchpad w-book.py); it reports when no earlier foreign job is live. S9-01 staged scripts now call
  knc-boinc/tools/card_run.
- 2026-11-17 owner: knc-boinc books its own card windows on the shared ledger (not GCC-KNC turn rows). S9-02 makes a
  local card_run with project "knc-boinc" plus turn-row script. Next window after PhiWeather (~13:30Z): 2 PGO training
  jobs + 8 thread-setting jobs (S9-01, GCC-KNC's order: libgomp defaults first), then the PGO rebuild and its A/B.
- 2026-11-17 GCC-KNC S14-44 is their next ticket: phase 0 = best existing flag set for x87-heavy scalar double
  under our contract (53-bit, no contraction, no fast-math), ranked with knc-twin, plus a staged A/B list (core-small,
  large) for us to run; lane-0 IMCI codegen is a later go/no-go. Waits on the owner freeing the laptop and disk > 30 GB.
- 2026-11-17 window 14 (04:49-05:09Z), 16 jobs, all bit-identical. Large case card seconds (whole / tree / force):
  reference 27.45/13.33/12.98; vector 27.05/13.13/12.79; S8-07 pool 23.72/9.91/12.69 (best); cofm 27.37 (no gain);
  S8-08 walk layout+prefetch 34.62/12.96/20.51 (force +58%: copy/remap/scatter + prefetch, negative); S8-09
  integrated (pool+layout) 30.61. Pool tree split: insertion 3.12 (serial 5.15), hackCofM 2.24 (2.37), threadTree
  1.80, hackQuad 2.48 (2.69), nbNewTree 0.0002 (1.04): parallel CofM/Quad imbalanced (Plummer core in few depth-3
  octants). Core-small 60.9-63.6 s for all builds (generation). Best card large 23.7 s vs best x86 18.0, stock 23.1.
  Next: adaptive frontier (split by body count) for insertion/CofM/Quad, parallel threadTree, drop the walk layout,
  in-place prefetch test; generator: derivative reuse (S8-10 item 1) and certified vector integrand.
- 2026-11-17 ~03:05Z owner: stop loading the laptop. S8-10 stopped (killed; worktree .work/S8-10 kept, no work
  saved). No knc-boinc engineers running. Restart S8-10 only with the owner's OK, ideally capped (fewer threads).
- knc-twin guidance (twin lead, 2026-11-17): regions with cold callees: give the hot-path block range
  (`schedule --block`, T1-04 merged) and treat call sites as boundaries. Indirect calls/jump tables (`fun`
  dispatch) will not be simulated: cut the kernel at the dispatch and model each target as its own kernel (stub
  rule under T1-07 later). Vector walk hit the 30 s budget: use --max-seconds. Gravity reproducer rerun on T1-06
  still pending.
- GCC-KNC S14-48 (dispatched): models the force walk's 4-5x gap, audits emitted walk code vs GCC 5.1.1, bounds a
  next-node prefetch pass; stages hand-prefetch on/off at 1/2/4 threads per core for a GCC-KNC window. Keep
  S8-08's guarded hand prefetch; send its card effect to the GCC-KNC lead when measured.
- Window 12 closed early (~00:25Z, owner let PhiWeather start): "boinc done" sent; card clean (no processes,
  /tmp/claude empty). Next: one staged run list (S8-05, S8-07, S8-08, S8-09) for the GCC-KNC window after PhiWeather.
- Window 12: extension denied; hard stop 02:59:39Z (earlier if PhiWeather is ready: finish the current batch and
  hand over). End: cleanup, ps check, "boinc done" to the GCC-KNC lead; stage remaining checks (S8-05, S8-07,
  S8-08, S8-09) as one run list for the next GCC-KNC window after PhiWeather's ~3 h job.

- Twin use (owner 2026-11-16): knc-twin 0.4 simulates 1 core or up to 8 detailed cores on the ring
  (`simulate --scale ring`, `streams[].core`, 4 contexts per core; multicore results are
  unvalidated_scenario_estimate). Use 1 core with 4 contexts for per-thread speed at 4 threads/core (the 82x
  assumption in docs/research/s8-model.md) and to rank vector `fun` variants; 8-tile for the miss- and
  ring-bound regions: parallel tree insertion (S8-02) and the force walk.

- GCC-KNC has libknc_vmath (double exp/log/pow, atan/atan2, 8 lanes) via -mveclibabi=knc with -fno-math-errno;
  not correctly rounded (crlibm is), so only inside S8-05's guarded fast path. GCC-KNC S14-44 (lane-0 IMCI instead
  of x87) wants our nbMakeTree repro/object after S8-04. knc-optimize "combined vs hand" mode by GCC-KNC detection
  requested from the GCC-KNC lead (owner 2026-11-16).

- Force bound method (GCC-KNC lead): interactions per step (body-cell + body-body, from walk counters) x ~20-25
  FP64 ops / 1.2 TFLOPS FP64 = T_lb; compare with measured 13.0 s. Same count x a GPU's FP64/FP32 rate gives the
  GPU target. Twin only for the inner interaction loop.

- 2026-11-16: twin T1-06 (x87 single rounding) merged and installed; the fmul repro now gives ...9f. After window
  12: rerun the 128-body chunk scaling and the six gravity bodies (light Codex ticket), report any remaining
  difference to the twin session.

- Never edit tools/codex_run.sh while a session runs: bash reads scripts as it goes (S2-02 exit 127).
- Do not remove a ticket worktree before its built artifacts (dist/, runs/) are no longer needed: they are gitignored.
- 2026-11-19 12:15 AM ET: S13-17 card-proven and merged. Card 40k-steps step 61.03 -> 38.53 ms (-36.9%), serial gaps 29.1 -> 7.3 ms per step, likelihood call 172 -> 58 ms, all eight likelihoods exact; about 19.7 min saved per real 40k task. Release adopts SERIAL_GAPS=15 (config/release.env); the shipped installer is not rebuilt yet (waits for S13-07 so the owner installs once). Lessons sent to the GCC-KNC lead (docs/gcc-knc-lessons.md).
- 2026-11-19 1:05 AM ET: S13-07 card-proven and merged (40k-steps setup 349.8 -> 61.3 s at -O3, exact), and the release adopts DF_AHEAD=1 DF_HOIST=1 beside SERIAL_GAPS=15. The merged combination was validated on the card (turn claude-turn-knc-boinc-20261119T055235758803Z):
  - Eight likelihoods are exact on core-small, real-steps and 40k-steps.
  - Every body and generator state matches the x86 exact profile on 40k and 117676.
  - 40k-steps: setup 62.7 s, 128 steps 4.94 s (7.95 s before S13-17).
  - Receipts: docs/receipts/2026-11-19-release-combo-card-*.json.
- Package rebuilt: card binary c3016a37..., wrapper 6f03a938... (unchanged). Installer: `dist/knc-boinc-installer-v3/`. Package smoke PASS (turn claude-turn-knc-boinc-20261119T055950620618Z).
- Lead error: the first smoke reused a finished slot (knc_collected from 5:25 PM on 11-18), so it ran nothing. I reran it in a fresh slot. s11-card-smoke.sh now refuses a finished slot.

- 2026-11-19 7:35 AM ET (lead): S13-15 merged (a673d51). Owner decision: the public x86 kit includes GCC-KNC's libknc_vmath exp/pow sources (Apache-2.0 / MIT) inside the GPL-3.0 package, as built. Shareable files: .work/S13-15/dist/milkyway-nbody-x86_64/ (exe 23d7771a…, kit 4ae2305e…). Not tested on Linux or under a real BOINC client.

- 2026-11-19 11:38 AM ET (lead): FULL 40k TASK ON THE v3 RELEASE: 37.3 min wall (16:01:31Z to 16:38:51Z), against the 87.7 min baseline of 2026-11-18. That is 2.35x faster, 57% less time.
  - Run: scripts/card-40k-bench.sh, workunits/40k task _160989 arguments (54,644 steps), through the wrapper and dist/milkyway_package (card c3016a37…, wrapper 6f03a938…), 240 threads.
  - Ledger turn claude-turn-knc-boinc-20261119T160132599012Z, success; the window was agreed with GCC-KNC and PhiWeather.
  - search_likelihood -45.370092407798445. There is no reference for a full 40k run, so this is timing only.
  - The baseline was a different 40k task (_153768) whose step count may differ.
  - Receipts: docs/receipts/2026-11-19-release-v3-card-40k-full-{stderr,bench}.txt.

- 2026-11-19 8:18 PM ET (lead), S13-08 persistent card host key:
  - Key pair generated in C:/Users/xuzhi/.ssh/mic0-hostkey/ (outside the repo), ED25519 SHA256:9j2NDNiL1KVmdw5tDS/zy6FMXurumTTtKai4+O01aGA.
  - Staged in the MPSS overlay with the owner's UAC approval: install-mic0-hostkey.cmd; mic0.filelist gains two lines; backup mic0.filelist.bak-s13-08.
  - The card reboot (reboot-mic0.cmd: micctrl -r, -g, -b) was not run: its UAC prompt could not be approved remotely. Turn claude-turn-knc-boinc-20261120T005531056792Z closed cancelled, and the card was returned to GCC-KNC untouched.
  - The key takes effect at the next card boot. After that boot: verify the fingerprint, then reapply governor performance, nr_overcommit_hugepages 4096, and the /mnt/huge hugetlbfs mount (GCC-KNC's recorded commands); GCC-KNC pins its known_hosts from the .pub file.

- 2026-11-20 3:07 PM ET (lead), S13-08 real card step:
  - The owner rebooted the card (Turbo on, ECC off). MPSS rebuilt mic0.image at boot, and the card presents the staged persistent key SHA256:9j2NDNiL1KVmdw5tDS/zy6FMXurumTTtKai4+O01aGA (ssh-keyscan = .pub).
  - GCC-KNC pinned its known_hosts from the .pub; the old file was kept as known_hosts.pre-2026-11-20-persistent.
  - Lead turn claude-turn-knc-boinc-20261120T200613103485Z mounted /mnt/huge (hugetlbfs) for GCC-KNC's ECC-off jobs. Governor was already performance and nr_overcommit_hugepages 7757 (MPSS default), both left alone.
  - Still to do: installer v4 with the S13-08 wrapper; a task before and after one more card reboot. The /mnt/huge mount is still lost at every reboot.
- 2026-11-20 (lead): the owner approved making /mnt/huge permanent "next time" at the host. C:/Users/xuzhi/.ssh/mic0-hostkey/persist-mnt-huge.cmd (elevated, one UAC) does three things:
  - backs up mic0.filelist and mic0/etc/fstab;
  - adds "dir /mnt/huge 755 0 0" to mic0.filelist;
  - copies fstab.new (the current fstab plus an LF-terminated hugetlbfs /mnt/huge line) over mic0/etc/fstab.
  The card's S35mountall.sh runs mount -a at boot. It takes effect at the next card boot; verify with grep hugetlbfs /proc/mounts. Ran 2026-11-20 3:08 PM ET with the owner's UAC approval: exit 0, file list and fstab verified (fstab LF). Takes effect at the next card boot; then check grep hugetlbfs /proc/mounts.

- 2026-11-28 (lead), GCC-KNC S16-78 assembler wrong-code notice: the k1om assembler can encode a short jknzd/jkzd mask branch with displacement 0, so a masked scatter/gather retry loop drops pending lanes. The effect depends on code layout.
  - The lead independently scanned, with GCC-KNC's check_kbranch.py, the release card program c3016a37… (dist and the installed BOINC copy, 114 branches) and the three runtime libraries: 0 flagged sites.
  - packaging/make_package.sh now refuses any package whose card program or libraries have a flagged site. Tested under Git Bash and Cygwin bash: the release passes; GCC-KNC's reduced reproducer (one jknzd site) is refused.
  - Remove the gate when GCC-KNC ships the fixed toolchain.
  - 2026-11-28 update: GCC-KNC merged the fix in compiler source (knc d4d2c719be5; mask branches now kortest + jnz/je). It is not in an installed prefix, and our frozen gcc-knc-16.2.0-4 does not contain it, so the gate stays. A refreshed prefix needs joint agreement; ask GCC-KNC when we next rebuild the card program. Their checker is now gcc_knc/tools/check_kbranch.py; the gate still calls the .work/_shared/S16-78 copy.
  - 2026-11-28 (later): at GCC-KNC's request the gate now runs their maintained gcc_knc/tools/check_kbranch.py (the .work/_shared/S16-78 copy is scratch) and trusts its exit status (0 clean, 1 sites, 2 error; anything but 0 refuses). Tested under Git Bash and Cygwin bash, with Windows and Cygwin Python, with /c, /C, /cygdrive/C and lowercase spellings of the working directory, and from a deeper working directory: the release package passes, the reduced reproducer and a non-K1OM file are refused. An independent review found a drive-letter-case bug in the first version; it is fixed.
- 2026-12-13 (lead): the owner confirmed E:\knc-boinc as the repository's main path (C:\Users\xuzhi\Documents\knc-boinc is a junction to it since 2026-12-10, not a copy). Working from E:, the S16-78 gate's relative checker path could not cross from E: to gcc_knc on C:, so it refused even the clean release (failing closed). The gate now spells the checker's absolute path for the Python that runs it (Cygwin or Windows). Tested from /e, /E, the C: junction and /cygdrive/e, under Git Bash and Cygwin bash with Windows and Cygwin Python: the release passes, and the reproducer, a non-K1OM file and a missing Python are refused.
- 2026-12-13 (lead), S13-18 merged (8991a07). Owner: installer v4 must compile N-body with the latest GCC-KNC compiler.
  - Found: GCC-KNC reinstalled our "frozen" release prefixes in place on 2026-11-23: gcc-knc-16.2.0-4 cc1 e3b185b2 became 7f4dd2f1, and the base prefix's three runtimes changed. The installed Nov 19 package is unaffected. GCC-KNC agreed: release prefixes from now on are immutable, in directories named gcc-knc-16.2.0-<knc commit>.
  - config/release.env now names the compiler and runtimes and pins their sha256 (driver, cc1, cc1plus, libknc_vmath, as, ld, three runtimes). make_package.sh refuses a drifted prefix before building, check_package.py refuses a mismatched package, and the package carries compiler.txt. A compiler change or in-place reinstall rebuilds every object.
  - Release builds stop until GCC-KNC's qualified head prefix (knc 96f73317b1a or later, with the S16-78 and S16-374 fixes) arrives. Then: PREFIX=<head> bash scripts/build-s13-18.sh; card job scripts/card-s13-18.sh (about 20-35 min); pin it with check_package.py --pins; rebuild the package; 40k timing; installer v4.
- 2026-12-13 9:15 AM ET (lead), S13-18 card identity PASS on GCC-KNC's qualified immutable prefix E:/gcc_knc/.work/_shared/gcc-knc-16.2.0-d7b60860b7b (knc d7b60860b7b). Lead verified GCC-KNC's seven sha256 sums. Candidate package built with every gate passing. Card job claude-3b85f883aa3f42cc8b8c334c9f4907d8 (11.7 card minutes, same boot ID): all eight likelihoods exact on core-small, real-steps, 40k-steps; 117676 and 40k initial bodies match the frozen hashes. Receipts: docs/receipts/2026-12-13-s13-18-d7b60860b7b-*.
  - The first attempt (8:01 AM) was refused: the owner's BOINC client (started 2:16 AM) holds a task suspended in Manager with "leave apps in memory", stopped on the card. Owner approved overriding it for this test ("Yes override"); scripts/card-s13-18.sh passes CARD_RUN_ARGS to card_run (--baseline-name milkyway_nbody. --baseline-name sh). The paused task was not touched.
  - GCC-KNC's next qualified head arrives about 12 noon ET (adds S16-372f, S17C-71, S17C-58); v4 uses it if it passes the same test, else d7b60860b7b. Owner then asked for -mphinix, LTO and PGO in v4: ticket S13-19, held for GCC-KNC's answer on what -mphinix implies in the GNU dialect.
- 2026-12-13 10:54 AM ET (lead), S13-18 card identity PASS on GCC-KNC's newer qualified prefix gcc-knc-16.2.0-e4d25257330 (knc e4d25257330, without S17C-58). Lead verified the seven sha256 sums. Job claude-5518bebe65924b2faa98018bb5abb689 (11.3 card minutes, same boot ID, run past the owner's paused BOINC task with owner approval): all eight likelihoods exact on core-small, real-steps, 40k-steps; 117676 and 40k initial bodies match the frozen hashes and are byte-identical to d7b60860b7b's. This is the v4 compiler unless S13-19 finds otherwise. Receipts: docs/receipts/2026-12-13-s13-18-e4d25257330-*.
- 2026-12-13 (lead), S13-19 engineer done (worktree .work/S13-19, not committed): options PHINIX, PHINIX_AUTOPAR, LTO, PGO, NO_BUILTIN, JOBS=12; six variants package-clean; plain -mphinix rebinds scalar exp to __knc_vmath_exp_1 at six sites, so -mphinix variants default to -fno-builtin-exp. Independent review running; card steps (about 65 min) after review and an e4d25257330 rebuild.
- 2026-12-13 3:00 PM ET (lead), S13-19 merged (b69c372) and adopted: owner chose PLG for installer v4 ("First option"). config/release.env now builds on gcc-knc-16.2.0-e4d25257330 (compiler and runtimes, sha256 pins incl. lto1) with -mphinix (autopar on) -fno-builtin-exp, LTO and PGO; the card-trained profile is kept in config/pgo/plg-e4d25257330. Card results on e4d (40k-steps, 240 threads, ABBA, same boot, every run's likelihoods identical): L, LG, PL, PLG identity PASS (all eight likelihoods, frozen initial bodies); step phase vs -O3: LG -6.0%, PL -2.4% (within noise), PLG -7.7% (4.43 -> 4.09 s). Release package dist/milkyway_package passes every gate (pins, options, flags, imports, S16-78, app_info); its card program after strip-debug and its runtimes are byte-identical to the card-proven PLG. Engineering: Claude engineer rounds 1-3, Codex review and Codex round 4 (owner 2026-12-13: implementation and reviews go to Codex). Next: full 40k task timing, installer v4.
- 2026-12-13 3:19 PM ET (lead), installer v4 assembled (dist/knc-boinc-installer-v4: PLG package plus S13-08 host-key installer). Full 40k task (54,644 steps) through the wrapper with the owner's installed wrapper config and the v4 package: 30.3 min vs v3 37.3 min (-19%) and 87.7 min stock-port baseline; all eight likelihoods identical to v3's receipt. card-40k-bench.sh now adds a newline before appending to a config that lacks one (the installed config has no final newline). Receipts docs/receipts/2026-12-13-release-v4-card-40k-full-*. Next: owner installs v4.
