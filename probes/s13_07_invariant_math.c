/* S13-07 reduced repro: math calls whose arguments are loop-invariant model
 * constants, inside the per-node loop of the MilkyWay star setup.
 *
 * Beyond a cutoff radius the potential of the dark component is (upstream
 * nbody_dwarf_potential.c, and src/nbody_df_vector8.h for eight lanes)
 *
 *   4 pi pcut * pow(rcut,-delta) * exp(rcut/rdecay) * pow(rdecay,delta+3)
 *     * ((gamma1 - G(delta+3, r/rdecay)) / r + G(delta+2, r/rdecay) / rdecay)
 *
 * where G(a,x) = exp(lgam(a)) * Q(a, x, exp(-x + a*log(x) - lgam(a))) is the
 * upper incomplete gamma function and lgam(a) costs two logs. Per evaluation
 * that is 13 library results, of which 7 depend on the model only (2 pow,
 * 1 exp, 2 lgam = 4 log counted once each here, 2 exp(lgam)), and log(x) is
 * computed twice with the same x. The star setup evaluates this at five
 * stencil samples of every quadrature node beyond the cutoff: 70% of the
 * eight-node blocks of a run contain such samples and take 96% of the node
 * time (x86, core-small).
 *
 *   nodes_original   the source shape. The model is read through a pointer
 *                    and results are stored through another double pointer.
 *   nodes_restrict   the same with `restrict` on both pointers (the one fact
 *                    the compiler lacks: the stores do not change the model).
 *   nodes_hoisted    the invariant results taken out of the loop by hand and
 *                    log(x) shared; products in the source order.
 *   block_lane_abi   the eight-lane form of the release: the vector math
 *                    library's lane entry points take pointers to raw words
 *                    and an active-lane mask that changes per block. Hoisting
 *                    here needs two more facts: the entry point is a pure
 *                    function of its inputs, and a lane's result does not
 *                    depend on the mask or on other lanes.
 *
 * All forms return the same bits: a pure function called with the same input
 * bits gives the same result, and the multiplications keep their order.
 *
 * Card build and evidence: bash scripts/s13-setup-twin.sh
 *   k1om-mpss-linux-gcc -O2 -march=knc -ffp-contract=off -fno-math-errno -S probes/s13_07_invariant_math.c
 *   then count the calls left inside each loop (the script prints them).
 * Host check: gcc -O2 -ffp-contract=off -fno-math-errno -DS13_07_MAIN probes/s13_07_invariant_math.c -lm && ./a.exe */
#include <math.h>
#include <stdint.h>
#include <stddef.h>
typedef struct { double rcut, rdecay, delta, pcut, gamma1; } Model;

/* The iteration part of the incomplete gamma function (series or continued
 * fraction, up to 100 steps). It is the variable work that must stay. */
extern double q_steps(double a, double x, double scaled) __attribute__((const));

static inline double lgam(double a)
{
    double tmp = a + 5.2421875;
    return (a + 0.5) * log(tmp) - tmp + log(2.5066282746310005 * (1.0 + 1.0 / (a + 1.0)) / a);
}

static inline double upper_gamma(double a, double x)
{
    double gln = lgam(a);
    return exp(gln) * q_steps(a, x, exp(-x + a * log(x) - gln));
}

void nodes_original(const Model* m, const double* r, double* out, size_t n)
{
    for (size_t i = 0; i < n; ++i)
        out[i] = 4.0 * M_PI * m->pcut * pow(m->rcut, -m->delta) * exp(m->rcut / m->rdecay) * pow(m->rdecay, m->delta + 3)
            * (((m->gamma1 - upper_gamma(m->delta + 3, r[i] / m->rdecay)) * (1.0 / r[i]))
            + (upper_gamma(m->delta + 2, r[i] / m->rdecay) * (1.0 / m->rdecay)));
}

void nodes_restrict(const Model* restrict m, const double* restrict r, double* restrict out, size_t n)
{
    for (size_t i = 0; i < n; ++i)
        out[i] = 4.0 * M_PI * m->pcut * pow(m->rcut, -m->delta) * exp(m->rcut / m->rdecay) * pow(m->rdecay, m->delta + 3)
            * (((m->gamma1 - upper_gamma(m->delta + 3, r[i] / m->rdecay)) * (1.0 / r[i]))
            + (upper_gamma(m->delta + 2, r[i] / m->rdecay) * (1.0 / m->rdecay)));
}

