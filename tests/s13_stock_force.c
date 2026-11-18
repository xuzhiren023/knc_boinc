/* Host proof executable only. Both included source files are pinned 1.96 blobs. */
#define nbMakeTree stockMakeTree
#define nbGravMap stockGravMap
#include "stock-nbody_tree.c"
#include "stock-nbody_grav.c"
#undef nbGravMap
#undef nbMakeTree

NBodyStatus __real_nbGravMap(const NBodyCtx*, NBodyState*);

NBodyStatus __wrap_nbGravMap(const NBodyCtx* ctx, NBodyState* st)
{
    static unsigned calls;
    if (calls < 2) {
        /* Independent cells, body threading links and output table. Copy only
         * the force inputs required by the three default-potential cases. */
        NBodyState ref = {0};
        size_t bytes = st->nbody * sizeof(Body);
        FILE* stream;
        if (ctx->potentialType != EXTERNAL_POTENTIAL_DEFAULT || ctx->criterion == Exact)
            mw_fail("Stock walk proof requires a built-in potential and a tree");
        ref.step = st->step;
        ref.nbody = st->nbody;
        ref.tree.rsize = st->tree.rsize;
        ref.previousForwardTime = st->previousForwardTime;
        ref.LMCpos = st->LMCpos;
        ref.bodytab = mwMallocA(bytes);
        memcpy(ref.bodytab, st->bodytab, bytes);
        ref.acctab = mwCallocA(ref.nbody, sizeof(*ref.acctab));
        if (stockGravMap(ctx, &ref) != NBODY_SUCCESS)
            mw_fail("Stock 1.96 force map failed");

        stream = fopen("stock-xyz.bin", calls == 0 ? "wb" : "ab");
        if (!stream) mw_fail("Cannot open stock force capture");
        for (int i = 0; i < ref.nbody; ++i) {
            const real xyz[] = {ref.acctab[i].x, ref.acctab[i].y, ref.acctab[i].z};
            if (fwrite(xyz, sizeof(xyz), 1, stream) != 1)
                mw_fail("Cannot write stock force capture");
        }
        if (fclose(stream)) mw_fail("Cannot close stock force capture");
        destroyNBodyState(&ref);
        ++calls;
    }
    return __real_nbGravMap(ctx, st);
}
