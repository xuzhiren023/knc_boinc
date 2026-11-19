/* S13-17 Instrumentation, proof builds only (WALK_PROOF=1, never in timing or release builds).
 * nbWalkOrderProof: the walk's target order must equal the serial threaded-tree chase of S10-07
 * (src/nbody_walk_order.h), every map; abort otherwise. NBODY_SERIAL_PROOF_LOG=path appends one
 * line per check so a test can count them.
 * nbLikelihoodProof: with NBODY_HIST_DUMP=path, appends every bin of every generated histogram and the
 * eleven likelihood components of each likelihood-window step, as raw bytes, for a byte comparison
 * between builds. */
#ifndef NBODY_SERIAL_PROOF_H
#define NBODY_SERIAL_PROOF_H
#ifndef NBODY_WALK_PROOF
#define NBODY_WALK_PROOF 0
#endif
#if NBODY_WALK_PROOF
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
__attribute__((unused)) static void nbSerialProofLog(const char* what, unsigned step, int ok)
{
    const char* path = getenv("NBODY_SERIAL_PROOF_LOG");
    FILE* f;
    if (!path) return;
    f = fopen(path, "a");
    if (!f) abort();
    fprintf(f, "%s step=%u %s\n", what, step, ok ? "identical" : "DIFFERENT");
    fclose(f);
}

#if NBODY_WALK_ORDER || NBODY_WALK_PACKET
static void nbWalkOrderProof(const NBodyCtx* ctx, const NBodyState* st, const int* order)
{
    const NBodyNode* q;
    int used = 0, ok = 1;
    int* serial;
    if (ctx->potentialType == EXTERNAL_POTENTIAL_CUSTOM_LUA) {
        ok = order == NULL;
    } else {
        serial = malloc(st->nbody * sizeof(*serial));
        if (!serial) abort();
        for (q = (const NBodyNode*) st->tree.root; q; q = isCell(q) ? More(q) : Next(q)) {
            if (!isCell(q)) {
                ptrdiff_t index = (const Body*) q - st->bodytab;
                if (index < 0 || index >= st->nbody || used >= st->nbody) abort();
                serial[used++] = (int) index;
            }
        }
        if (used != st->nbody) ok = order == NULL;
        else ok = order && !memcmp(order, serial, st->nbody * sizeof(*serial));
        free(serial);
    }
    nbSerialProofLog("WALK_ORDER_PROOF", st->step, ok);
    if (!ok) { fprintf(stderr, "WALK_ORDER_PROOF mismatch at step %u\n", st->step); abort(); }
}
#endif

__attribute__((unused)) static void nbLikelihoodProof(const MainStruct* histogram, const real* components, int count)
{
    const char* path = getenv("NBODY_HIST_DUMP");
    FILE* f;
    int i;
    if (!path || !histogram) return;
    f = fopen(path, "ab");
    if (!f) abort();
    for (i = 0; i < 8; ++i) {
        const NBodyHistogram* h = histogram->histograms[i];
        unsigned int nBin;
        if (!histogram->usage[i] || !h) continue;
        nBin = h->lambdaBins * h->betaBins;
        if (fwrite(&h->totalNum, sizeof(h->totalNum), 1, f) != 1 ||
            fwrite(&h->totalSimulated, sizeof(h->totalSimulated), 1, f) != 1 ||
            fwrite(&h->massPerParticle, sizeof(h->massPerParticle), 1, f) != 1 ||
            fwrite(h->data, sizeof(HistData), nBin, f) != nBin) abort();
    }
    if (components && fwrite(components, sizeof(real), count, f) != (size_t) count) abort();
    if (fclose(f)) abort();
}
#else
#define nbWalkOrderProof(ctx, st, order) ((void) 0)
#define nbLikelihoodProof(histogram, components, count) ((void) 0)
#endif
#endif
