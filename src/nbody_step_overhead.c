/* S13-16 Instrumentation (off by default; STEP_OVERHEAD=1). Accounts the wall time of every OpenMP
 * parallel region by link-time wrapping of the libgomp entry points the application calls
 * (-Wl,--wrap=GOMP_...). No science arithmetic, ordering or scheduling changes: each wrapper calls
 * the real entry with the same arguments, and the region body runs inside a trampoline that only
 * reads the time stamp counter before and after it.
 *
 * Per region (team of n, master call C, master return R; thread t starts its body at s_t, ends at
 * e_t, spends w_t inside barriers and d_t inside loop scheduling calls), for every thread
 *   R - C = (s_t - C) + (e_t - s_t - w_t - d_t) + w_t + d_t + (max e - e_t) + (R - max e)
 * so the team averages fork, busy, wait, sched, endidle and join add up exactly to the region wall.
 * Steps are delimited by nbOverheadStepMark() (one call before the step loop, one after each step).
 * Scopes: setup (program start to first mark), steps (first to last mark), tail (after last mark).
 * S13-17 serial attribution: every master-thread interval outside a region (between a region return,
 * a marker, a step mark and the next region call or marker) is charged to the current label: the last
 * nbOverheadMark() label, or "after:<region fn>" after a region return, or "step_top" after a step
 * mark. In the steps scope the labels add up exactly to steps wall - region wall (OVERHEAD_SERIAL).
 * Report on stderr at exit. Assumes synchronized TSCs across cores (KNC: one card clock); skew moves
 * time between fork/join and busy but cannot break the identity.
 */
#include <omp.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdbool.h>
#include "nbody_step_overhead.h"

#define OV_MAXT 512
#define OV_SITES 128

static inline uint64_t ovTicks(void)
{
    uint32_t lo, hi;
    __asm__ __volatile__("rdtsc" : "=a"(lo), "=d"(hi));
    return ((uint64_t) hi << 32) | lo;
}

typedef struct {
    uint64_t start, end, wait, sched;
    unsigned long barriers, chunks, singles, criticals, loops;
} __attribute__((aligned(64))) OvThread;

typedef struct {
    double wall, regionWall, fork, forkLast, busy, wait, sched, endidle, join, teamSum;
    unsigned long regions, nested, barriers, chunks, singles, criticals, loops;
} OvAcc;

typedef struct {
    void (*fn)(void*);
    unsigned long calls;
    double wall, fork, busy, wait, sched, endidle, join, teamSum;
} OvSite;

static OvThread ovThread[OV_MAXT];
static OvAcc ovCur, ovSetup, ovSteps;
static OvSite ovSite[OV_SITES];
static unsigned long ovSiteOverflow;
static uint64_t ovT0, ovLastMark;
static double ovW0;
static unsigned long ovMarks;
static double ovStepMin = 1e300, ovStepMax, ovStepSum, ovStepSq;
static struct { void (*fn)(void*); void* data; int team; } ovRegion;

#define OV_LABELS 256
typedef struct {
    const char* name; void (*fn)(void*);
    unsigned long calls, pendCalls; double ticks, pend;   /* committed at each step mark */
} OvLabel;
static OvLabel ovLabel[OV_LABELS];
static unsigned long ovLabelOverflow;
static const char* ovCurName = "setup";
static void (*ovCurFn)(void*);
static uint64_t ovBoundary;

/* Charge the master's serial interval [ovBoundary, now) to the current label. Pending until the next
 * step mark commits it, so setup (before the first mark) and tail (after the last) are not counted. */
static void ovCharge(uint64_t now)
{
    if (ovMarks) {
        unsigned h = (unsigned) ((((uintptr_t) ovCurName >> 3) ^ ((uintptr_t) ovCurFn >> 4)) % OV_LABELS), probe;
        for (probe = 0; probe < OV_LABELS; ++probe, h = (h + 1) % OV_LABELS) {
            OvLabel* l = &ovLabel[h];
            if ((l->name == ovCurName && l->fn == ovCurFn) || (l->name == NULL && l->fn == NULL)) {
                l->name = ovCurName; l->fn = ovCurFn;
                l->pendCalls++;
                l->pend += (double) (now - ovBoundary);
                break;
            }
        }
        if (probe == OV_LABELS)
            ovLabelOverflow++;
    }
    ovBoundary = now;
}

