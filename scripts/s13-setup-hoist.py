"""Generate src/nbody_df_hoist.h from the S10-09 kernel text so the copies cannot drift by hand."""
from pathlib import Path
src = Path('src/nbody_df_vector8.h').read_text()
def cut(start, end):
    i = src.index(start); j = src.index(end, i)
    return src[i:j]
gamma = cut('static D8 d8_gamma(D8 a, D8 x, unsigned mask)', 'static D8 d8_plummer_pot')
pot = cut('static D8 d8_cored_pot(const Dwarf* m, D8 r, unsigned mask)', 'typedef struct { D8 first, second, center; } D8Derivatives;')
nodes = cut('static __attribute__((noinline)) void df8_nodes(', '#endif')
def rep(text, a, b, count=1):
    assert text.count(a) == count, (text.count(a), a)
    return text.replace(a, b)
gamma = rep(gamma, 'static D8 d8_gamma(D8 a, D8 x, unsigned mask)', 'static D8 d8h_gamma(D8 gln, D8 gamma, D8 logx, D8 a, D8 x, unsigned mask)')
gamma = rep(gamma, 'd8_log(x,sm)', 'logx')
gamma = rep(gamma, 'd8_log(x,fm)', 'logx')
gamma = rep(gamma, '    D8 gln=d8_gammln(a,mask);\n    D8 gamma=d8_exp(gln,mask);\n', '')
pot = rep(pot, 'static D8 d8_cored_pot(const Dwarf* m, D8 r, unsigned mask)', 'static D8 d8h_cored_pot(const Dwarf* m, D8 r, unsigned mask)')
pot = rep(pot, '''        D8 p=4.0*M_PI*m->pcut*d8_pow(d8_splat(m->rcut),d8_splat(-m->delta),tm)
            *d8_exp(d8_splat(m->rcut/m->rdecay),tm)*d8_pow(d8_splat(m->rdecay),d8_splat(m->delta+3),tm)
            *(((m->gamma1-d8_gamma(d8_splat(m->delta+3),r/m->rdecay,tm))*(1.0/r))
            +(d8_gamma(d8_splat(m->delta+2),r/m->rdecay,tm)*(1.0/m->rdecay)))''',
'''        D8 xg=r/m->rdecay;
        D8 lx=d8_log(xg,tm&d8_bits(xg>0.0));
#if DFH_SHARE_LOG
        D8 lx2=lx;
#else
        D8 lx2=d8_log(xg,tm&d8_bits(xg>0.0));
#endif
        D8 p=4.0*M_PI*m->pcut*d8_hoist.pow_cut
            *d8_hoist.exp_cut*d8_hoist.pow_decay
            *(((m->gamma1-d8h_gamma(d8_hoist.gln3,d8_hoist.gamma3,lx,d8_splat(m->delta+3),xg,tm))*(1.0/r))
            +(d8h_gamma(d8_hoist.gln2,d8_hoist.gamma2,lx2,d8_splat(m->delta+2),xg,tm)*(1.0/m->rdecay)))''')
nodes = rep(nodes, 'static __attribute__((noinline)) void df8_nodes(', 'static __attribute__((noinline)) void df8h_nodes(')
nodes = nodes.replace('d8_cored_pot(', 'd8h_cored_pot(')
head = '''/* Performance only. Default off (DF_HOIST=0); requires DF_AHEAD=1.
 *
 * The cut-off branch of the cored potential (radius beyond the model's rcut)
 * evaluates, for every stencil sample of every node block, seven vector math
 * results whose arguments are model constants: pow(rcut,-delta),
 * exp(rcut/rdecay), pow(rdecay,delta+3), and for a = delta+3 and a = delta+2
 * the log-gamma of a and its exponential. This header computes those seven
 * vectors once per generation on the calling thread (all lanes active) and
 * reads them in a copy of the S10-09 node kernel. The two incomplete-gamma
 * evaluations of one sample also share x = r/rdecay; its logarithm (exact
 * scalar log per lane) is taken once instead of once in each. Every other
 * operation and its operand order are the kernel's.
 *
 * Exactness: each reused value comes from the same entry point with the same
 * input bits in every lane that reads it as the call it replaces; a lane's
 * result depends on that lane's inputs only (log is the scalar function per
 * lane; exp and pow are the library's lane cores). The diagnostic build
 * S13_HOIST_CHECK runs both kernels on every block and compares all bits.
 *
 * The three functions below are generated from src/nbody_df_vector8.h by
 * scripts/s13-setup-hoist.py (textual copies with the substitutions
 * above); regenerate after any change to that header. */
#ifndef NBODY_DF_HOIST_H
#define NBODY_DF_HOIST_H
#ifndef DFH_SHARE_LOG
#define DFH_SHARE_LOG 1   /* 0: take log(x) once per incomplete-gamma evaluation, for measurement only */
#endif
static struct { const Dwarf* model; D8 pow_cut, exp_cut, pow_decay, gln3, gamma3, gln2, gamma2; } d8_hoist;
/* Serial caller only, before any node worker runs. */
static int d8_hoist_set(const Dwarf* m)
{
    d8_hoist.model=NULL;
    if (!m || m->type != Cored || m->p0 == 0.0 || m->rcut == 0.0) return 0;
    d8_hoist.pow_cut=d8_pow(d8_splat(m->rcut),d8_splat(-m->delta),255u);
    d8_hoist.exp_cut=d8_exp(d8_splat(m->rcut/m->rdecay),255u);
    d8_hoist.pow_decay=d8_pow(d8_splat(m->rdecay),d8_splat(m->delta+3),255u);
    d8_hoist.gln3=d8_gammln(d8_splat(m->delta+3),255u);
    d8_hoist.gamma3=d8_exp(d8_hoist.gln3,255u);
    d8_hoist.gln2=d8_gammln(d8_splat(m->delta+2),255u);
    d8_hoist.gamma2=d8_exp(d8_hoist.gln2,255u);
    d8_hoist.model=m;
    return 1;
}
'''
Path('src/nbody_df_hoist.h').write_text(head + gamma + pot + nodes + '#endif\n')
