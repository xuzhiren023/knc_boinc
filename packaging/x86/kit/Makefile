# MilkyWay@home N-body 1.96 with exact speed-ups: x86-64 build with GNU make and GCC (written for Linux).
#   make -j8                         the fast build (PROFILE=release), build/release/milkyway_nbody
#   make -j8 PROFILE=exact           the fast build without the vector star setup: exact by construction, slower setup
#   make -j8 PROFILE=stock           the same source with every speed-up off: stock 1.96 behaviour, for comparison
#   make -j8 BOINC_DIR=/path/boinc   a BOINC application (needs a built BOINC 8.2.8 tree, see BUILDING.md; untested)
# Do not add -march=..., -ffast-math or -ffp-contract=fast: results must stay bit-identical to stock 1.96.
.DEFAULT_GOAL := all
PROFILE ?= release
ifeq ($(origin CC),default)
CC := gcc
endif
ifeq ($(origin CXX),default)
CXX := g++
endif
UPSTREAM := upstream
# The Windows build (Cygwin GCC 14.4) used -O3 for the fast profile; the stock profile uses the upstream-like -O2.
ifneq ($(filter release exact,$(PROFILE)),)
OPTFLAGS ?= -O3
else
OPTFLAGS ?= -O2
endif
include sources.mk
# BOINC builds go to their own directory (build/<profile>-boinc): the objects differ.
OUT := build/$(PROFILE)$(if $(strip $(BOINC_SRC)$(BOINC_DIR)),-boinc)
# -D sets recorded from the Windows build's own compile lines (mk/Makefile of knc-boinc, ticket S13-15).
DEFS_release := @RELEASE_DEFS@
DEFS_stock := @STOCK_DEFS@
# Exact by construction: the release without the guarded vector star setup (and the options that need it).
VECTOR_SETUP := DF_BATCH DF_AHEAD DF_HOIST DF_VECTOR8 DF_VECTOR8_GUARD
DEFS_exact := $(filter-out $(foreach o,$(VECTOR_SETUP),-DNBODY_$(o)=1),$(DEFS_release))  $(foreach o,$(VECTOR_SETUP),-DNBODY_$(o)=0)
ifeq ($(DEFS_$(PROFILE)),)
$(error PROFILE must be release, exact or stock)
endif
CPPFLAGS := $(COMMON_CPPFLAGS) -Iconfig -Ilocal $(addprefix -I$(UPSTREAM)/,$(INCLUDE_DIRS)) $(DEFS_$(PROFILE))
CFLAGS := $(COMMON_CFLAGS) $(C_LANGUAGE_FLAGS)
CXXFLAGS := $(COMMON_CFLAGS) $(CXX_LANGUAGE_FLAGS)
LDFLAGS := $(COMMON_LDFLAGS)
LDLIBS := $(COMMON_LDLIBS)
OBJECTS := $(addprefix $(OUT)/,$(addsuffix .o,$(SOURCES)))

# Vector exp and pow used by the fast star setup (GCC-KNC libknc_vmath, from Arm optimized-routines).
# Flags of GCC-KNC tools/knc_vmath.py; on x86-64 these objects were byte-identical to the validated library.
VMATH_UNITS := libknc_vmath/vmath_exp.c libknc_vmath/vmath_pow.c \
 native/upstream/arm-optimized-routines-v26.01-dp/math/exp_data.c \
 native/upstream/arm-optimized-routines-v26.01-dp/math/log_data.c \
 native/translation/math_algorithms/pow_e8/upstream/pow_log_data.c
VMATH_FLAGS := -std=gnu11 -O2 -Wall -Wno-psabi $(addprefix -Ivmath/,libknc_vmath \
 native/upstream/arm-optimized-routines-v26.01-dp/math native/translation/math_algorithms/e_width_experiment \
 native/translation/math_algorithms/pow_e8)
VMATH_OBJECTS := $(addprefix $(OUT)/vmath/,$(notdir $(VMATH_UNITS:.c=.o)))
ifeq ($(PROFILE),release)
LDLIBS := $(OUT)/libknc_vmath_x86.a $(LDLIBS)
PROGRAM_DEPS := $(OUT)/libknc_vmath_x86.a
endif

ifneq ($(strip $(BOINC_DIR)),)
CPPFLAGS += -DBOINC_APPLICATION=1 -I$(BOINC_DIR) -I$(BOINC_DIR)/api -I$(BOINC_DIR)/lib
LDLIBS += $(BOINC_DIR)/api/libboinc_api.a $(BOINC_DIR)/lib/libboinc.a -lpthread
endif

