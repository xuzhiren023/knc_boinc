/* Performance only. Private to the mixed-dwarf generator. Default off.
 *
 * Star setup evaluates one distribution-function integral d(v; r, component)
 * per golden-section step and per rejection attempt. Every such integral is a
 * pure function of (v, r, component). This header keeps a small memo of
 * integral values keyed by those bit patterns and fills it ahead of time:
 * each wave carries the integral the committing body needs now, the next
 * golden-section point of every body in a predicted chain of following
 * bodies, and their first rejection attempts.
 *
 * Exactness: the committing body runs the original golden-section and
 * rejection code on the real dSFMT state (dfa_max, dfa_reject: the S10-10
 * loops with the value source replaced). A value read from the memo is the
 * value dfa_evaluate would return for the same bits, and dfa_evaluate runs
 * the S10-10 per-integral arithmetic unchanged. Predictions use copied dSFMT
 * states and plain comparisons; a wrong prediction costs a wave, never a
 * different value, comparison or draw. */
#ifndef NBODY_DF_AHEAD_H
#define NBODY_DF_AHEAD_H
#ifndef DFA_CAP
#define DFA_CAP 32      /* integrals per wave */
#endif
#ifndef DFA_DEPTH
#define DFA_DEPTH 16    /* bodies in the predicted chain, committing body included */
#endif
#ifndef DFA_BLIND
#define DFA_BLIND 4     /* rejection attempts requested past the last decided one */
#endif
#define DFA_SLOTS 64
#define DFA_VALUES 48
#define DFA_LOOK 40     /* attempts a prediction may walk through */
#define DFA_PRE 8       /* attempts drawn once when a chain entry is made */
#ifndef NBODY_DF_HOIST
#define NBODY_DF_HOIST 0
#endif
#if NBODY_DF_HOIST
#include "nbody_df_hoist.h"
#endif
typedef struct DfaSlot_ DfaSlot;
struct DfaSlot_ {
    real r;
    int dark, n;
    unsigned long long stamp;
    real v[DFA_VALUES], d[DFA_VALUES];
};
/* rng: state before this body's first velocity attempt. parent_k: attempts
 * the previous body was predicted to use when this entry was derived.
 * av/au: the first attempts' velocity and acceptance draws from that state.
 * x0..x3, p1, p2, counter, stage: the golden-section search as far as the
 * memo has let the prediction replay it (stage 0: initial points pending,
 * 1: iterating, 2: finished with maximum in p1). */