void nodes_hoisted(const Model* m, const double* r, double* out, size_t n)
{
    const double rcut = m->rcut, rdecay = m->rdecay, delta = m->delta, pcut = m->pcut, gamma1 = m->gamma1;
    const double pow_cut = pow(rcut, -delta), exp_cut = exp(rcut / rdecay), pow_decay = pow(rdecay, delta + 3);
    const double gln3 = lgam(delta + 3), gamma3 = exp(gln3), gln2 = lgam(delta + 2), gamma2 = exp(gln2);
    for (size_t i = 0; i < n; ++i) {
        double x = r[i] / rdecay, lx = log(x);
        double g3 = gamma3 * q_steps(delta + 3, x, exp(-x + (delta + 3) * lx - gln3));
        double g2 = gamma2 * q_steps(delta + 2, x, exp(-x + (delta + 2) * lx - gln2));
        out[i] = 4.0 * M_PI * pcut * pow_cut * exp_cut * pow_decay
            * (((gamma1 - g3) * (1.0 / r[i])) + (g2 * (1.0 / rdecay)));
    }
}

/* Lane ABI of libknc_vmath as used by src/nbody_df_vector8.h: inputs and the
 * result are arrays of eight raw IEEE words, `mask` selects the lanes. */
typedef double D8 __attribute__((vector_size(64)));
extern int lane_pow_8(const uint64_t* x, const uint64_t* y, unsigned mask, const uint64_t* passthrough, uint64_t* out);
extern int lane_exp_8(const uint64_t* x, unsigned mask, const uint64_t* passthrough, uint64_t* out);

void block_lane_abi(const Model* m, const D8* r, const unsigned* mask, D8* out, size_t blocks)
{
    for (size_t i = 0; i < blocks; ++i) {
        D8 zero = {0}, a, b, c;
        D8 rcut = zero + m->rcut, minus_delta = zero - m->delta, ratio = zero + m->rcut / m->rdecay;
        D8 rdecay = zero + m->rdecay, delta3 = zero + (m->delta + 3);
        a = zero; b = zero; c = zero;
        lane_pow_8((const uint64_t*)&rcut, (const uint64_t*)&minus_delta, mask[i], (const uint64_t*)&a, (uint64_t*)&a);
        lane_exp_8((const uint64_t*)&ratio, mask[i], (const uint64_t*)&b, (uint64_t*)&b);
        lane_pow_8((const uint64_t*)&rdecay, (const uint64_t*)&delta3, mask[i], (const uint64_t*)&c, (uint64_t*)&c);
        out[i] = 4.0 * M_PI * m->pcut * a * b * c * (1.0 / r[i]);
    }
}

#ifdef S13_07_MAIN
#include <stdio.h>
#include <string.h>
double q_steps(double a, double x, double scaled) { return scaled / (x + 1.0 - a); }
int lane_pow_8(const uint64_t* x, const uint64_t* y, unsigned mask, const uint64_t* p, uint64_t* out)
{ (void)x; (void)y; (void)mask; (void)p; (void)out; return 0; }
int lane_exp_8(const uint64_t* x, unsigned mask, const uint64_t* p, uint64_t* out)
{ (void)x; (void)mask; (void)p; (void)out; return 0; }
int main(void)
{
    static const Model model = {30.0, 9.0, 1.25, 3.0e-4, 2.5};
    double r[64], a[64], b[64], c[64];
    for (int i = 0; i < 64; ++i) r[i] = 30.5 + 1.75 * i;
    nodes_original(&model, r, a, 64);
    nodes_restrict(&model, r, b, 64);
    nodes_hoisted(&model, r, c, 64);
    int same = !memcmp(a, b, sizeof a) && !memcmp(a, c, sizeof a);
    printf("%a %a %s\n", a[0], a[63], same ? "identical" : "DIFFERENT");
    return !same;
}
#endif
