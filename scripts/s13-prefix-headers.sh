# Some installations restrict the generated syslimits.h. Use its GCC source
# and matching limits.h for both sides of the comparison in that case.
headers=lib/gcc/k1om-mpss-linux/16.2.0/include
if ! cat "$shared/gcc-knc-16.2.0-4/$headers/syslimits.h" >/dev/null 2>&1; then
    inc=$1/limits
    mkdir -p "$inc"
    cmp "$shared/gcc-knc-16.2.0/$headers/limits.h" "$shared/gcc-knc-16.2.0-4/$headers/limits.h"
    cmp "$shared/gcc-knc-16.2.0/$headers/syslimits.h" "$shared/gcc-4/gcc/gsyslimits.h"
    cmp -s "$shared/gcc-knc-16.2.0-4/$headers/limits.h" "$inc/limits.h" || cp "$shared/gcc-knc-16.2.0-4/$headers/limits.h" "$inc/"
    cmp -s "$shared/gcc-4/gcc/gsyslimits.h" "$inc/syslimits.h" || cp "$shared/gcc-4/gcc/gsyslimits.h" "$inc/syslimits.h"
    export C_INCLUDE_PATH="../$inc" CPLUS_INCLUDE_PATH="../$inc"
fi
