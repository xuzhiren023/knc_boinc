/* S13-17 repro for GCC-KNC (class B): a serial loop = an expensive per-element map through out-of-line
 * pure functions + a cheap in-order accumulation into bins. Splitting it into a parallel map and the
 * unchanged serial accumulation is bit-exact (each mapped value is a function of its own inputs; the
 * sums keep their order). The application (MilkyWay@home N-body histogram, 20k-40k bodies per call)
 * spent about 170 ms per call on one KNC thread in the map.
 *
 * The compiler cannot do it today: the callees live in another translation unit (no purity known
 * without LTO or __attribute__((const))), and even with purity GCC's loop distribution + autopar
 * (-ftree-loop-distribution -ftree-parallelize-loops=N) must split the loop and keep the reduction
 * serial. Build and look at what GCC decides:
 *   k1om-mpss-linux-gcc -O3 -march=knc -fopenmp -ftree-parallelize-loops=240 -fopt-info-loop-all \
 *       -c probes/s13_17_hist_map.c
 *   (and with -DPURE to declare the callees __attribute__((const)))
 * Hand version: MAP_PARALLEL=1 (what SERIAL_GAPS bit 4 does in nbody_histogram.c).
 */
#include <math.h>
#include <stdlib.h>
#ifdef PURE
#define ATTR __attribute__((const))
#else
#define ATTR
#endif
typedef struct { double x, y, z, vx, vy, vz, mass; int type, id; } Body;   /* 64+ byte records */

/* Out-of-line in the application (nbody_coordinates.c / nbody_mass.c). */
double sky_lambda(double x, double y, double z) ATTR;
double sky_beta(double x, double y, double z) ATTR;
double los_velocity(double x, double y, double z, double vx, double vy, double vz) ATTR;

void histogram(const Body* b, int n, double lambda0, double width, int bins,
               unsigned* count, double* sum, double* sq, double* pre)
{
    int i;
#if MAP_PARALLEL
    #pragma omp parallel for schedule(static)
    for (i = 0; i < n; ++i) {
        if (b[i].type < 0) continue;
        pre[3 * i] = sky_lambda(b[i].x, b[i].y, b[i].z);
        pre[3 * i + 1] = sky_beta(b[i].x, b[i].y, b[i].z);
        pre[3 * i + 2] = los_velocity(b[i].x, b[i].y, b[i].z, b[i].vx, b[i].vy, b[i].vz);
    }
#else
    (void) pre;
#endif
    for (i = 0; i < n; ++i) {
        double l, beta, v, f;
        if (b[i].type < 0) continue;
#if MAP_PARALLEL
        l = pre[3 * i]; beta = pre[3 * i + 1]; v = pre[3 * i + 2];
#else
        l = sky_lambda(b[i].x, b[i].y, b[i].z);
        beta = sky_beta(b[i].x, b[i].y, b[i].z);
        v = los_velocity(b[i].x, b[i].y, b[i].z, b[i].vx, b[i].vy, b[i].vz);
#endif
        f = floor((l - lambda0) / width);
        if (f >= 0.0 && f < (double) bins && fabs(beta) < 2.5) {
            int k = (int) f;
            count[k]++;
            sum[k] += v;                /* order of these sums is the result contract */
            sq[k] += v * v;
        }
    }
}
