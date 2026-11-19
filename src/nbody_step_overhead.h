/* S13-16 Instrumentation: step boundaries for the OpenMP overhead accounting in
 * src/nbody_step_overhead.c. Off by default; STEP_OVERHEAD=1 links the module and wraps libgomp. */
#ifndef NBODY_STEP_OVERHEAD_H
#define NBODY_STEP_OVERHEAD_H
#ifndef NBODY_STEP_OVERHEAD
#define NBODY_STEP_OVERHEAD 0
#endif
#if NBODY_STEP_OVERHEAD
void nbOverheadStepMark(void);
/* S13-17: the master's serial code from here to the next region or marker is charged to `label`
 * (a string literal). Serial code after a region with no marker is charged to that region's site. */
void nbOverheadMark(const char* label);
#define NB_OVERHEAD_STEP() nbOverheadStepMark()
#define NB_OVERHEAD_MARK(label) nbOverheadMark(label)
#else
#define NB_OVERHEAD_STEP() ((void) 0)
#define NB_OVERHEAD_MARK(label) ((void) 0)
#endif
#endif