void nbOverheadMark(const char* label)
{
    if (omp_get_level() > 0)            /* only the master's serial code is attributed */
        return;
    ovCharge(ovTicks());
    ovCurName = label;
    ovCurFn = NULL;
}

static void ovReport(void);

__attribute__((constructor)) static void ovInit(void)
{
    ovW0 = omp_get_wtime();
    ovT0 = ovLastMark = ovBoundary = ovTicks();
}

static inline OvThread* ovSelf(void)
{
    int t = omp_get_thread_num();
    if (omp_get_level() != 1)           /* serial code or a nested (serialized) team */
        return NULL;
    return t < OV_MAXT ? &ovThread[t] : NULL;
}

static void ovTrampoline(void* unused)
{
    OvThread* self = ovSelf();
    (void) unused;
    if (omp_get_thread_num() == 0)
        ovRegion.team = omp_get_num_threads();
    if (self) {
        self->wait = self->sched = 0;
        self->start = ovTicks();
    }
    ovRegion.fn(ovRegion.data);
    if (self)
        self->end = ovTicks();
}

static void ovAdd(OvAcc* to, const OvAcc* from)
{
    to->wall += from->wall; to->regionWall += from->regionWall; to->fork += from->fork;
    to->forkLast += from->forkLast; to->busy += from->busy; to->wait += from->wait;
    to->sched += from->sched; to->endidle += from->endidle; to->join += from->join;
    to->teamSum += from->teamSum; to->regions += from->regions; to->nested += from->nested;
    to->barriers += from->barriers; to->chunks += from->chunks; to->singles += from->singles;
    to->criticals += from->criticals; to->loops += from->loops;
}

void nbOverheadStepMark(void)
{
    uint64_t now = ovTicks();
    unsigned li;
    ovCharge(now);
    for (li = 0; li < OV_LABELS; ++li) {
        ovLabel[li].calls += ovLabel[li].pendCalls; ovLabel[li].ticks += ovLabel[li].pend;
        ovLabel[li].pendCalls = 0; ovLabel[li].pend = 0;
    }
    ovCurName = "step_top";
    ovCurFn = NULL;
    ovCur.wall = (double) (now - ovLastMark);
    if (ovMarks == 0) {
        ovAdd(&ovSetup, &ovCur);
        atexit(ovReport);
    } else {
        double w = ovCur.wall;
        ovAdd(&ovSteps, &ovCur);
        ovStepSum += w;
        ovStepSq += w * w;
        if (w < ovStepMin) ovStepMin = w;
        if (w > ovStepMax) ovStepMax = w;
    }
    ovCur = (OvAcc) {0};
    ovLastMark = now;
    ++ovMarks;
}

