/* S13-16 libgomp micro-benchmark: what one OpenMP construct costs at a given team size.
 *
 * Self-contained (no MilkyWay code). Build for the card:
 *   k1om-mpss-linux-gcc -O2 -fopenmp s13_16_omp_overhead.c -o omp_overhead.mic
 * Run with the team and wait policy under test, for example
 *   OMP_NUM_THREADS=240 OMP_WAIT_POLICY=passive ./omp_overhead.mic
 * Output: one line per construct,
 *   OMPBENCH label=L threads=T wait=W construct=NAME us=MEDIAN min=MIN max=MAX ops=K
 * (L is the OMPBENCH_LABEL environment value, a free tag for the placement under test)
 * where us is wall microseconds per operation seen by the master thread (median of 7 trials of K ops).
 *
 * The bodies are tiny on purpose: N=40000 doubles (the size of the MilkyWay 40k task, one element
 * per body) with one multiply-add per element, so a loop's time is almost all fork, schedule and
 * join. serial_* lines give the same body on one thread for comparison.
 */
#include <omp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define N 40000
#define TRIALS 7

static double a[N], b[N];
static volatile double sink;

static int cmp(const void *x, const void *y)
{
    double p = *(const double *)x, q = *(const double *)y;
    return (p > q) - (p < q);
}

static void report(const char *name, double *trial_us, int ops)
{
    const char *wait = getenv("OMP_WAIT_POLICY"), *label = getenv("OMPBENCH_LABEL");
    qsort(trial_us, TRIALS, sizeof *trial_us, cmp);
    printf("OMPBENCH label=%s threads=%d wait=%s construct=%s us=%.3f min=%.3f max=%.3f ops=%d\n",
           label && *label ? label : "-", omp_get_max_threads(), wait && *wait ? wait : "default", name,
           trial_us[TRIALS / 2], trial_us[0], trial_us[TRIALS - 1], ops);
    fflush(stdout);
}

/* Dependent scalar chain on the calling thread; about 'n' multiply-adds. */
static double chain(long n)
{
    double x = 1.0;
    long i;
    for (i = 0; i < n; ++i)
        x = x * 0.999999 + 1e-9;
    return x;
}

static void busy_wait_us(double us)
{
    double end = omp_get_wtime() + us * 1e-6;
    while (omp_get_wtime() < end)
        ;
}

#define MEASURE(name, ops, body) do { \
        double t_[TRIALS]; int r_; \
        for (r_ = 0; r_ < TRIALS; ++r_) { \
            double t0_ = omp_get_wtime(); int k_; \
            for (k_ = 0; k_ < (ops); ++k_) { body; } \
            t_[r_] = (omp_get_wtime() - t0_) * 1e6 / (ops); \
        } \
        report(name, t_, ops); \
    } while (0)

