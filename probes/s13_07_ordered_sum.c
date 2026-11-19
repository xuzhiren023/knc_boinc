/* S13-07 reduced repro: the ordered quadrature sum of the MilkyWay star setup.
 * One call sums about 112 intervals (336 quadrature nodes); the release runs it on one card thread,
 * once per integral, between two parallel waves.
 *
 * The floating-point contract: the additions into `intv` must stay in source
 * order (the result feeds accept/reject decisions that must match the scalar
 * program bit for bit). The six multiplications per interval do not depend
 * on `intv`.
 *
 *   sum_original     the source form (mixeddwarf.c gauss_quad, dfb_evaluate).
 *   sum_distributed  loop distribution by hand: products first (a loop without
 *                    a recurrence), ordered additions second. Same 56-byte
 *                    records. GCC-KNC 16.2.0 does not vectorize the product
 *                    loop: "no array mode for V8DF[7]", "permutation not
 *                    supported, using elementwise access", "not falling back
 *                    to elementwise accesses" (-fdump-tree-vect-details).
 *   sum_strided      the same records as a stride-7 double array, one product
 *                    loop per term (offers strided loads to the vectorizer).
 *   sum_flat         the same distribution on a flat layout (f0, f1, f2 and
 *                    coef1 as four arrays; a data-layout change in the caller).
 *
 * All forms give the same bits when no product leaves the binary64 range:
 * each product is rounded once to 53 bits either way (the card's x87 control
 * word is 0x027f, precision control = double), and the additions are the same
 * operations in the same order. An x87 product keeps the extended exponent
 * range, a vector product does not; a compiler needs that range fact, or a
 * scalar binary64 mode that does not use x87, before it may do this itself.
 *
 * Card build: k1om-mpss-linux-gcc -O2 -march=knc -ffp-contract=off -fno-math-errno \
 *     -fopt-info-vec-all=ordered_sum.vec -S probes/s13_07_ordered_sum.c
 * Host check: gcc -O2 -ffp-contract=off -DS13_07_MAIN probes/s13_07_ordered_sum.c && ./a.exe
 * Both, with the knc-twin comparison: bash scripts/s13-setup-twin.sh */
#include <stddef.h>
typedef struct { double x[3], coef1, f[3]; } QuadInterval;

double sum_original(const QuadInterval* nodes, size_t count)
{
    const double c1 = 0.55555555555, c2 = 0.88888888888, c3 = 0.55555555555;
    double intv = 0.0;
    for (size_t i = 0; i < count; ++i) {
        double coef1 = nodes[i].coef1;
        intv = intv + c1 * nodes[i].f[0] * coef1 + c2 * nodes[i].f[1] * coef1 + c3 * nodes[i].f[2] * coef1;
    }
    return intv;
}

/* The generator's first allocation holds 128 intervals and doubles; blocks of
 * 512 products keep the temporaries on the stack. */
double sum_distributed(const QuadInterval* nodes, size_t count)
{
    const double c1 = 0.55555555555, c2 = 0.88888888888, c3 = 0.55555555555;
    double intv = 0.0;
    for (size_t base = 0; base < count; base += 512) {
        double t0[512], t1[512], t2[512];
        size_t n = count - base < 512 ? count - base : 512;
        for (size_t i = 0; i < n; ++i) {
            double coef1 = nodes[base + i].coef1;
            t0[i] = c1 * nodes[base + i].f[0] * coef1;
            t1[i] = c2 * nodes[base + i].f[1] * coef1;
            t2[i] = c3 * nodes[base + i].f[2] * coef1;
        }
        for (size_t i = 0; i < n; ++i) intv = intv + t0[i] + t1[i] + t2[i];
    }
    return intv;
}

double sum_strided(const double* restrict p, size_t count)
{
    const double c1 = 0.55555555555, c2 = 0.88888888888, c3 = 0.55555555555;
    double intv = 0.0;
    for (size_t base = 0; base < count; base += 512) {
        double t0[512], t1[512], t2[512];
        size_t n = count - base < 512 ? count - base : 512;
        for (size_t i = 0; i < n; ++i) t0[i] = c1 * p[7 * (base + i) + 4] * p[7 * (base + i) + 3];
        for (size_t i = 0; i < n; ++i) t1[i] = c2 * p[7 * (base + i) + 5] * p[7 * (base + i) + 3];
        for (size_t i = 0; i < n; ++i) t2[i] = c3 * p[7 * (base + i) + 6] * p[7 * (base + i) + 3];
        for (size_t i = 0; i < n; ++i) intv = intv + t0[i] + t1[i] + t2[i];
    }
    return intv;
}

double sum_flat(const double* restrict f0, const double* restrict f1, const double* restrict f2,
                const double* restrict coef, size_t count)
{
    const double c1 = 0.55555555555, c2 = 0.88888888888, c3 = 0.55555555555;
    double intv = 0.0;
    for (size_t base = 0; base < count; base += 512) {
        double t0[512], t1[512], t2[512];
        size_t n = count - base < 512 ? count - base : 512;
        for (size_t i = 0; i < n; ++i) {
            t0[i] = c1 * f0[base + i] * coef[base + i];
            t1[i] = c2 * f1[base + i] * coef[base + i];
            t2[i] = c3 * f2[base + i] * coef[base + i];
        }
        for (size_t i = 0; i < n; ++i) intv = intv + t0[i] + t1[i] + t2[i];
    }
    return intv;
}

#ifdef S13_07_MAIN
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
int main(void)
{
    static QuadInterval nodes[112];
    static double f0[112], f1[112], f2[112], coef[112];
    unsigned long long s = 88172645463325252ULL;
    for (int i = 0; i < 112; ++i) {
        double* p = (double*)&nodes[i];
        for (int k = 0; k < 7; ++k) {
            s ^= s << 13; s ^= s >> 7; s ^= s << 17;
            p[k] = ((double)(s >> 11) / 9007199254740992.0 - 0.5) * (k == 3 ? 0.01 : 1.0e3);
        }
        f0[i] = nodes[i].f[0]; f1[i] = nodes[i].f[1]; f2[i] = nodes[i].f[2]; coef[i] = nodes[i].coef1;
    }
    double a = sum_original(nodes, 112), b = sum_distributed(nodes, 112);
    double c = sum_flat(f0, f1, f2, coef, 112), d = sum_strided((const double*)nodes, 112);
    int same = !memcmp(&a, &b, sizeof a) && !memcmp(&a, &c, sizeof a) && !memcmp(&a, &d, sizeof a);
    printf("%a %a %a %a %s\n", a, b, c, d, same ? "identical" : "DIFFERENT");
    if (getenv("S13_07_DUMP")) {   /* inputs and the reference result for knc-twin */
        FILE* out = fopen(getenv("S13_07_DUMP"), "wb");
        if (!out) return 2;
        fwrite(nodes, sizeof nodes, 1, out); fwrite(f0, sizeof f0, 1, out); fwrite(f1, sizeof f1, 1, out);
        fwrite(f2, sizeof f2, 1, out); fwrite(coef, sizeof coef, 1, out); fwrite(&a, sizeof a, 1, out);
        fclose(out);
    }
    return !same;
}
#endif
