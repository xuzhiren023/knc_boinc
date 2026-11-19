/* Instrumentation, diagnostic translation units only (S13-07).
 * Body dump and hash, dSFMT state trace, wave counters and caller-thread wave
 * timers. Used on x86 and in the card's generation-only "stats" binaries. */
#include <omp.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
static FILE* s13_rng_file;    /* S13_RNG_TRACE: full dSFMT state after every body */
static FILE* s13_hash_file;   /* S13_RNG_HASHES: FNV-1a 64 of that state, 8 bytes per body */
static uint64_t s13_rng_hash = 1469598103934665603ULL;
static uint64_t s13_fnv(uint64_t hash, const void* data, size_t bytes)
{
    const unsigned char* p = (const unsigned char*)data;
    for (size_t i = 0; i < bytes; ++i) hash = (hash ^ p[i]) * 1099511628211ULL;
    return hash;
}
static double s13_capture_start(void)
{
    unsigned short parent;
    __asm__ volatile ("fnstcw %0" : "=m" (parent));
    int mismatch = 0;
    #pragma omp parallel reduction(+:mismatch)
    {
        unsigned short worker;
        __asm__ volatile ("fnstcw %0" : "=m" (worker));
        mismatch += worker != parent;
    }
    fprintf(stderr, "S13_X87_CW=%04x worker_mismatches=%d threads=%d\n", parent, mismatch, omp_get_max_threads());
    const char* name = getenv("S13_RNG_TRACE");
    if (name && !(s13_rng_file = fopen(name, "wb"))) abort();
    name = getenv("S13_RNG_HASHES");
    if (name && !(s13_hash_file = fopen(name, "wb"))) abort();
    return omp_get_wtime();
}
static void s13_rng_body(const dsfmt_t* state)
{
    if (!s13_rng_file && !s13_hash_file) return;   /* timing runs: no trace and no hash */
    s13_rng_hash = s13_fnv(s13_rng_hash, state->status, sizeof(state->status));
    s13_rng_hash = s13_fnv(s13_rng_hash, &state->idx, sizeof(state->idx));
    if (s13_hash_file) {
        uint64_t one = s13_fnv(s13_fnv(1469598103934665603ULL, state->status, sizeof(state->status)),
                               &state->idx, sizeof(state->idx));
        if (fwrite(&one, sizeof(one), 1, s13_hash_file) != 1) abort();
    }
    if (s13_rng_file && (fwrite(state->status, sizeof(state->status), 1, s13_rng_file) != 1 ||
                         fwrite(&state->idx, sizeof(state->idx), 1, s13_rng_file) != 1)) abort();
}
static unsigned long long s13_evaluated, s13_used, s13_waves, s13_replays, s13_hist[65];
static double s13_wave_seconds, s13_prep_seconds, s13_sum_seconds, s13_plan_seconds, s13_t0, s13_t1, s13_t2, s13_t3;
static void s13_plan_begin(void) { s13_t3 = omp_get_wtime(); }
static void s13_plan_end(void) { s13_plan_seconds += omp_get_wtime() - s13_t3; }
static void s13_wave_begin(int n)
{
    s13_evaluated += (unsigned)n; ++s13_waves; ++s13_hist[n < 64 ? n : 64];
    s13_t0 = omp_get_wtime(); s13_t1 = s13_t0;
}
static void s13_prep_end(void) { s13_t1 = omp_get_wtime(); }
static void s13_nodes_end(void) { s13_t2 = omp_get_wtime(); }
static void s13_wave_end(void)
{
    double now = omp_get_wtime();
    s13_wave_seconds += now - s13_t0; s13_prep_seconds += s13_t1 - s13_t0; s13_sum_seconds += now - s13_t2;
}
/* Seven binary64 fields per body after both center-of-mass corrections. */
static void s13_capture_end(double start, unsigned int count,
                            const real* x, const real* y, const real* z,
                            const real* vx, const real* vy, const real* vz, const real* mass)
{
    double seconds = omp_get_wtime() - start;
    uint64_t hash = 1469598103934665603ULL;
    const char* path = getenv("S8_INITIAL_BODIES");
    FILE* out = path ? fopen(path, "wb") : NULL;
    if (path && !out) abort();
    for (unsigned int i = 0; i < count; ++i)
    {
        real row[7] = {x[i], y[i], z[i], vx[i], vy[i], vz[i], mass[i]};
        hash = s13_fnv(hash, row, sizeof(row));
        if (out && fwrite(row, sizeof(real), 7, out) != 7) abort();
    }
    if (out && fclose(out)) abort();
    int traced = s13_rng_file || s13_hash_file;
    if (s13_rng_file && fclose(s13_rng_file)) abort();
    if (s13_hash_file && fclose(s13_hash_file)) abort();
    fprintf(stderr, "S13_BODY_HASH=%016llx bodies=%u\n", (unsigned long long)hash, count);
    fprintf(stderr, "S13_RNG_HASH=%016llx traced=%d record_bytes=%lu\n", (unsigned long long)s13_rng_hash, traced,
        (unsigned long)(sizeof(((dsfmt_t*)0)->status) + sizeof(((dsfmt_t*)0)->idx)));
    fprintf(stderr, "S13_COUNTS evaluated=%llu used=%llu wasted=%llu waves=%llu replays=%llu wave_seconds=%.6f prep_seconds=%.6f sum_seconds=%.6f plan_seconds=%.6f\n",
        s13_evaluated, s13_used, s13_evaluated - s13_used, s13_waves, s13_replays, s13_wave_seconds, s13_prep_seconds, s13_sum_seconds, s13_plan_seconds);
    fprintf(stderr, "S13_WAVE_HIST");
    for (int i = 1; i < 65; ++i) if (s13_hist[i]) fprintf(stderr, " %d=%llu", i, s13_hist[i]);
    fprintf(stderr, "\nS8_GENERATION_SECONDS=%.9f\n", seconds);
    if (getenv("S8_GENERATION_ONLY")) exit(0);
}
/* knc-twin input capture (S13_NODE_DUMP builds only): the real arguments and
 * results of eight full node blocks, after 2,000 waves, then exit. */