typedef struct {
    real r, esc;
    int dark, valid, parent_k;
    unsigned body;
    DfaSlot* slot;
    real av[DFA_PRE], au[DFA_PRE];
    real x0, x1, x2, x3, p1, p2;
    int counter, stage;
    dsfmt_t rng;
} DfaBody;
typedef struct { real v, r; int dark; DfaSlot* slot; } DfaJob;
static struct {
    const Dwarf *a, *b;
    unsigned nbody, baryon, body;
    real rho_light, rho_dark, bound_light, bound_dark;
    int on, head, root_phase, root_tried;
    real root_max;
    unsigned long long stamp;
    DfaSlot slot[DFA_SLOTS];
    DfaBody chain[DFA_DEPTH];
} dfa;
static void dfa_begin(const Dwarf* a,const Dwarf* b,unsigned nbody,unsigned baryon,
    real rho_light,real rho_dark,real bound_light,real bound_dark)
{
    memset(&dfa,0,sizeof(dfa));
    dfa.a=a;dfa.b=b;dfa.nbody=nbody;dfa.baryon=baryon;
    dfa.rho_light=rho_light;dfa.rho_dark=rho_dark;
    dfa.bound_light=bound_light;dfa.bound_dark=bound_dark;
    dfa.on=1;
#if NBODY_DF_HOIST
    d8_hoist_set(b);
#endif
}
static int dfa_on(const Dwarf* a,const Dwarf* b)
{ return dfa.on && a==dfa.a && b==dfa.b; }
static int dfa_same_rng(const dsfmt_t* x,const dsfmt_t* y)
{ return x->idx==y->idx && !memcmp(x->status,y->status,sizeof(x->status)); }
static DfaSlot* dfa_slot(real r,int dark)
{
    DfaSlot* old=&dfa.slot[0];
    for(int i=0;i<DFA_SLOTS;++i) {
        DfaSlot* s=&dfa.slot[i];
        if(s->dark==dark && !memcmp(&s->r,&r,sizeof(r))) {s->stamp=dfa.stamp;return s;}
        if(s->stamp<old->stamp)old=s;
    }
    old->r=r;old->dark=dark;old->n=0;old->stamp=dfa.stamp;
    return old;
}
static int dfa_get(const DfaSlot* s,real v,real* d)
{
    for(int i=0;i<s->n;++i)if(!memcmp(&v,&s->v[i],sizeof(v))){*d=s->d[i];return 1;}
    return 0;
}
static void dfa_put(DfaSlot* s,real v,real d)
{
    if(s->n<DFA_VALUES){s->v[s->n]=v;s->d[s->n]=d;++s->n;}
}
static int dfa_request(DfaJob* q,int* n,DfaSlot* s,real v)
{
    real d;
    if(dfa_get(s,v,&d))return 1;
    for(int i=0;i<*n;++i)if(q[i].slot==s && !memcmp(&q[i].v,&v,sizeof(v)))return 1;
    if(*n==DFA_CAP || s->n>=DFA_VALUES)return 0;
    q[*n].v=v;q[*n].r=s->r;q[*n].dark=s->dark;q[*n].slot=s;++*n;
    return 1;
}
/* Golden-section search of vel_mag_base advanced on memo values, with the
 * original point arithmetic. Returns 1 when the search is finished (maximum
 * in p1). Otherwise returns 0 and the missing points; once both initial
 * points are known, max(-p1,-p2) is the best value so far (the search keeps
 * its best point, so that value never exceeds the final maximum of a
 * unimodal profile). */
static void dfa_search_start(DfaBody* body)
{
    const real ratio=0.61803399,complement=1.0-ratio;
    const real lower=0.0,middle=0.5*body->esc,upper=body->esc;
    body->x0=lower;body->x3=upper;
    if(mw_fabs(middle-upper)>mw_fabs(middle-lower)){body->x1=middle;body->x2=middle+complement*(upper-middle);}
    else {body->x2=middle;body->x1=middle-complement*(middle-lower);}
    body->counter=0;body->stage=0;
}
static int dfa_search(DfaBody* body,const DfaSlot* s,real* need,int* nneed)
{
    const real ratio=0.61803399,complement=1.0-ratio,tolerance=1.0e-2;
    const int limit=10;
    real d;
    *nneed=0;
    if(body->stage==2)return 1;
    if(body->stage==0) {
        real p1,p2;
        if(!dfa_get(s,body->x1,&p1))need[(*nneed)++]=body->x1;
        if(!dfa_get(s,body->x2,&p2))need[(*nneed)++]=body->x2;
        if(*nneed)return 0;
        body->p1=-p1;body->p2=-p2;body->stage=1;
    }
    while(mw_fabs(body->x3-body->x0)>tolerance*(mw_fabs(body->x1)+mw_fabs(body->x2))) {
        int right=body->p2<body->p1;
        real v=right?ratio*body->x2+complement*body->x3:ratio*body->x1+complement*body->x0;
        if(!dfa_get(s,v,&d)){need[0]=v;*nneed=1;return 0;}
        ++body->counter;
        if(right){body->x0=body->x1;body->x1=body->x2;body->x2=v;body->p1=body->p2;body->p2=-d;}
        else {body->x3=body->x2;body->x2=body->x1;body->x1=v;body->p2=body->p1;body->p1=-d;}
        if(body->counter>limit)break;
    }
    body->p1=body->p1<body->p2?-body->p1:-body->p2;
    body->stage=2;
    return 1;
}
static void dfa_entry(DfaBody* body,real r,real esc,int dark,unsigned index,const dsfmt_t* rng)
{
    body->r=r;body->esc=esc;body->dark=dark;body->body=index;body->parent_k=0;
    body->slot=NULL;
    body->rng=*rng;
    dsfmt_t st=*rng;
    for(int t=0;t<DFA_PRE;++t) {
        body->av[t]=(real)mwXrandom(&st,0.0,1.0)*esc;
        body->au[t]=(real)mwXrandom(&st,0.0,1.0);
    }
    dfa_search_start(body);
    body->valid=1;
}
/* The generator's work between two velocity calls, on a copied state:
 * both direction samples, then the next body's radius. */