int main(int argc, char **argv)
{
    int scale = argc > 1 ? atoi(argv[1]) : 1;
    int k, i;
    long chain_n = 200000;
    double before[TRIALS];

    if (scale < 1)
        scale = 1;
    for (i = 0; i < N; ++i) {
        a[i] = i * 1e-3;
        b[i] = 1.0 / (i + 1);
    }
    /* Serial reference work before any team exists (no spinning siblings). */
    for (k = 0; k < TRIALS; ++k) {
        double t0 = omp_get_wtime();
        sink = chain(chain_n);
        before[k] = (omp_get_wtime() - t0) * 1e6;
    }
    report("serial_chain_before_team", before, 1);
    MEASURE("serial_loop_n40000", 20 * scale,
            for (i = 0; i < N; ++i) a[i] = a[i] * 0.5 + b[i]);

    MEASURE("parallel_empty", 500 * scale,
            _Pragma("omp parallel") { sink = 0; });
    MEASURE("parallel_for_static_n40000", 500 * scale,
            _Pragma("omp parallel for schedule(static)")
            for (i = 0; i < N; ++i) a[i] = a[i] * 0.5 + b[i]);
    MEASURE("parallel_for_dynamic4_n40000", 100 * scale,
            _Pragma("omp parallel for schedule(dynamic, 4)")
            for (i = 0; i < N; ++i) a[i] = a[i] * 0.5 + b[i]);
    MEASURE("parallel_for_guided4_n40000", 200 * scale,
            _Pragma("omp parallel for schedule(guided, 4)")
            for (i = 0; i < N; ++i) a[i] = a[i] * 0.5 + b[i]);
    MEASURE("parallel_for_dynamic1_n240", 500 * scale,
            _Pragma("omp parallel for schedule(dynamic, 1)")
            for (i = 0; i < 240; ++i) a[i] = a[i] * 0.5 + b[i]);
    {
        double m;
        MEASURE("parallel_for_reduction_max_n40000", 500 * scale,
                m = 0;
                _Pragma("omp parallel for schedule(static) reduction(max: m)")
                for (i = 0; i < N; ++i) { if (b[i] > m) m = b[i]; }
                sink = m);
    }

    /* Constructs inside one region: no fork/join per operation. Timed by the master;
     * every thread runs the same count, so the master's time is the per-op cost. */
    {
        double t[TRIALS];
        int r, ops = 2000 * scale;
        const char *names[] = {"barrier", "for_static_n40000_in_region", "for_dynamic4_n40000_in_region",
                               "single_in_region", "critical_in_region", "for_static_nowait_n40000_in_region"};
        int c;
        for (c = 0; c < 6; ++c) {
            int cops = c == 2 ? ops / 10 : ops;
            for (r = 0; r < TRIALS; ++r) {
                double t0 = 0;
                #pragma omp parallel private(k, i)
                {
                    #pragma omp barrier
                    #pragma omp masked
                    t0 = omp_get_wtime();
                    for (k = 0; k < cops; ++k) {
                        switch (c) {
                        case 0: {
                            #pragma omp barrier
                            } break;
                        case 1:
                            #pragma omp for schedule(static)
                            for (i = 0; i < N; ++i) a[i] = a[i] * 0.5 + b[i];
                            break;
                        case 2:
                            #pragma omp for schedule(dynamic, 4)
                            for (i = 0; i < N; ++i) a[i] = a[i] * 0.5 + b[i];
                            break;
                        case 3:
                            #pragma omp single
                            sink = k;
                            break;
                        case 4:
                            #pragma omp critical
                            sink = sink + 1;
                            break;
                        default:
                            #pragma omp for schedule(static) nowait
                            for (i = 0; i < N; ++i) a[i] = a[i] * 0.5 + b[i];
                            break;
                        }
                    }
                    #pragma omp barrier
                    #pragma omp masked
                    t[r] = (omp_get_wtime() - t0) * 1e6 / cops;
                }
            }
            report(names[c], t, cops);
        }
    }

    /* A region after serial master work: the team's spin policy decides whether the workers are
     * still spinning (cheap wake) or asleep in futex (expensive wake). */
    {
        static const double gaps_us[] = {100, 1000, 10000, 300000};
        static const char *names[] = {"region_after_gap_100us", "region_after_gap_1ms",
                                      "region_after_gap_10ms", "region_after_gap_300ms"};
        int g;
        for (g = 0; g < 4; ++g) {
            double t[TRIALS];
            int r;
            for (r = 0; r < TRIALS; ++r) {
                double t0;
                busy_wait_us(gaps_us[g]);
                t0 = omp_get_wtime();
                #pragma omp parallel
                { sink = 0; }
                t[r] = (omp_get_wtime() - t0) * 1e6;
            }
            report(names[g], t, 1);
        }
    }

    /* Serial master work right after a region: idle team members that share the master's core
     * keep spinning and take issue slots (KNC issues round-robin from its four contexts). */
    {
        double t[TRIALS];
        int r;
        for (r = 0; r < TRIALS; ++r) {
            double t0;
            #pragma omp parallel
            { sink = 0; }
            t0 = omp_get_wtime();
            sink = chain(chain_n);
            t[r] = (omp_get_wtime() - t0) * 1e6;
        }
        report("serial_chain_after_region", t, 1);
    }
    return 0;
}