#ifdef S13_NODE_DUMP
static void s13_node_dump(const real* x, size_t lanes, const Dwarf* a, const Dwarf* b, real energy, int dark, const real* f)
{
    #pragma omp critical(s13_node_dump_lock)
    {
        static int records;
        static FILE* out;
        if (s13_waves >= 2000 && lanes == 8 && records < 8)
        {
            long long flag = dark, size = sizeof(Dwarf);
            if (!out)
            {
                if (!(out = fopen(getenv("S13_NODE_DUMP_FILE"), "wb"))) abort();
                fwrite(&size, sizeof(size), 1, out); fwrite(a, sizeof(*a), 1, out); fwrite(b, sizeof(*b), 1, out);
            }
            fwrite(x, sizeof(real), 8, out); fwrite(&energy, sizeof(real), 1, out);
            fwrite(&flag, sizeof(flag), 1, out); fwrite(f, sizeof(real), 8, out);
            if (++records == 8)
            {
                fclose(out);
                fprintf(stderr, "S13_NODE_DUMP records=8 dwarf_bytes=%lld\n", size);
                exit(0);
            }
        }
    }
}
#else
#define s13_node_dump(x, lanes, a, b, energy, dark, f) ((void)0)
#endif
/* The kernel choice of src/nbody_df_ahead.h, restated for the hooks below. */
#if defined(NBODY_DF_HOIST) && NBODY_DF_HOIST
#define S13_KERNEL(x, lanes, a, b, energy, dark, f) do { \
        if (d8_hoist.model == (b)) df8h_nodes(x, lanes, a, b, energy, dark, f); \
        else df8_nodes(x, lanes, a, b, energy, dark, f); } while (0)
#else
#define S13_KERNEL(x, lanes, a, b, energy, dark, f) df8_nodes(x, lanes, a, b, energy, dark, f)
#endif
/* Node-block cost by kind (S13_NODE_CLASS builds only). A block is "cut" when
 * a stencil sample of any lane lies beyond the dark component's cutoff radius
 * (the pow/exp/incomplete-gamma branch of the cored potential and density),
 * else "inner" (log, atan and algebra only). Per-thread wall time, summed. */
static struct { double seconds[2]; unsigned long long calls[2], checked; char pad[24]; } s13_class[512];
#if defined(S13_NODE_CLASS)
#define s13_df8(x, lanes, a, b, energy, dark, f) do { \
        int kind = 0; double t = omp_get_wtime(); \
        S13_KERNEL(x, lanes, a, b, energy, dark, f); \
        t = omp_get_wtime() - t; \
        for (size_t lane = 0; lane < (lanes); ++lane) if ((b)->rcut != 0.0 && (x)[lane] + 0.002 > (b)->rcut) kind = 1; \
        s13_class[omp_get_thread_num()].seconds[kind] += t; ++s13_class[omp_get_thread_num()].calls[kind]; \
    } while (0)
#elif defined(S13_HOIST_CHECK)
/* Every block through both kernels; all result bits must agree. */
#define s13_df8(x, lanes, a, b, energy, dark, f) do { \
        real reference[8]; \
        df8_nodes(x, lanes, a, b, energy, dark, reference); \
        S13_KERNEL(x, lanes, a, b, energy, dark, f); \
        if (memcmp(reference, f, (lanes) * sizeof(real))) { \
            fprintf(stderr, "S13_HOIST_CHECK MISMATCH x0=%a energy=%a dark=%d lanes=%d\n", (x)[0], (double)(energy), (int)(dark), (int)(lanes)); \
            abort(); } \
        ++s13_class[omp_get_thread_num()].checked; \
    } while (0)
#else
#define s13_df8(x, lanes, a, b, energy, dark, f) do { S13_KERNEL(x, lanes, a, b, energy, dark, f); s13_node_dump(x, lanes, a, b, energy, dark, f); } while (0)
#endif
static void s13_class_report(void)
{
    double seconds[2] = {0, 0}; unsigned long long calls[2] = {0, 0}, checked = 0;
    for (int t = 0; t < 512; ++t) {
        for (int k = 0; k < 2; ++k) { seconds[k] += s13_class[t].seconds[k]; calls[k] += s13_class[t].calls[k]; }
        checked += s13_class[t].checked;
    }
    if (calls[0] + calls[1])
        fprintf(stderr, "S13_NODE_CLASS inner_blocks=%llu inner_seconds=%.6f cut_blocks=%llu cut_seconds=%.6f\n",
            calls[0], seconds[0], calls[1], seconds[1]);
    if (checked) fprintf(stderr, "S13_HOIST_CHECK blocks=%llu mismatches=0\n", checked);
}