# Windows (Cygwin) BOINC executable, as shipped: BOINC_SRC = a BOINC 8.2.8 checkout with
# patches/boinc/cygwin-win32.patch applied (BUILDING.md). The app-side BOINC library is compiled here with the
# BOINC Win32 API under Cygwin (same sources and flags as knc-boinc mk/boinc.mk); milkyway_boinc_util.cc takes the
# library's flags so APP_INIT_DATA matches its layout.
ifneq ($(strip $(BOINC_SRC)),)
BOINC_OUT := $(OUT)/boinc
BOINC_SOURCES := api/boinc_api.cpp api/graphics2_util.cpp lib/app_ipc.cpp \
 lib/filesys.cpp lib/parse.cpp lib/util.cpp lib/shmem.cpp lib/miofile.cpp \
 lib/coproc.cpp lib/wslinfo.cpp lib/opencl_boinc.cpp lib/procinfo.cpp lib/procinfo_win.cpp lib/mfile.cpp \
 lib/str_util.cpp lib/diagnostics.cpp lib/diagnostics_win.cpp lib/proc_control.cpp lib/mem_usage.cpp \
 lib/hostinfo.cpp lib/prefs.cpp lib/proxy_info.cpp lib/url.cpp lib/win_util.cpp
BOINC_OBJECTS := $(addprefix $(BOINC_OUT)/,$(BOINC_SOURCES:.cpp=.o))
BOINC_CPPFLAGS := -D_WIN32 -D_WIN64 -DWIN32 -DHAVE_CONFIG_H -include config.h \
 -Iconfig/boinc -I$(BOINC_SRC) -I$(BOINC_SRC)/lib -I$(BOINC_SRC)/api
BOINC_CXXFLAGS := -O2 -std=gnu++17 -ffunction-sections -fdata-sections
BOINC_LDLIBS := -ladvapi32 -lpsapi -luser32 -lshell32 -lole32 -lws2_32
CPPFLAGS += -DBOINC_APPLICATION=1 -I$(BOINC_SRC)/api -I$(BOINC_SRC)/lib
$(OUT)/milkyway/src/milkyway_boinc_util.cc.o: private CPPFLAGS += $(filter-out -DHAVE_CONFIG_H,$(BOINC_CPPFLAGS))
LDLIBS += $(BOINC_OUT)/libboinc_api.a $(BOINC_LDLIBS)
PROGRAM_DEPS += $(BOINC_OUT)/libboinc_api.a
$(BOINC_OUT)/libboinc_api.a: $(BOINC_OBJECTS)
	rm -f $@
	ar rcs $@ $^
$(BOINC_OUT)/%.o: $(BOINC_SRC)/%.cpp
	@mkdir -p $(dir $@)
	$(CXX) $(BOINC_CPPFLAGS) $(BOINC_CXXFLAGS) -c $< -o $@
endif

.PHONY: all clean
all: $(OUT)/milkyway_nbody
$(OUT)/milkyway_nbody: $(OBJECTS) $(PROGRAM_DEPS)
	$(CXX) $(LDFLAGS) $(OBJECTS) $(LDLIBS) -o $@
$(OUT)/%.c.o: $(UPSTREAM)/%.c
	@mkdir -p $(dir $@)
	$(CC) $(CPPFLAGS) $(CFLAGS) -MMD -MP -c $< -o $@
$(OUT)/%.cc.o: $(UPSTREAM)/%.cc
	@mkdir -p $(dir $@)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -MMD -MP -c $< -o $@
$(filter $(OUT)/nbody/src/nbody_lua%,$(OBJECTS)): CPPFLAGS += $(NBODY_LUA_CPPFLAGS)
$(filter $(OUT)/milkyway/src/milkyway_lua%,$(OBJECTS)): CPPFLAGS += $(MW_LUA_CPPFLAGS)
$(OUT)/libknc_vmath_x86.a: $(VMATH_OBJECTS)
	rm -f $@
	ar rcs $@ $^
define vmath_rule
$(OUT)/vmath/$(notdir $(1:.c=.o)): vmath/$(1)
	@mkdir -p $$(dir $$@)
	$$(CC) $$(VMATH_FLAGS) -c $$< -o $$@
endef
$(foreach unit,$(VMATH_UNITS),$(eval $(call vmath_rule,$(unit))))
clean:
	rm -rf build
-include $(OBJECTS:.o=.d)