static void ovRecord(void (*fn)(void*), unsigned n, uint64_t call, uint64_t ret)
{
    uint64_t maxStart = call, maxEnd = call;
    double fork = 0, busy = 0, wait = 0, sched = 0, endidle = 0, join;
    unsigned t, m = n < OV_MAXT ? n : OV_MAXT;
    unsigned long barriers = 0, chunks = 0, singles = 0, criticals = 0, loops = 0;
    for (t = 0; t < m; ++t) {
        OvThread* th = &ovThread[t];
        if (th->start > maxStart) maxStart = th->start;
        if (th->end > maxEnd) maxEnd = th->end;
    }
    for (t = 0; t < m; ++t) {
        OvThread* th = &ovThread[t];
        fork += (double) th->start - (double) call;
        busy += (double) th->end - (double) th->start - (double) th->wait - (double) th->sched;
        wait += (double) th->wait;
        sched += (double) th->sched;
        endidle += (double) maxEnd - (double) th->end;
        barriers += th->barriers; chunks += th->chunks; singles += th->singles;
        criticals += th->criticals; loops += th->loops;
        th->barriers = th->chunks = th->singles = th->criticals = th->loops = 0;
    }
    join = (double) ret - (double) maxEnd;
    ovCur.regions++;
    ovCur.regionWall += (double) (ret - call);
    ovCur.fork += fork / m;
    ovCur.forkLast += (double) maxStart - (double) call;
    ovCur.busy += busy / m;
    ovCur.wait += wait / m;
    ovCur.sched += sched / m;
    ovCur.endidle += endidle / m;
    ovCur.join += join;
    ovCur.teamSum += m;
    /* barriers: per team member average, i.e. barrier episodes of this region */
    ovCur.barriers += (barriers + m - 1) / m;
    ovCur.chunks += chunks; ovCur.singles += singles; ovCur.criticals += criticals; ovCur.loops += loops;
    if (ovMarks) {
        unsigned h = (unsigned) (((uintptr_t) fn >> 4) % OV_SITES), probe;
        for (probe = 0; probe < OV_SITES; ++probe, h = (h + 1) % OV_SITES) {
            OvSite* s = &ovSite[h];
            if (s->fn == fn || s->fn == NULL) {
                s->fn = fn;
                s->calls++;
                s->wall += (double) (ret - call); s->fork += fork / m; s->busy += busy / m;
                s->wait += wait / m; s->sched += sched / m; s->endidle += endidle / m;
                s->join += join; s->teamSum += m;
                break;
            }
        }
        if (probe == OV_SITES)
            ovSiteOverflow++;
    }
}

/* ---- wrapped libgomp entry points ---- */
void __real_GOMP_parallel(void (*fn)(void*), void* data, unsigned nthreads, unsigned flags);
void __wrap_GOMP_parallel(void (*fn)(void*), void* data, unsigned nthreads, unsigned flags)
{
    uint64_t call, ret;
    if (omp_get_level() > 0) {          /* nested: serialized by the default max-active-levels */
        ovCur.nested++;
        __real_GOMP_parallel(fn, data, nthreads, flags);
        return;
    }
    ovRegion.fn = fn;
    ovRegion.data = data;
    ovRegion.team = 1;
    call = ovTicks();
    ovCharge(call);
    __real_GOMP_parallel(ovTrampoline, NULL, nthreads, flags);
    ret = ovTicks();
    ovRecord(fn, (unsigned) ovRegion.team, call, ret);
    ovBoundary = ret;                   /* the recording itself is charged to "after:fn" */
    ovCurName = NULL;
    ovCurFn = fn;
}

#define OV_WAIT(field, count, call) do { \
        OvThread* self_ = ovSelf(); uint64_t t0_ = ovTicks(); \
        call; \
        if (self_) { self_->field += ovTicks() - t0_; self_->count++; } \
    } while (0)

void __real_GOMP_barrier(void);
void __wrap_GOMP_barrier(void)
{
    OV_WAIT(wait, barriers, __real_GOMP_barrier());
}

bool __real_GOMP_loop_end(void);
bool __wrap_GOMP_loop_end(void)
{
    bool r;
    OV_WAIT(wait, barriers, r = __real_GOMP_loop_end());
    return r;
}

void __real_GOMP_loop_end_nowait(void);
void __wrap_GOMP_loop_end_nowait(void)
{
    OV_WAIT(sched, loops, __real_GOMP_loop_end_nowait());
}

bool __real_GOMP_loop_nonmonotonic_dynamic_start(long, long, long, long, long*, long*);
bool __wrap_GOMP_loop_nonmonotonic_dynamic_start(long s, long e, long i, long c, long* a, long* b)
{
    bool r;
    OV_WAIT(sched, chunks, r = __real_GOMP_loop_nonmonotonic_dynamic_start(s, e, i, c, a, b));
    return r;
}

bool __real_GOMP_loop_nonmonotonic_dynamic_next(long*, long*);
bool __wrap_GOMP_loop_nonmonotonic_dynamic_next(long* a, long* b)
{
    bool r;
    OV_WAIT(sched, chunks, r = __real_GOMP_loop_nonmonotonic_dynamic_next(a, b));
    return r;
}

