#ifndef NBODY_WALK_ORDER_H
#define NBODY_WALK_ORDER_H
/* Performance: change only target order. Original nodes and force slots stay put. */
#ifndef NBODY_WALK_ORDER
#define NBODY_WALK_ORDER 0
#endif
#if NBODY_WALK_ORDER && (NBODY_VECTOR_GRAVITY || NBODY_WALK_LAYOUT)
#error WALK_ORDER requires scalar gravity and the original tree layout
#endif
#if NBODY_WALK_PACKET && (NBODY_VECTOR_GRAVITY || NBODY_WALK_LAYOUT)
#error WALK_PACKET requires the original threaded tree and its own gravity worker
#endif
#if NBODY_WALK_ORDER || NBODY_WALK_PACKET
static int* nbWalkOrder(const NBodyCtx* ctx, const NBodyState* st)
{
    const NBodyNode* q;
    int used = 0;
    int* order;
    /* A Lua closure may have side effects depending on its call order. */
    if (ctx->potentialType == EXTERNAL_POTENTIAL_CUSTOM_LUA) return NULL;
    order = mwMalloc(st->nbody * sizeof(*order));
    for (q = (const NBodyNode*)st->tree.root; q; q = isCell(q) ? More(q) : Next(q)) {
        if (!isCell(q)) {
            ptrdiff_t index = (const Body*)q - st->bodytab;
            if (index < 0 || index >= st->nbody || used >= st->nbody) abort();
            order[used++] = (int)index;
        }
    }
    /* Massless targets are absent from the tree. Preserve their calculation
     * and every unusual/incomplete tree case by retaining generation order. */
    if (used != st->nbody) { free(order); return NULL; }
    return order;
}
#ifndef NBODY_SERIAL_GAPS
#define NBODY_SERIAL_GAPS 0
#endif
#if (NBODY_SERIAL_GAPS & 1) && NBODY_TREE_VARIANT == 5
/* S13-17 Performance (SERIAL_GAPS bit 1): the order listed while the tree was threaded (nbody_tree.c),
 * owned by the tree pool; otherwise the serial chase above. Same indices in the same order. */
const int* nbTreeWalkOrder(const NBodyState* st);
static int* nbWalkOrderFast(const NBodyCtx* ctx, const NBodyState* st, int* owned)
{
    const int* fused;
    *owned = 1;
    if (ctx->potentialType == EXTERNAL_POTENTIAL_CUSTOM_LUA) return NULL;
    fused = nbTreeWalkOrder(st);
    if (fused) { *owned = 0; return (int*) fused; }
    return nbWalkOrder(ctx, st);
}
#endif
#endif
#endif
