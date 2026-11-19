/* S13-16 Instrumentation: step boundaries for the OpenMP overhead accounting in
 * src/nbody_step_overhead.c. Off by default; STEP_OVERHEAD=1 links the module and wraps libgomp. */
#ifndef NBODY_STEP_OVERHEAD_H
#define NBODY_STEP_OVERHEAD_H
#ifndef NBODY_STEP_OVERHEAD
#define NBODY_STEP_OVERHEAD 0
#endif
#if NBODY_STEP_OVERHEAD
void nbOverheadStepMark(void);
#define NB_OVERHEAD_STEP() nbOverheadStepMark()
#else
#define NB_OVERHEAD_STEP() ((void) 0)
#endif
#endif