bool __real_GOMP_single_start(void);
bool __wrap_GOMP_single_start(void)
{
    bool r;
    OV_WAIT(sched, singles, r = __real_GOMP_single_start());
    return r;
}

void __real_GOMP_critical_start(void);
void __wrap_GOMP_critical_start(void)
{
    OV_WAIT(wait, criticals, __real_GOMP_critical_start());
}

/* ---- report ---- */
static void ovPrintScope(const char* name, const OvAcc* a, double hz, unsigned long steps)
{
    fprintf(stderr, "OVERHEAD_SCOPE scope=%s steps=%lu wall_s=%.9f regions=%lu nested=%lu "
            "region_wall_s=%.9f fork_s=%.9f busy_s=%.9f wait_s=%.9f sched_s=%.9f endidle_s=%.9f "
            "join_s=%.9f fork_last_s=%.9f team_avg=%.3f barriers=%lu loops=%lu chunks=%lu singles=%lu "
            "criticals=%lu\n",
            name, steps, a->wall / hz, a->regions, a->nested, a->regionWall / hz, a->fork / hz,
            a->busy / hz, a->wait / hz, a->sched / hz, a->endidle / hz, a->join / hz, a->forkLast / hz,
            a->regions ? a->teamSum / a->regions : 0.0, a->barriers, a->loops, a->chunks, a->singles,
            a->criticals);
}

static void ovReport(void)
{
    uint64_t now = ovTicks();
    double hz = (double) (now - ovT0) / (omp_get_wtime() - ovW0);
    unsigned long steps = ovMarks ? ovMarks - 1 : 0, i;
    ovCur.wall = (double) (now - ovLastMark);
    fflush(stdout);
    fprintf(stderr, "OVERHEAD_CLOCK ticks_per_s=%.6e\n", hz);
    ovPrintScope("setup", &ovSetup, hz, 0);
    ovPrintScope("steps", &ovSteps, hz, steps);
    ovPrintScope("tail", &ovCur, hz, 0);
    if (steps) {
        double mean = ovStepSum / steps, var = ovStepSq / steps - mean * mean;
        fprintf(stderr, "OVERHEAD_STEP steps=%lu mean_ms=%.6f min_ms=%.6f max_ms=%.6f sd_ms=%.6f\n",
                steps, mean / hz * 1e3, ovStepMin / hz * 1e3, ovStepMax / hz * 1e3,
                (var > 0 ? __builtin_sqrt(var) : 0) / hz * 1e3);
    }
    for (i = 0; i < OV_SITES; ++i) {
        const OvSite* s = &ovSite[i];
        if (s->fn)
            fprintf(stderr, "OVERHEAD_SITE fn=%p calls=%lu wall_s=%.9f fork_s=%.9f busy_s=%.9f "
                    "wait_s=%.9f sched_s=%.9f endidle_s=%.9f join_s=%.9f team_avg=%.3f\n",
                    (void*) s->fn, s->calls, s->wall / hz, s->fork / hz, s->busy / hz, s->wait / hz,
                    s->sched / hz, s->endidle / hz, s->join / hz, s->teamSum / s->calls);
    }
    if (ovSiteOverflow)
        fprintf(stderr, "OVERHEAD_SITE_OVERFLOW regions=%lu\n", ovSiteOverflow);
    for (i = 0; i < OV_LABELS; ++i) {
        const OvLabel* l = &ovLabel[i];
        if (!l->calls)
            continue;
        if (l->name)
            fprintf(stderr, "OVERHEAD_SERIAL label=%s calls=%lu s=%.9f\n", l->name, l->calls, l->ticks / hz);
        else
            fprintf(stderr, "OVERHEAD_SERIAL label=after:%p calls=%lu s=%.9f\n", (void*) l->fn, l->calls,
                    l->ticks / hz);
    }
    if (ovLabelOverflow)
        fprintf(stderr, "OVERHEAD_SERIAL_OVERFLOW intervals=%lu\n", ovLabelOverflow);
}
