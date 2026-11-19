/* S13-07 reduced repro: how one "wave" of star setup hands work to an OpenMP team.
 *
 * A wave is n independent jobs (integrals). Job j has count[j] blocks of equal
 * cost (count is known only after a short per-job preparation), and after its
 * blocks an ordered floating-point sum over the block results. The order of
 * the additions inside one job is fixed by the numerical contract; nothing
 * links two jobs.
 *
 *   wave_original  the release form (src/nbody_df_batch.h): the 60 four-thread
 *                  groups are dealt to the jobs (group g serves job g mod n),
 *                  each job's blocks are split among its own threads, and the
 *                  calling thread sums the jobs one after another once the
 *                  team has finished.
 *   wave_flat      the S13-07 form (src/nbody_df_ahead.h): the blocks of all
 *                  jobs are one list cut into equal contiguous shares in
 *                  thread order (what schedule(static) would do on a single
 *                  loop over all blocks), and the thread that finishes a
 *                  job's last block sums that job inside the team.
 *
 * Both return the same bits. What changes is the span: the largest number of
 * blocks any thread executes, and whether n sums run in series or side by side.
 * The compiler/runtime side of this: (1) a loop nest `for j / for block <
 * count[j]` with run-time inner trip counts has no collapse(2) in OpenMP, so
 * the balanced static split has to be written by hand with a prefix sum;
 * (2) the serial sum loop after the region is a loop over independent jobs
 * whose only dependence is "job j's blocks are complete"; expressing that needs
 * a task dependence or a per-job completion count, not a barrier.
 *
 * Host: gcc -O2 -fopenmp -ffp-contract=off -DS13_07_MAIN probes/s13_07_wave_schedule.c && ./a.exe
 * Card (compile check): k1om-mpss-linux-gcc -O2 -march=knc -fopenmp -ffp-contract=off -c probes/s13_07_wave_schedule.c */
#include <omp.h>
#include <stddef.h>
#define JOBS 32
#define MAXBLOCKS 64

/* Stand-in for one block of node evaluations (the real one costs about 80
 * scalar library calls); deterministic in (job, block). */
static double block_value(int job, size_t block)
{
    double x = 1.0 + (double)job * 0.125 + (double)block * 0.015625;
    return x / (1.0 + x * x);
}

static double job_sum(const double* value, size_t count)
{
    double sum = 0.0;
    for (size_t i = 0; i < count; ++i) sum = sum + 0.55555555555 * value[i] * 0.5;
    return sum;
}

void wave_original(int n, const size_t* count, double value[][MAXBLOCKS], double* out, size_t* most)
{
    size_t largest = 0;
    #pragma omp parallel reduction(max:largest)
    {
        int tid = omp_get_thread_num(), nt = omp_get_num_threads();
        size_t done = 0;
        for (int j = 0; j < n; ++j) {
            size_t lo = 0, hi = 0;
            int worker, workers;
            if (nt < 4 || nt % 4) { worker = tid; workers = nt; }
            else {
                int cores = nt / 4, core = tid / 4, lane = tid % 4;
                if (cores < n) { if (j % cores != core) continue; worker = lane; workers = 4; }
                else { if (core % n != j) continue; worker = (core / n) * 4 + lane; workers = ((cores - 1 - j) / n + 1) * 4; }
            }
            lo = count[j] * worker / workers; hi = count[j] * (worker + 1) / workers;
            for (size_t b = lo; b < hi; ++b) value[j][b] = block_value(j, b);
            done += hi - lo;
        }
        largest = done;
    }
    for (int j = 0; j < n; ++j) out[j] = job_sum(value[j], count[j]);
    *most = largest;
}

void wave_flat(int n, const size_t* count, double value[][MAXBLOCKS], double* out, size_t* most)
{
    long left[JOBS];
    size_t first[JOBS + 1], total = 0, largest = 0;
    for (int j = 0; j < n; ++j) { first[j] = total; total += count[j]; left[j] = (long)count[j]; }
    first[n] = total;
    #pragma omp parallel reduction(max:largest)
    {
        int tid = omp_get_thread_num(), nt = omp_get_num_threads();
        size_t lo = total * (size_t)tid / (size_t)nt, hi = total * ((size_t)tid + 1) / (size_t)nt;
        int j = 0;
        largest = hi - lo;
        while (lo < hi) {
            while (lo >= first[j + 1]) ++j;
            size_t end = hi < first[j + 1] ? hi : first[j + 1];
            for (size_t g = lo; g < end; ++g) value[j][g - first[j]] = block_value(j, g - first[j]);
            if (__atomic_sub_fetch(&left[j], (long)(end - lo), __ATOMIC_SEQ_CST) == 0)
                out[j] = job_sum(value[j], count[j]);
            lo = end;
        }
    }
    *most = largest;
}

#ifdef S13_07_MAIN
#include <stdio.h>
#include <string.h>
int main(void)
{
    static double v1[JOBS][MAXBLOCKS], v2[JOBS][MAXBLOCKS];
    double a[JOBS], b[JOBS];
    size_t count[JOBS];
    int bad = 0;
    omp_set_dynamic(0);
    /* Team sizes: the card's 240 threads (oversubscribed on a host; only the
     * split is examined) and the host test size. Wave sizes: 6, 8, 12 are the
     * release's; 14 and 17 are typical of S13-07. 41 or 42 blocks per job. */
    static const int teams[] = {240, 8}, waves[] = {6, 8, 12, 14, 17, 24};
    for (int t = 0; t < 2; ++t) for (int w = 0; w < 6; ++w) {
        int n = waves[w];
        size_t m1, m2, total = 0;
        for (int j = 0; j < n; ++j) { count[j] = 41 + (size_t)(j & 1); total += count[j]; }
        omp_set_num_threads(teams[t]);
        wave_original(n, count, v1, a, &m1);
        wave_flat(n, count, v2, b, &m2);
        int same = !memcmp(a, b, (size_t)n * sizeof(double));
        bad |= !same;
        printf("threads %3d jobs %2d blocks %4lu: largest per-thread share original %2lu, flat %2lu; serial sums original %2d, flat 1; results %s\n",
               teams[t], n, (unsigned long)total, (unsigned long)m1, (unsigned long)m2, n, same ? "identical" : "DIFFERENT");
    }
    return bad;
}
#endif