static int dfa_child(DfaBody* child,unsigned parent,dsfmt_t* st)
{
    unsigned i=parent+1;
    child->valid=0;
    if(i>=dfa.nbody)return 0;
    int dark=i>=dfa.baryon,counter=0;
    real r;
    (void)get_components(st,1.0);
    (void)get_components(st,1.0);
    while(1) {
        r=dark?r_mag(st,dfa.b,dfa.rho_dark,dfa.bound_dark):r_mag(st,dfa.a,dfa.rho_light,dfa.bound_light);
        if(isinf(r)==FALSE && r!=0.0 && isnan(r)==FALSE)break;
        if(counter>1000)return 0;
        ++counter;
    }
    dfa_entry(child,r,0.99*mw_sqrt(mw_fabs(2.0*(potential(r,dfa.a,dfa.b)+0.0))),dark,i,st);
    return 1;
}
/* Called where the original velocity routine starts its maximum search. */
static void dfa_root(real r,mwbool dark,real esc,dsfmt_t* rng)
{
    DfaBody* cur=&dfa.chain[dfa.head];
    DfaBody* next=&dfa.chain[(dfa.head+1)%DFA_DEPTH];
    if(cur->valid && next->valid && next->body==dfa.body && next->dark==(int)dark &&
       !memcmp(&next->r,&r,sizeof(r)) && !memcmp(&next->esc,&esc,sizeof(esc)) && dfa_same_rng(&next->rng,rng)) {
        cur->valid=0;
        dfa.head=(dfa.head+1)%DFA_DEPTH;
    } else {
        for(int m=0;m<DFA_DEPTH;++m)dfa.chain[m].valid=0;
        dfa.head=0;
        dfa_entry(&dfa.chain[0],r,esc,dark,dfa.body,rng);
    }
    dfa.root_phase=0;dfa.root_tried=0;
}
static void dfa_plan(DfaJob* q,int* n)
{
    for(int m=0;m<DFA_DEPTH;++m) {
        DfaBody* body=&dfa.chain[(dfa.head+m)%DFA_DEPTH];
        if(!body->valid)return;
        DfaSlot* s=body->slot;
        if(s && s->dark==body->dark && !memcmp(&s->r,&body->r,sizeof(body->r)))s->stamp=dfa.stamp;
        else s=body->slot=dfa_slot(body->r,body->dark);
        real ref=0.0,need[2];
        int nneed=0,have,done,tried=0;
        if(m==0 && dfa.root_phase){done=1;have=1;ref=dfa.root_max;tried=dfa.root_tried;}
        else {
            done=dfa_search(body,s,need,&nneed);
            have=body->stage>0;
            if(done)ref=body->p1;
            else if(have)ref=body->p1<body->p2?-body->p1:-body->p2;
        }
        for(int i=0;i<nneed;++i)if(!dfa_request(q,n,s,need[i]))return;
        dsfmt_t st;
        int k=0,blind=0,drawn=0;
        for(int t=tried;t<tried+DFA_LOOK;++t) {
            real d,v,u;
            if(t<DFA_PRE){v=body->av[t];u=body->au[t];}
            else {
                if(!drawn){st=body->rng;for(int i=0;i<2*t;++i)(void)mwXrandom(&st,0.0,1.0);drawn=1;}
                v=(real)mwXrandom(&st,0.0,1.0)*body->esc;
                u=(real)mwXrandom(&st,0.0,1.0);
            }
            if(blind || !dfa_get(s,v,&d)) {
                /* Undecided from here on. In the rejection phase the first
                 * such attempt is the committing body's mandatory request. */
                if(blind==DFA_BLIND)break;
                if(!dfa_request(q,n,s,v))return;
                ++blind;
                continue;
            }
            if(!have){blind=DFA_BLIND;break;}
            if(u<mw_fabs(d/ref)){k=t+1;break;}
        }
        if(m+1==DFA_DEPTH)return;
        DfaBody* child=&dfa.chain[(dfa.head+m+1)%DFA_DEPTH];
        if(k && child->valid && child->parent_k==k)continue;
        for(int j=m+1;j<DFA_DEPTH;++j)dfa.chain[(dfa.head+j)%DFA_DEPTH].valid=0;
        if(!k)return;
        st=body->rng;
        for(int i=0;i<2*k;++i)(void)mwXrandom(&st,0.0,1.0);
        if(!dfa_child(child,body->body,&st))return;
        child->parent_k=k;
    }
}
/* The S10-10 ordered sum of one integral, unchanged: source order, the
 * truncated 1.96 weights, sign, then the v*v*cons factor. */
