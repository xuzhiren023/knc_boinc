# S13-19 round 3 (sourced by scripts/build-release.sh and scripts/build-s13-19.sh): card builds take their code
# options from a config file only.
#   config_make CONFIG MAKE_ARGS...
# runs make in a subshell that first unsets every variable mk/Makefile or mk/sources.mk reads with ?= (except the
# tool and job settings TOOLCHAIN, TARGET and LTO_JOBS), then sources CONFIG, then passes the S13-19 options
# (PHINIX, PHINIX_AUTOPAR, LTO, PGO, PGO_PROFILE, NO_BUILTIN) and EXTRA_CFLAGS on the command line with the
# config's values or the Makefile defaults. MAKE_ARGS come last, so a caller's explicit setting (PGO=generate,
# PHASE_TIMERS=1) wins. Nothing exported in the calling shell reaches the compile.
s13_19_code_vars() {
    sed -n 's/^\([A-Z_0-9]*\) ?=.*/\1/p' mk/Makefile mk/sources.mk | sort -u | grep -vxE 'TOOLCHAIN|TARGET|LTO_JOBS'
}
config_make() {
    local config=$1
    shift
    (
        # shellcheck disable=SC2046
        unset MAKEFLAGS GNUMAKEFLAGS MFLAGS MAKEOVERRIDES MAKEFILES CFLAGS_DF8 DF_VECTOR8_MARGIN DFS_TREE TARGET_FLAGS
        unset $(s13_19_code_vars)
        source "$config"
        # Under Git Bash the MSYS runtime would rewrite /cygdrive values passed to Cygwin make (arguments and
        # environment, e.g. KNC_ROOT -> C:/Program Files/Git/cygdrive/...); under Cygwin bash these are no-ops.
        # KNC_ROOT goes on the command line, as the S13-18/S13-19 build scripts always passed it.
        MSYS2_ARG_CONV_EXCL='*' MSYS2_ENV_CONV_EXCL='*' make KNC_ROOT="$KNC_ROOT" PHINIX="${PHINIX-0}" PHINIX_AUTOPAR="${PHINIX_AUTOPAR-1}" LTO="${LTO-0}" PGO="${PGO-}" \
            PGO_PROFILE="${PGO_PROFILE-}" NO_BUILTIN="${NO_BUILTIN-}" EXTRA_CFLAGS="${EXTRA_CFLAGS-}" "$@"
    )
}
