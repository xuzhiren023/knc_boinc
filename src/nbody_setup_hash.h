/* S13-07 Instrumentation (SETUP_HASH=1, off by default): hashes of star setup in the shipped program.
 * Included only by nbody_mixeddwarf.c when NBODY_SETUP_HASH is nonzero. Reads the dSFMT state and the final body
 * arrays; changes no science state and draws no random number.
 *   rng:  FNV-1a 64 chained over the dSFMT state (status words, then idx) after every body;
 *   body: FNV-1a 64 over x, y, z, vx, vy, vz, mass of every body after both center-of-mass corrections.
 * Same definitions as tests/s13_setup_capture.h, so the line compares with the x86 exact scalar profile
 * (tests/references/s13-setup.json). With S8_GENERATION_ONLY set the program exits after printing. */
#ifndef NBODY_SETUP_HASH_H
#define NBODY_SETUP_HASH_H
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

static uint64_t nbSetupRngHash = 1469598103934665603ULL;

static uint64_t nbSetupFnv(uint64_t hash, const void* data, size_t bytes)
{
    const unsigned char* p = (const unsigned char*)data;
    for (size_t i = 0; i < bytes; ++i) hash = (hash ^ p[i]) * 1099511628211ULL;
    return hash;
}

static void nbSetupHashBody(const dsfmt_t* state)
{
    nbSetupRngHash = nbSetupFnv(nbSetupRngHash, state->status, sizeof(state->status));
    nbSetupRngHash = nbSetupFnv(nbSetupRngHash, &state->idx, sizeof(state->idx));
}

static void nbSetupHashEnd(unsigned int count, const real* x, const real* y, const real* z,
                           const real* vx, const real* vy, const real* vz, const real* mass)
{
    uint64_t hash = 1469598103934665603ULL;
    for (unsigned int i = 0; i < count; ++i)
    {
        real row[7] = {x[i], y[i], z[i], vx[i], vy[i], vz[i], mass[i]};
        hash = nbSetupFnv(hash, row, sizeof(row));
    }
    fprintf(stderr, "SETUP_HASH bodies=%u body=%016llx rng=%016llx\n", count,
            (unsigned long long)hash, (unsigned long long)nbSetupRngHash);
    fflush(stderr);
    nbSetupRngHash = 1469598103934665603ULL;
    if (getenv("S8_GENERATION_ONLY")) exit(0);
}
#endif
