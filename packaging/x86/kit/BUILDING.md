# Building MilkyWay@home N-body 1.96 (exact speed-ups) for x86-64

This directory is the complete source of the Windows executable in this package (section "Windows (Cygwin)
BOINC executable"; the BOINC 8.2.8 sources themselves are fetched from the pinned commit), and a GNU make build
for Linux. **The Linux build has not been run on Linux by us.** The same `build.sh`, `Makefile` and `check.sh`
were run under Cygwin (POSIX GCC 14.4 on Windows), where they built and reproduced the stock likelihoods, both
standalone and as the Windows BOINC executable.

## Contents

| Path | What |
| --- | --- |
| `upstream/` | MilkyWay@home client tag `nbody_1.96`, commit `@PIN@`, only the directories the N-body program uses (`nbody`, `milkyway`, `lua`, `popt`, `dSFMT`, `crlibm`), **with all patches in `patches/` already applied**. `COPYING` is upstream's GPL-3.0. |
| `local/` | Headers our patches include (`nbody_df_*.h` star setup, `nbody_walk_*.h` tree walk, instrumentation helpers that compile to nothing by default). |
| `config/` | Hand-written configuration headers that replace upstream's CMake-generated ones (Linux and Cygwin); `config/boinc/` configures the BOINC API library for the Windows (Cygwin) build. |
| `vmath/` | Vector `exp` and `pow` (8 lanes, plain C) used by the fast star setup: GCC-KNC `libknc_vmath`, derived from Arm optimized-routines. Licences: `vmath/LICENSE.gcc-knc`, `vmath/native/**/LICENSE`, provenance `vmath/PROVENANCE.md`. |
| `patches/` | Every patch, for reading (they are already applied in `upstream/`). `patches/README.md` names each one's class and option. |
| `sources.mk`, `Makefile`, `build.sh` | The build. |
| `cases/`, `expected/`, `check.sh` | Three test cases and their stock 1.96 likelihoods (all eight values). |

## Requirements

GCC with OpenMP (any recent version; ours was 14.4), GNU make, bash, coreutils. No CMake. x86-64 only.

## Build and check

```bash
./build.sh -j8          # build/release/ (fast), build/exact/ (no vector star setup), build/stock/ (speed-ups off)
./check.sh              # core-small: PASS if all eight likelihoods equal stock 1.96
./check.sh core-small real-steps 40k-steps
PROFILE=exact ./check.sh core-small     # every speed-up except the guarded vector star setup
PROFILE=stock ./check.sh core-small     # the speed-ups-off build, for a timing comparison
```

Expected output of `./check.sh` on a correct build:

```text
PASS core-small: all eight likelihoods equal stock 1.96 (release build, 8 threads, ... s)
```

The comparison is exact (the printed decimal strings, 15 to 18 significant digits). Any difference is a
failure: report it with your compiler version and flags.

`release` is the fast build shipped for Windows. Its star setup uses vector `exp`/`pow` that are not correctly
rounded, with a guard that recomputes every close decision with the original scalar code: identical results
were measured on every input tried, but this is not a proof. `exact` leaves that one speed-up out and is exact
by construction (slower star setup). `stock` turns every speed-up off.

Rules that keep the results exact:

- Do not add `-march=native` or any `-m` ISA flag, `-ffast-math`, `-ffp-contract=fast`, `-Ofast`,
  `-funsafe-math-optimizations`. The build uses `-ffp-contract=off -fno-math-errno` and baseline x86-64 (SSE2).
- Keep the `-D` options as they are: they select which speed-ups are compiled in.

## Windows (Cygwin) BOINC executable

This is how the shipped `milkyway_nbody_1.96_x86_64_exact_fast.exe` is built (the project built it with its own
makefile from the same sources, `-D` set and flags; this kit's `BOINC_SRC` path compiles the same files). In a
Cygwin shell with `gcc`, `g++`, `make`, `patch` and `git` (we used Cygwin 3.6.11, GCC 14.4.0):

```bash
git clone --depth 1 --branch client_release/8.2/8.2.8 https://github.com/BOINC/boinc.git boinc-8.2.8
git -C boinc-8.2.8 rev-parse HEAD      # must print @BOINC_PIN@
patch -d boinc-8.2.8 -p1 < patches/boinc/cygwin-win32.patch
make -j8 PROFILE=release BOINC_SRC=$PWD/boinc-8.2.8     # -O3; build/release-boinc/ (BOINC library first)
objcopy --strip-debug build/release-boinc/milkyway_nbody.exe milkyway_nbody_1.96_x86_64_exact_fast.exe
```

The executable needs the Cygwin DLLs it imports beside it (`objdump -p` lists them: `cygwin1.dll`,
`cyggcc_s-seh-1.dll`, `cyggomp-1.dll`, `cygstdc++-6.dll`, and through the latter `cygintl-8.dll` and
`cygiconv-2.dll`, from the Cygwin `bin` directory). Run without BOINC it works in standalone mode and writes its
results to `stderr.txt` in the working directory. `./build.sh -j8 BOINC_SRC=$PWD/boinc-8.2.8` builds all three
profiles this way into `build/<profile>-boinc/`, and `./check.sh` checks them (it uses
`build/<profile>-boinc/` when `build/<profile>/` does not exist, or `BUILD_DIR=build/release-boinc ./check.sh`). The shipped build also passed
`-ffile-prefix-map` options (only file-name strings differ) and was stripped with the `objcopy` line above, so a
rebuild is not expected to be byte-identical; the likelihoods must be.

## BOINC application on Linux (untested)

To run under BOINC you need the BOINC 8.2.8 application libraries (`client_release/8.2/8.2.8`, commit
`@BOINC_PIN@`). Build them from a BOINC checkout:

```bash
./_autosetup && ./configure --disable-client --disable-server --disable-manager && make
```

then `./build.sh -j8 BOINC_DIR=/path/to/boinc`. The program then reads `--nthreads` and inputs as the stock
app does. `boinc/app_info.xml.linux-example` is an anonymous-platform file for Linux
(`x86_64-pc-linux-gnu`, app `milkyway_nbody`, version 196, plan class `mt`). The Windows build of this kit
was tested only under our fake BOINC client, and no Linux BOINC build was compiled or run.
