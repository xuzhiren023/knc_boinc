# MilkyWay@home N-body 1.96 for x86-64 with exact speed-ups (unofficial build)

This is the MilkyWay@home N-body application, version 1.96 (tag `nbody_1.96`), with a set of changes that make
it faster on a multi-core x86-64 computer **without changing any result**: every likelihood and every initial
body is bit-for-bit identical to the stock 1.96 program on the test cases below. It is not an official
MilkyWay@home release. It was made as a by-product of porting the application to the Intel Xeon Phi
(Knights Corner) coprocessor; the changes that are not specific to that chip are collected here so that
scientists can read, check and reuse them.

- `windows/`: a 64-bit Windows executable built as a BOINC application (BOINC 8.2.8 API, like the stock app),
  the runtime DLLs it needs, and an `app_info.xml` for BOINC's anonymous platform.
- `linux/`: the complete source as a build kit for Linux (and the source of the Windows executable).
- `SHA256SUMS`: checksums of every file in this directory.

On an 8-thread x86-64 run of real workunit parameters, the star setup (creating the dwarf galaxy's bodies)
is about **20 times faster** than stock 1.96 (110,000-body workunit: 3,994 s to 195 s; 40,000 bodies: 1,507 s
to 73 s). The rest of the run (tree, forces, time steps, likelihood) is **not** faster on x86 at 8 threads:
those changes were made for a 240-thread coprocessor. Because star setup dominates the stock run time of
today's workunits on few cores, a whole task finishes much sooner; for long evolutions the step phase
dominates and the gain shrinks accordingly.

## What changed, and why it cannot change the results

The science code, the random number generator, the integrator and the likelihood are unchanged. The changes
reorganise *when* and *where* work is done (more of it in parallel, less of it repeated), and every one of them
keeps each floating-point operation on the same operands in the same order. Each is a compile-time option
(off by default in the source; the kit's `PROFILE=stock` build turns all of them off).

| Option | What it does | Why the results are the same |
| --- | --- | --- |
| `PARALLEL_QUAD=1` | The quadrature nodes of the mixed-dwarf distribution function are evaluated in parallel; the sum stays serial in the original order. | Each node value is the same call on the same input; only the ordered sum combines them. |
| `DF_REUSE=1` | The five stencil samples of the numerical derivatives are computed once and shared by both derivatives. | Same samples, same expressions, same order. |
| `DF_SPECIAL=1` | Concrete Plummer/cored code for the derivative stencils instead of a function pointer and type switch. | Same arithmetic, called directly. |
| `DF_VECTOR8=1`, `DF_VECTOR8_GUARD=1` | Eight integrand nodes at a time with vector `exp`/`pow` (exact scalar `log`/`atan`); the rejection test that uses them is guarded: when a decision is closer than a fixed margin, it is recomputed exactly with the scalar code. | The vector values only decide comparisons far from their threshold; every close call is replayed with the original scalar code. This is **measured, not proven**: see "Limits". |
| `DF_BATCH=1`, `DF_AHEAD=1`, `DF_HOIST=1` | Star setup: integrals that the original search will ask for next are computed ahead, several at once in parallel, and kept in a memo keyed by the exact bits of their inputs; model-constant vector math is computed once per run. | The body that commits runs the original search and rejection loops on the real random-number state; a memo value is what the same routine returns for the same bits. Predictions only decide what to compute early. |
| `TREE_VARIANT=5` | The Barnes-Hut tree is built in parallel (stable partition, threaded in the original order). | Byte-identical trees (checked on every map of three cases). |
| `STATIC_INTEGRATE=1`, `FORCE_CHUNK=4` | OpenMP scheduling of the per-body integration and force loops. | Each body's computation is independent of the schedule. |
| `SERIAL_GAPS=15` | Removes serial work between parallel regions of a step: the likelihood's Lua parameters and data histogram are read once, the per-body histogram coordinates are computed in parallel, outlier passes run over compact arrays (bit 1, the walk order for the packet walk, is computed but unused in this x86 build). | Same functions, same order of every sum and every binning. |

Not used on x86: the 8-target packet tree walk (`WALK_PACKET`), which is written for the coprocessor's 512-bit
vector unit. This build runs the original scalar tree walk. (A portable fallback exists; on this workstation it
showed no consistent difference within the run-to-run noise: see the speed table.)

### Techniques, and whether a compiler could have found them

The project behind this build also feeds an optimizing compiler for the Xeon Phi. For each technique it asks:
**A** a compiler could do it on the original source; **B** a compiler could do it with information it lacks
today; **C** an algorithmic or contract-level change no compiler should make on its own.

Star setup (creating the dwarf galaxy's bodies) is where most of the gain is. For each body the program draws
a radius, finds the maximum of the velocity distribution d(v) by a golden-section search (about 12 dependent
evaluations), then draws velocities until one is accepted (2.6 evaluations on average); each evaluation is a
numerical integral of about 112 intervals. Bodies are linked only through the random number generator's state,
so the generator must advance by exactly the same draws.

| Technique | Option | Class | Missing fact or reason |
| --- | --- | --- | --- |
| Evaluate the quadrature nodes in parallel, keep the node recurrence and the sum serial | `PARALLEL_QUAD` | B | The integrand is an indirect call with lazy initialisation (a hidden write), so the loop cannot be proven parallel. |
| Compute the five stencil samples once for both derivatives (29 to 15 sampler calls per node) | `DF_REUSE` | B | Purity of the samplers (lazy parameter setup makes them impure). |
| Concrete Plummer/cored stencils instead of a function pointer and type switch | `DF_SPECIAL` | A | Devirtualisation and specialisation. |
| Eight nodes per vector, masked incomplete gamma, guarded exact replay of close decisions | `DF_VECTOR8` | A/B | Outer-loop vectorisation with per-lane convergence, vector math; the guard is a contract decision. |
| Several speculative integrals per parallel region | `DF_BATCH` | C | Speculation over the program's own search. |
| Memo of integrals keyed by the exact input bits, filled ahead for a predicted chain of following bodies; one search point per body per region; rejection attempts drawn ahead from a copy of the generator | `DF_AHEAD` | C | A policy over the algorithm, not a loop shape. |
| Each integral's ordered sum run by the thread that finishes its last block | `DF_AHEAD` | B | The dependence "sum j needs only the blocks of integral j" (an OpenMP task dependence). |
| All integrals' node blocks as one list split evenly over threads | `DF_AHEAD` | B | Inner trip counts known only at run time. |
| Vector math that depends only on model constants computed once per run; `log(x)` shared by two incomplete-gamma calls | `DF_HOIST` | B (A for scalar code) | Purity and lane independence of the vector math entry points; for scalar code GCC already hoists these once it knows the stores do not alias the model. |
| Parallel tree build, partition in a stable order, tree threaded in the original order | `TREE_VARIANT=5` | C | Algorithm choice; the serial insertion order must be reproduced. |
| Likelihood: Lua parameters and data histogram read once instead of every likelihood step | `SERIAL_GAPS` bit 2 | C | I/O and an interpreter; redundancy only the program knows. |
| Likelihood: per-body sky coordinates in parallel, binning and sums serial in the original order | `SERIAL_GAPS` bit 4 | B | Callees are pure but in another file; the loop must be split into a parallel map and an ordered reduction. |
| Outlier passes over compact arrays of the light bodies | `SERIAL_GAPS` bit 8 | C | A data-layout invariant. |
| Static schedule for the integrator, chunk 4 for the force loops | `STATIC_INTEGRATE`, `FORCE_CHUNK` | A | Scheduling choice. |

Classes are from the project's research notes (`docs/research/s13-07-setup-techniques.md`,
`docs/research/s13-17-serial-gaps.md`); the tree and scheduling rows were classified for this README.
Measured effect of the S13-07 star-setup changes alone (x86, 8 threads, star setup only, from the project's
notes): 40,000 bodies 365.9 s with `DF_BATCH` to 82.1 s with `DF_AHEAD` + `DF_HOIST`; integrals evaluated
but never used 61.6% to 16.1%.

## Exactness evidence and its limits

The contract is absolute: the same workunit must give the same likelihood strings, bit for bit, as the stock
program, because the project compares results between hosts. "Stock" below is the pinned 1.96 source
(git commit `1e640779`), unmodified except three build fixes for Cygwin (a duplicate declaration in popt, the
crlibm configuration include path, `const` on read-only King-model callback arguments; no arithmetic touched),
built with the same compiler (Cygwin GCC 14.4, `-O2 -ffp-contract=off -fno-math-errno`, OpenMP) and run with 8
threads. All runs were on one x86-64 Windows workstation.

| Check | Inputs | Result |
| --- | --- | --- |
| All eight likelihood values (`search_likelihood`, `_EMD`, `_Mass`, `_Beta`, `_BetaAvg`, `_VelAvg`, `_Dist`, `_Momentum`) | core-small (4,000 bodies, 32 steps), real-steps (20,000 bodies, 128 steps), 40k-steps (40,000 bodies, 128 steps): real workunit parameters with shortened evolution | identical strings: this executable = stock = the project's frozen references |
| Every initial body (x, y, z, vx, vy, vz, mass as binary64, after the centre-of-mass corrections) | full 40k workunit (40,000 bodies) and full 110k workunit 117676 (110,000 bodies), real parameters | byte-identical to stock (2,240,000 and 6,160,000 bytes) |
| Every body and the complete random-generator state after every body | 40k-steps (40,000 bodies), fast star setup vs the scalar star setup of the same tree | identical |
| Every body and a 64-bit hash (FNV-1a) of the complete random-generator state after every body | workunit 117676 (110,000 bodies), fast vs scalar star setup | identical (the states themselves were not stored) |
| Checkpoint and restart under the BOINC API test client | real-steps, quit at the first checkpoint, restarted | the eight likelihoods equal stock |

SHA-256 of the initial-body dumps (7 little-endian binary64 per body, in body order): 40k workunit
`d00c1b11c8fea9b8d89446784a8689b3a6a35a793c466b1da6670525e0298da3`, workunit 117676
`d09e23bcd50852add7f7bea4f8c9e68f6d18e4d39b2a302503d4bceaad23209f` (the latter equal to the project's earlier
stock reference, which was itself checked against two stock checkpoints of that task).

Limits, stated plainly:

- **Tested inputs only.** Identity was shown on the inputs above (and, in the project's earlier work, on the
  same workunit with seven random seeds and on the coprocessor). It is not a proof for every workunit.
- **The vector star setup is exact by measurement, not by construction.** The fast setup evaluates the
  velocity distribution with vector `exp`/`pow` that are accurate to about 1 ulp but not correctly rounded.
  These values are used only to decide whether a candidate velocity is accepted; a decision whose margin is
  below a fixed guard (6.7e-8 relative, 1000 times the largest error observed) is recomputed with the original
  scalar code. On the seeds tested the closest decision outside the guard was only 1.004 times the guard, so a
  workunit could in principle produce a decision the guard misses. The build with every speed-up except this
  one is exact by design (no approximate math; every remaining change keeps each operation and its order); the
  kit builds it as `build/exact/milkyway_nbody` (`make PROFILE=exact`). Its star setup took about 3.5 times
  longer than this build's here (40k-steps, 40,000 bodies, 8 threads: 251 s and 249 s against 72.5 s and
  72.0 s, two runs each; the first pair ran while a second copy of the same job was running).
- **Compiler and flags.** The identity holds for the flags used here. `-march=native` or any FMA-enabling flag,
  `-ffast-math` or `-ffp-contract=fast` would change results of stock and of this build alike.
- **Linux** was not tested at all (no Linux machine was available); the kit was built and checked with POSIX
  GCC under Cygwin. Check your own build with `./check.sh` before using it.

## Speed

Measured on one Windows workstation (Cygwin GCC 14.4 for both builds, 8 OpenMP threads, other users' jobs
running beside it). "Stock" is the pinned 1.96 source with the three build fixes, standalone, `-O2`, single runs
except core-small; "ours" is the shipped executable (`-O3`, BOINC API, standalone mode), three runs each. Setup and
rest come from builds that add only a timing and body-dump hook to the star-setup function.

x86-64 workstation (48 logical CPUs, shared), OMP_NUM_THREADS=8 and --nthreads 8. Wall seconds; median of the runs in parentheses where repeated.
Setup = star generation, timed inside the program by the same test hook in both builds; rest = whole run minus setup (Lua, orbits, tree, forces, steps, likelihood).

| Case | Stock setup | Ours setup | Setup speed-up | Stock rest | Ours rest | Rest speed-up | Stock whole | Ours whole (shipped exe) | Whole speed-up |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| core-small | 150.0 (148.7, 150.1, 150.0) | 9.3 (7.2, 9.3, 10.0) | 16.2x | 0.4 (7.8, 0.4, 0.4) | 0.7 (0.6, 0.7, 0.7) | 0.61x | 150.5 (156.5, 150.5, 150.4) | 9.4 (9.0, 9.4, 10.1) | 16.0x |
| real-steps | 731.2 | 46.1 (44.1, 46.1, 50.6) | 15.8x | 4.7 | 6.0 (5.4, 6.0, 7.0) | 0.78x | 735.9 | 51.6 (43.4, 52.5, 51.6) | 14.3x |
| 40k-steps | 1587.7 | 90.4 (90.4, 99.1, 86.3) | 17.6x | 10.2 | 10.3 (10.3, 11.7, 9.9) | 0.99x | 1597.9 | 110.5 (103.6, 110.5, 112.3) | 14.5x |

Star setup of the full workunits (generation-only runs of the body-identity check):

| Input | Stock setup | Ours setup | Speed-up |
| --- | ---: | ---: | ---: |
| 40k (40,000 bodies) | 1507.4 | 72.7 | 20.7x |
| 117676 (110,000 bodies) | 3994.3 | 194.5 | 20.5x |

- stock without the capture hook, core-small: whole 152.2 s (eight likelihoods equal the stock reference)
- ours with WALK_PACKET=1, core-small: whole 7.9 s (eight likelihoods equal the stock reference)
- ours with WALK_PACKET=1, real-steps: whole 42.6 s (eight likelihoods equal the stock reference)
- ours with WALK_PACKET=1, 40k-steps: whole 91.5 s (eight likelihoods equal the stock reference)

Notes:

- The workstation is shared, and the spread is large: the same code (an earlier build that differs only in
  embedded file-name strings) gave medians of 8.0 s, 41.5 s and 88.4 s whole for the three cases a few hours
  earlier (setup 7.3 s, 38.5 s and 77.5 s), against the 9.4 s, 51.6 s and 110.5 s above. The stock runs come from
  the earlier, quieter period, so the speed-ups above are on the low side; about 18x whole and 20x setup is the
  better estimate.
- The first launch of a newly built executable includes a delay of about 5 to 7 s (the first stock core-small run,
  visible in the "rest" column); the medians exclude it where runs were repeated.
- The "rest" (tree, forces, steps, likelihood) is not faster on x86 at 8 threads (0.6x to 1.0x): those changes
  were made for a 240-thread coprocessor.
- The 8-target packet walk (`WALK_PACKET=1`, written for the coprocessor, portable C fallback on x86) gave no
  consistent difference within this noise (single runs, faster in one round and slower in another), so this build
  keeps the scalar walk.
- A full real 40k task (54,644 steps) was not run on x86.

## How to verify

1. Check the files: `sha256sum -c SHA256SUMS` (Linux, or Git Bash on Windows).
2. Build from source on Linux and run the test cases: see `linux/` (`./build.sh -j8 && ./check.sh`). `check.sh`
   prints PASS only if all eight likelihoods equal the stock 1.96 values exactly.
3. Windows executable, outside BOINC: from a directory containing the inputs, run

   ```text
   milkyway_nbody_1.96_x86_64_exact_fast.exe -f params.lua -h input.hist --nthreads 8 --seed 65477096 -np 14 -p 4.90652 1 0.386382 0.20556 1.74668 0.0420765 46.125 15.623 -215.279 114.242 181.825 353270 1.21041 2.87629
   ```

   with `params.lua`/`input.hist` from the kit's `cases/core-small/`; the likelihoods are written to
   `stderr.txt` in the working directory and must equal `expected/core-small.txt`.
4. Compare with your own stock run: for the same workunit (same Lua file, histogram, seed and parameters) the
   stock 1.96 `stderr` lists eight `<search_likelihood...>` values; this build must print identical strings.

## Using it with BOINC (Windows)

`app_info.xml` declares app `milkyway_nbody`, version 196, platform `windows_x86_64`, plan class `mt`, the same
identity as the stock 1.96 multi-threaded app, so that the server treats the results as 1.96 results (not
tried against the server). Under the
anonymous platform the client runs **only** the apps listed in `app_info.xml` for this project (no Separation,
no other N-body version), and the project then sends work for the listed app only.

1. Set the project to "No new tasks" and let running MilkyWay tasks finish, then exit BOINC completely.
2. Copy the **contents** of `windows/` (exe, DLLs, `app_info.xml`; `LICENSES/` is optional) into the project
   folder, normally `C:\ProgramData\BOINC\projects\milkyway.cs.rpi.edu_milkyway\`.
3. Threads: the file uses 8 (`<avg_ncpus>8</avg_ncpus>`, `<max_ncpus>8</max_ncpus>` and
   `<cmdline>--nthreads 8</cmdline>`). Change all three to the number of CPU threads you want one task to use.
4. Start BOINC, check the Event Log for "Found app_info.xml; using anonymous platform", allow new tasks.

To go back to the stock app: exit BOINC, delete `app_info.xml` and the files you copied, restart (tasks
downloaded for the anonymous platform may be lost).

This executable was tested only under our own BOINC IPC test client (progress, checkpoint, suspend/resume,
quit and restart from a checkpoint, completion), **not under a real BOINC client and not against the project
server**. It is a Cygwin build: if you also have a Cygwin installation of another version on your PATH, keep the
`cygwin1.dll` shipped here beside the executable (Windows loads the one beside the executable first).

## Licence and source

GPL-3.0-or-later, as MilkyWay@home itself (`windows/LICENSES/COPYING`). The complete corresponding source is
`linux/milkyway-nbody-1.96-exact-fast-src.tar.gz`: the pinned 1.96 sources with every patch applied, the
patches themselves, our headers, the vector-math sources (MIT or Apache-2.0, from Arm optimized-routines via
GCC-KNC) and the files that build the Windows BOINC executable (its `BUILDING.md`, section "Windows (Cygwin)
BOINC executable"; BOINC 8.2.8 itself comes from its pinned commit plus `patches/boinc/cygwin-win32.patch`).
Bundled libraries keep their notices (`windows/LICENSES/`): popt (MIT-style), dSFMT (BSD-3-Clause), Lua 5.1
(MIT), crlibm (LGPL-2.1-or-later), BOINC API (LGPL-3.0-or-later).

Runtime DLLs shipped in `windows/`, from the Cygwin toolchain used (source packages at
https://cygwin.com/packages/):

| DLL | Cygwin package | Licence |
| --- | --- | --- |
| `cygwin1.dll` | cygwin 3.6.11-1 | LGPL-3.0 with the Cygwin linking exception |
| `cyggcc_s-seh-1.dll` | libgcc1, gcc 14.4.0-1 | GPL-3.0 with the GCC Runtime Library Exception 3.1 (`COPYING.RUNTIME`) |
| `cyggomp-1.dll` | libgomp1, gcc 14.4.0-1 | GPL-3.0 with the GCC Runtime Library Exception 3.1 |
| `cygstdc++-6.dll` | libstdc++6, gcc 14.4.0-1 | GPL-3.0 with the GCC Runtime Library Exception 3.1 |
| `cygintl-8.dll` | libintl8, gettext 0.22.5 | LGPL-2.1-or-later |
| `cygiconv-2.dll` | libiconv2, GNU libiconv (release not recorded in the toolchain) | LGPL-2.1-or-later |
