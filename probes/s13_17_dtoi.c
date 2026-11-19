/* S13-17 repro for GCC-KNC (class A): truncating double -> int in a scalar loop.
 * GCC-KNC 16.2.0-4 -O3 -march=knc emits, per element, fnstcw / or / fldcw (round-to-zero) / fistpl /
 * fldcw (restore) through memory: the x87 control-word dance, because K1OM has no SSE cvttsd2si and
 * no fisttp. In MilkyWay@home N-body's outlier pass (`Histindex = (int) use_body[counter]`) this is
 * the binding cost after S13-17 (knc-twin: x87 serialization and same-context spacing, 98 cycles per
 * element in a loop with a few loads and adds). IMCI can truncate in a vector register
 * (vcvtfxpntpd2dq with rz, low lane) or the control word could be switched once per loop.
 *   k1om-mpss-linux-gcc -O3 -march=knc -S probes/s13_17_dtoi.c   (count fldcw in the loop)
 */
void bins(const double* use, const double* var, double* sum, int n)
{
    int i;
    for (i = 0; i < n; ++i)
        if (use[i] >= 0)
            sum[(int) use[i]] += var[i];
}