static real dfa_sum(const DfbJob* job,real v)
{
    real intv=0.0;
    const real c1=0.55555555555,c2=0.88888888888,c3=0.55555555555;
    for(size_t i=0;i<job->count;++i) {
        const QuadInterval* node=&job->nodes[i]; real coef1=node->coef1;
        intv=intv+c1*node->f[0]*coef1+c2*node->f[1]*coef1+c3*node->f[2]*coef1;
    }
    if(job->reverse)intv *= -1.0;
    return v*v*0.03582244801567226*intv;
}
/* dfb_evaluate with a radius and component per integral. Per integral the
 * preparation, node blocks, node arithmetic and ordered sum are unchanged.
 * Scheduling differs: preparations go to different cores on the 240-thread
 * card team; the node blocks of all integrals form
 * one list cut into equal contiguous shares in thread order; and the thread
 * that completes an integral's last block computes its ordered sum, so the
 * sums of different integrals run side by side instead of one after another
 * on the calling thread. */
static void dfa_evaluate(const DfaJob* q,int n,const Dwarf* a,const Dwarf* b,real* out)
{
    DfbJob job[DFA_CAP];
    long left[DFA_CAP];
    #pragma omp parallel
    {
        int tid=omp_get_thread_num(),nt=omp_get_num_threads();
        /* 61*j mod 240 lands on a different core for every j below 60 both
         * when siblings are threads 4c..4c+3 and when they are t, t+60,
         * t+120, t+180 (libgomp's default spread on this card). */
        int step=nt==240?61:1;
        for(int j=0;j<n;++j) if((j*step)%nt==tid) {
            GenBounds bounds=gen_prepare(q[j].v,q[j].r,a,b);
            job[j].energy=bounds.energy;
            job[j].ready=dfb_plan(&job[j],bounds.lower,bounds.upper);
            left[j]=job[j].ready?(long)((3*job[j].count+7)/8):0;
        }
        #pragma omp barrier
        size_t total=0,first[DFA_CAP+1];
        for(int j=0;j<n;++j){first[j]=total;if(job[j].ready)total+=(3*job[j].count+7)/8;}
        first[n]=total;
        size_t lo=total*(size_t)tid/(size_t)nt,hi=total*((size_t)tid+1)/(size_t)nt;
        int j=0;
        while(lo<hi) {
            while(lo>=first[j+1])++j;
            size_t end=hi<first[j+1]?hi:first[j+1],count=job[j].count;
            for(size_t g=lo;g<end;++g) {
                size_t begin=8*(g-first[j]),lanes=3*count-begin<8?3*count-begin:8;
                real x[8],f[8];
                for(size_t k=0;k<lanes;++k)x[k]=job[j].nodes[(begin+k)/3].x[(begin+k)%3];
#if NBODY_DF_HOIST
                if(d8_hoist.model==b)df8h_nodes(x,lanes,a,b,job[j].energy,q[j].dark,f);
                else
#endif
                df8_nodes(x,lanes,a,b,job[j].energy,q[j].dark,f);
                for(size_t k=0;k<lanes;++k)job[j].nodes[(begin+k)/3].f[(begin+k)%3]=f[k];
            }
            if(__atomic_sub_fetch(&left[j],(long)(end-lo),__ATOMIC_SEQ_CST)==0) {
                out[j]=dfa_sum(&job[j],q[j].v);
                free(job[j].nodes);
            }
            lo=end;
        }
    }
    for(int j=0;j<n;++j)
        if(!job[j].ready)out[j]=dist_fun(q[j].v,q[j].r,a,b,q[j].dark);
}
static real dfa_pump(DfaSlot* s,real v,const Dwarf* a,const Dwarf* b)
{
    DfaJob q[DFA_CAP];
    real out[DFA_CAP];
    int n=1;
    ++dfa.stamp;
    s->stamp=dfa.stamp;
    q[0].v=v;q[0].r=s->r;q[0].dark=s->dark;q[0].slot=s;
    dfa_plan(q,&n);
    dfa_evaluate(q,n,a,b,out);
    for(int j=0;j<n;++j)dfa_put(q[j].slot,q[j].v,out[j]);
    return out[0];
}
static real dfa_value(real r,const Dwarf* a,const Dwarf* b,mwbool dark,real v)
{
    DfaSlot* s=dfa_slot(r,dark);
    real d;
    if(dfa_get(s,v,&d))return d;
    return dfa_pump(s,v,a,b);
}
/* dfb_max with the value source replaced. */
static real dfa_max(real r,const Dwarf* a,const Dwarf* b,mwbool dark,
    real lower,real middle,real upper,int limit,real tolerance)
{
    const real ratio=0.61803399,complement=1.0-ratio;
    real x0=lower,x3=upper,x1,x2;
    if(mw_fabs(middle-upper)>mw_fabs(middle-lower)){x1=middle;x2=middle+complement*(upper-middle);}
    else {x2=middle;x1=middle-complement*(middle-lower);}
    real p1=-dfa_value(r,a,b,dark,x1),p2=-dfa_value(r,a,b,dark,x2);
    int counter=0;
    while(mw_fabs(x3-x0)>tolerance*(mw_fabs(x1)+mw_fabs(x2))) {
        ++counter;
        int right=df8_less(p2,p1);
        real v=right?ratio*x2+complement*x3:ratio*x1+complement*x0;
        real d=dfa_value(r,a,b,dark,v);
        if(right){x0=x1;x1=x2;x2=v;p1=p2;p2=-d;}
        else {x3=x2;x2=x1;x1=v;p2=p1;p1=-d;}
        if(counter>limit)break;
    }
    return df8_less(p1,p2)?-p1:-p2;
}
/* The original rejection loop: two committed draws per attempt, in order. */
static real dfa_reject(real r,real esc,real maximum,const Dwarf* a,const Dwarf* b,mwbool dark,dsfmt_t* rng)
{
    int counter=0;
    real v=0;
    dfa.root_phase=1;dfa.root_max=maximum;
    while(1) {
        v=(real)gp_random(rng,0.0,1.0)*esc;
        dfa.root_tried=counter;
        real d=dfa_value(r,a,b,dark,v);
        real u=(real)gp_random(rng,0.0,1.0);

        if(df8_less(u,mw_fabs(d/maximum))) {return v;}
        if(counter>1000){return 0;}
        ++counter;
    }
}
#endif
