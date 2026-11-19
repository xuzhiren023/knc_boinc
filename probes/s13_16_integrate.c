/* S13-16 reduced repro for GCC-KNC: the per-step leapfrog update of an N-body code (MilkyWay@home
 * nbody advancePosVel), with the application's array-of-structures layout. No MilkyWay code.
 *
 *   k1om-mpss-linux-gcc -O3 -march=knc -fopenmp -ffp-contract=off -fno-math-errno \
 *       -fopt-info-vec-missed -S s13_16_integrate.c
 *
 * What to look at (GCC-KNC 16.2.0-4, -O3): the loop stays scalar x87 (fldl/faddl/fmul/fstpl),
 * unrolled by 2, and carries about 13 vprefetch0/vprefetch1 per body (24 per two bodies) for
 * 43 instructions per body in total. Each thread owns 40000/240 = 167 bodies per step, which sit in its
 * core's L2 from the previous force pass. knc-twin (core scale, 4 contexts, L1-resident scenario)
 * predicts the loop issue-bound at 42.0 cycles/body, 29.0 with the prefetches removed (-31%).
 * Questions for the compiler: (1) prefetch insertion for a short, L2-resident trip (could use the
 * trip count per thread under schedule(static) and the reuse from the previous loop); (2) a vector
 * form: 3 doubles at a 96-byte stride (gather/scatter or masked 4-lane loads) vs scalar x87.
 * The arithmetic order must stay as written (-ffp-contract=off, no reassociation): the result is
 * compared bit for bit with the stock application.
 */
typedef struct { double x, y, z, w; } vec4;          /* mwvector: 32 bytes */
typedef struct {
    vec4 pos;                                         /* node: position */
    void *next;
    double mass;
    double rcrit2;
    short type;
    int id;
    vec4 vel;                                         /* 96 bytes per body */
} __attribute__((aligned(32))) Body;

void advance_pos_vel(Body *restrict bodies, const vec4 *restrict accs, int n, double dt, vec4 acc_i)
{
    double dt_half = 0.5 * dt;
    int i;
#pragma omp parallel for schedule(static)
    for (i = 0; i < n; ++i) {
        Body *b = &bodies[i];
        b->vel.x += (accs[i].x + acc_i.x) * dt_half;
        b->vel.y += (accs[i].y + acc_i.y) * dt_half;
        b->vel.z += (accs[i].z + acc_i.z) * dt_half;
        b->pos.x += b->vel.x * dt;
        b->pos.y += b->vel.y * dt;
        b->pos.z += b->vel.z * dt;
    }
}
