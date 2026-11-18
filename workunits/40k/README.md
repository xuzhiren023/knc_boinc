# Offline 40k core-fitting baseline

`params.lua` is the unmodified project file
`EMD_v196_OCS_north_orbit_core_fitting_40k_bodies.lua`. The observed histogram
is `OCS_data_2025_north_194.hist`. From this directory, the real task ending
in `_160989` has the following command line (substitute your application path).

```bash
milkyway_nbody -f params.lua -h OCS_data_2025_north_194.hist --seed 133385385 -np 14 -p \
  4.3299 1 0.122833 0.421507 2.68263 0.00869636 45.7938 15.7276 \
  -214.591 108.515 182.023 348831 2.33257 2.38195
```

The forward evolution takes **54,644 steps** for these arguments. Both this
task and 110k task 117676 use two components and the same timestep rule.
For light/dark scale lengths `r_l, r_d` and masses `M_l, M_d`, Lua estimates
each component's mass inside the other scale radius as
`M_enc,i(r) = M_i * r^3 / (r_l^2 + r_d^2)^(3/2)`. It takes the smaller of
`r_l^3 / (M_l + M_enc,d(r_l))` and `r_d^3 / (M_d + M_enc,l(r_d))`, then
sets `dt = 0.01 * sqrt((4*pi/3) * min_ratio)`. The best-likelihood window
extends the input evolve time by a factor of 1.02. NBodyCtx rounds the number
of steps up and adjusts the integrated timestep to `timeEvolve / nStep`.

| Full task | Light / dark radius (kpc) | Light / dark mass (sim units) | Limiting component | Requested timestep (Gyr) | Extended evolve time (Gyr) | Steps |
| --- | --- | --- | --- | ---: | ---: | ---: |
| 40k, 160989 arguments | 0.122833 / 0.168581 | 2.68263 / 305.79471 | Dark | 0.00008082366034 | 4.416498 | 54,644 |
| 110k, 117676 arguments | 0.386382 / 1.493274 | 1.74668 / 39.76533 | Light | 0.003191804223 | 5.0046504 | 1,568 |

The concentrated, massive dark component makes the 40k timestep 39.5 times
shorter. The shorter evolve time reduces the net step-count ratio to 34.85.
Particle count does not enter this timestep rule.

## Short host and card case

`../40k-steps/params.lua` adds one assignment immediately before `revOrbTime`:

```lua
evolveTime = 128 * get_timestep() / (2.0 - best_like_start)
```

The original best-likelihood extension then gives 128 steps (0.01034543 Gyr)
plus the initial gravity map. As in `real-steps`, the reverse orbit shortens
consistently. The mixed-dwarf generator still sets up all 5,000 light and
35,000 dark bodies with the same component parameters and fixed internal seed
34086709. The shorter orbit changes the bulk initial position and velocity.
The stock-equivalent run supplies eight likelihood tags for run-to-run
regression checks. Scientific interpretation requires the full task duration.
[Shortened reference](../40k-steps/reference.txt)
Use this directory's observed histogram for both Lua files.

In the ticket worktree, with the pinned patched sources present, run from the
repository root. The scripts build and run sequentially, using eight host
threads. Each host invocation needs a fresh run directory under `runs/40k-steps`.

```bash
for variant in stock release profile; do
    bash scripts/build-40k-steps.sh x86 "$variant" && bash scripts/run-40k-steps.sh "$variant" || exit 1
done
cyg=/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin
"$cyg/python3.12" tests/test_40k_steps.py
"$cyg/python3.12" scripts/profile-40k-steps.py runs/40k-steps/profile/stderr.txt --threads 8
```

The stock-equivalent build uses the pinned standalone 1.96 source and default
x86 make options. The release uses `config/release.env`. The profile adds
`PHASE_TIMERS=1 WALK_PROFILE=1`. The phase switch also enables tree subphase
timers. All three runs start fresh with a 120-second checkpoint interval and
5-second snapshots. The profile reports snapshot and checkpoint costs on the
compute host. BOINC polling and transfers are outside this offline measurement.

The lead can rebuild either staged K1OM binary with
`bash scripts/build-40k-steps.sh card release` and
`bash scripts/build-40k-steps.sh card profile`. In a booked window,
`bash scripts/card-40k-steps.sh` runs both on 240 threads, checks their eight
tags and prints the split. Receipts and logs go to `runs/card/40k-steps/`.
For planning, 960 s setup plus 4,260 s × 128 / 54,644 gives **about 970 s**
for release before staging. Allow extra time for instrumentation and transfer.
The rate comes from task 153768 and the step count from task 160989.
