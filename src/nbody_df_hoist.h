/* Performance only. Default off (DF_HOIST=0); requires DF_AHEAD=1.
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
static D8 d8h_gamma(D8 gln, D8 gamma, D8 logx, D8 a, D8 x, unsigned mask)
{
    D8 zero=d8_splat(0.0), one=d8_splat(1.0);
    M8 valid = (M8){0};
    for (int i=0; i<8; ++i) valid[i] = (mask & (1u<<i)) ? -1LL : 0;
    M8 invalid = valid & ((x < 0.0) | (a <= 0.0));
    M8 series = valid & ~invalid & (x < a+1.0);
    M8 fraction = valid & ~invalid & ~series;
    D8 ap=a, del=one/a, sum=del;
    M8 active=series & (x > 0.0);
    for (int n=1; n<=100 && d8_bits(active); ++n)
    {
        ap=d8_select(active,ap+1.0,ap);
        del=d8_select(active,del*(x/ap),del);
        sum=d8_select(active,sum+del,sum);
        active &= ~(d8_abs(del) < d8_abs(sum)*3.0e-7);
    }
    if (d8_bits(active)) mw_printf("WARNING: vector gser did not converge (mask=%u)\n",d8_bits(active));
    unsigned sm=d8_bits(series & (x > 0.0));
    D8 sp=sum*d8_exp(-x+a*logx-gln,sm);
    sp=d8_select(x <= 0.0,zero,sp);
    D8 b=x+1.0-a;
    b=d8_select(d8_abs(b)<1.0e-30,d8_splat(1.0e-30),b);
    D8 c=d8_splat(1.0/1.0e-30), d=one/b, h=d;
    active=fraction;
    for (int i=1; i<=100 && d8_bits(active); ++i)
    {
        D8 an=-(double)i*((double)i-a);
        b=d8_select(active,b+2.0,b);
        D8 nd=an*d+b, nc=b+an/c;
        nd=d8_select(d8_abs(nd)<1.0e-30,d8_splat(1.0e-30),nd);
        nc=d8_select(d8_abs(nc)<1.0e-30,d8_splat(1.0e-30),nc);
        d=d8_select(active,one/nd,d); c=d8_select(active,nc,c);
        D8 step=d*c;
        h=d8_select(active,h*step,h);
        active &= ~(d8_abs(step-1.0)<3.0e-7);
    }
    if (d8_bits(active)) mw_printf("WARNING: vector gcf did not converge (mask=%u)\n",d8_bits(active));
    unsigned fm=d8_bits(fraction);
    D8 cf=d8_exp(-x+a*logx-gln,fm)*h;
    D8 q=d8_select(series,one-sp,cf);
    q=d8_select(invalid,d8_splat(NAN),q);
    return gamma*q;
}
static D8 d8h_cored_pot(const Dwarf* m, D8 r, unsigned mask)
{
    M8 tail=(m->rcut != 0.0) ? (M8)(r>m->rcut) : (M8){0};
    M8 core=(r<=m->r1)&~tail;
    M8 outer=~core&~tail;
    unsigned cm=d8_bits(core)&mask, om=d8_bits(outer)&mask, tm=d8_bits(tail)&mask;
    D8 out=d8_splat(0.0);
    if (cm) {
        D8 p=-4.0*M_PI*m->p0*sqr(m->rc)*
            (d8_log(sqr(m->rc)+r*r,cm)*(1.0/2.0)+(m->rc*d8_atan(r/m->rc,cm)*(1.0/r)))
            -m->psi_iso_r1+m->psi_nfw_r1+(m->m_iso_r1-m->m_nfw_r1)*(1.0/m->r1);
        out=d8_select(core,p,out);
    }
    if (om) {
        D8 p=4.0*M_PI*m->ps*cube(m->scaleLength)*(1.0/r)*d8_log(1.0+r/m->scaleLength,om)
            +(m->m_iso_r1-m->m_nfw_r1)*(1.0/r);
        out=d8_select(outer,p,out);
    }
    if (m->rcut != 0.0) {
        out += -m->psi_nfw_cut-(m->m_iso_r1-m->m_nfw_r1)*(1.0/m->rcut)
            +m->psi_cut_cut+(m->m_nfw_cut+m->m_iso_r1-m->m_nfw_r1)*(1.0/m->rcut);
    }
    if (tm) {
        D8 xg=r/m->rdecay;
        D8 lx=d8_log(xg,tm&d8_bits(xg>0.0));
#if DFH_SHARE_LOG
        D8 lx2=lx;
#else
        D8 lx2=d8_log(xg,tm&d8_bits(xg>0.0));
#endif
        D8 p=4.0*M_PI*m->pcut*d8_hoist.pow_cut
            *d8_hoist.exp_cut*d8_hoist.pow_decay
            *(((m->gamma1-d8h_gamma(d8_hoist.gln3,d8_hoist.gamma3,lx,d8_splat(m->delta+3),xg,tm))*(1.0/r))
            +(d8h_gamma(d8_hoist.gln2,d8_hoist.gamma2,lx2,d8_splat(m->delta+2),xg,tm)*(1.0/m->rdecay)))
            +(m->m_nfw_cut+m->m_iso_r1-m->m_nfw_r1)*(1.0/r);
        out=d8_select(tail,p,out);
    }
    return out;
}
static __attribute__((noinline)) void df8h_nodes(const real* x, size_t lanes,
    const Dwarf* a,const Dwarf* b,real energy,mwbool dark,real* output)
{
    D8 r;
    /* Duplicate a valid node in the terminal partial block; never read past x. */
    for (int i=0;i<8;++i) r[i]=x[i<(int)lanes?i:0];
    unsigned mask=(1u<<lanes)-1u;
    const real h=0.001;
    D8Derivatives p1,p2,den;
    d8_stencil(&p1,d8_plummer_pot(a,r-2.0*h),d8_plummer_pot(a,r-h),
        d8_plummer_pot(a,r+2.0*h),d8_plummer_pot(a,r+h),d8_plummer_pot(a,r));
    d8_stencil(&p2,d8h_cored_pot(b,r-2.0*h,mask),d8h_cored_pot(b,r-h,mask),
        d8h_cored_pot(b,r+2.0*h,mask),d8h_cored_pot(b,r+h,mask),d8h_cored_pot(b,r,mask));
    if (dark) d8_stencil(&den,d8_cored_den(b,r-2.0*h,mask),d8_cored_den(b,r-h,mask),
        d8_cored_den(b,r+2.0*h,mask),d8_cored_den(b,r+h,mask),d8_cored_den(b,r,mask));
    else d8_stencil(&den,d8_plummer_den(a,r-2.0*h),d8_plummer_den(a,r-h),
        d8_plummer_den(a,r+2.0*h),d8_plummer_den(a,r+h),d8_plummer_den(a,r));
    D8 first=p1.first+p2.first, second=p1.second+p2.second;
    first=d8_select(first==0.0,d8_splat(1.0e-6),first);
    D8 num=den.second*(1.0/first)-den.first*second*(1.0/(first*first));
    D8 diff=d8_abs(energy-(p1.center+p2.center));
    M8 singular=diff==0.0;
    if (d8_bits(singular)&mask) {
        D8 shifted=d8_abs(energy-(d8_plummer_pot(a,r+0.0001)+d8h_cored_pot(b,r+0.0001,mask)));
        diff=d8_select(singular,shifted,diff);
    }
    D8 result=num*(1.0/d8_sqrt(diff));
    for (size_t i=0;i<lanes;++i) output[i]=result[i];
}
#endif
