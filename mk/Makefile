.DEFAULT_GOAL := x86
ROOT := ..
UPSTREAM := $(ROOT)/third_party/milkywayathome_client_196
TOOLCHAIN ?= /cygdrive/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/toolchain/cygwin/bin
SHELL := $(TOOLCHAIN)/bash.exe
# Use Cygwin make and tools, not MinGW/MSVC. Override TOOLCHAIN for another installation.
TARGET ?= x86
KNC_ROOT ?= /cygdrive/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/gcc-knc-16.2.0
ifeq ($(TARGET),card)
CC := $(KNC_ROOT)/bin/k1om-mpss-linux-gcc
CXX := $(KNC_ROOT)/bin/k1om-mpss-linux-g++
TARGET_FLAGS := -march=knc
# 256 chunks at 1,024 bodies; 5,000 at 20,000 bodies. See S5-02.
FORCE_CHUNK ?= 4
PROGRAM := milkyway_nbody.mic
else
CC := $(TOOLCHAIN)/gcc
CXX := $(TOOLCHAIN)/g++
PROGRAM := milkyway_nbody.exe
endif
export PATH := $(TOOLCHAIN):$(PATH)
include sources.mk
OUT := $(ROOT)/build/$(TARGET)
OBJECTS := $(addprefix $(OUT)/,$(addsuffix .o,$(SOURCES)))
comma := ,
ifeq ($(STEP_OVERHEAD),1)
OBJECTS += $(OUT)/nbody_step_overhead.o
endif
CPPFLAGS := $(COMMON_CPPFLAGS) -I$(ROOT)/config -I$(ROOT)/src $(addprefix -I$(UPSTREAM)/,$(INCLUDE_DIRS))
ifneq ($(strip $(FORCE_CHUNK)),)
CPPFLAGS += -DNBODY_FORCE_CHUNK=$(FORCE_CHUNK)
endif
# S6-01 is opt-in; enabling the card default remains the lead's call.
VECTOR_GRAVITY ?= 0
WALK_PACKET ?= 0
$(OUT)/nbody/src/nbody_grav.c.o: private CPPFLAGS += -DNBODY_WALK_PACKET=$(WALK_PACKET)
CPPFLAGS += -DNBODY_VECTOR_GRAVITY=$(VECTOR_GRAVITY)
PHASE_TIMERS ?= 0
STATIC_INTEGRATE ?= 0
CPPFLAGS += -DNBODY_PHASE_TIMERS=$(PHASE_TIMERS) -DNBODY_STATIC_INTEGRATE=$(STATIC_INTEGRATE)
# S13-16 Instrumentation, off by default: OpenMP region/barrier accounting per step via wrapped libgomp.
# The default build's flags and option files stay byte-identical (nothing is added unless STEP_OVERHEAD=1).
STEP_OVERHEAD ?= 0
ifeq ($(STEP_OVERHEAD),1)
CPPFLAGS += -DNBODY_STEP_OVERHEAD=1
STEP_OVERHEAD_WRAP := GOMP_parallel GOMP_barrier GOMP_loop_end GOMP_loop_end_nowait  GOMP_loop_nonmonotonic_dynamic_start GOMP_loop_nonmonotonic_dynamic_next GOMP_single_start GOMP_critical_start
COMMON_LDFLAGS += $(addprefix -Wl$(comma)--wrap=,$(STEP_OVERHEAD_WRAP))
endif
# S13-17 Performance, off by default: remove serial work between parallel regions. Bit mask:
# 1 walk order listed while the tree is threaded (TREE_VARIANT=5), 2 likelihood inputs read once,
# 4 histogram per-body coordinates in parallel, 8 outlier passes over compact arrays.
# Nothing is added to the flags unless SERIAL_GAPS is set to a non-zero value.
SERIAL_GAPS ?= 0
ifneq ($(filter-out 0,$(SERIAL_GAPS)),)
CPPFLAGS += -DNBODY_SERIAL_GAPS=$(SERIAL_GAPS)
endif
# Independent mixed-dwarf quadrature nodes; explicitly enabled for S8 card.
PARALLEL_QUAD ?= 0
CPPFLAGS += -DNBODY_PARALLEL_QUAD=$(PARALLEL_QUAD)
GEN_PIPELINE ?= 0
CPPFLAGS += -DNBODY_GEN_PIPELINE=$(GEN_PIPELINE)
GEN_PROFILE ?= 0
CPPFLAGS += -DNBODY_GEN_PROFILE=$(GEN_PROFILE)
DF_REUSE ?= 0
DF_SPECIAL ?= 0
DF_VMATH ?= 0
DF_BATCH ?= 0
CPPFLAGS += -DNBODY_DF_BATCH=$(DF_BATCH)
# S13-07: predicted-chain integral memo on top of DF_BATCH. Off by default.
DF_AHEAD ?= 0
CPPFLAGS += -DNBODY_DF_AHEAD=$(DF_AHEAD)
# S13-07: model-constant vector math of the cut-off branch computed once. Requires DF_AHEAD=1.
DF_HOIST ?= 0
ifeq ($(DF_AHEAD),1)
ifneq ($(DF_BATCH),1)
$(error DF_AHEAD requires DF_BATCH=1)
endif
endif
ifeq ($(DF_HOIST),1)
ifneq ($(DF_AHEAD),1)
$(error DF_HOIST requires DF_AHEAD=1)
endif
endif
CPPFLAGS += -DNBODY_DF_HOIST=$(DF_HOIST)
# S13-07 Instrumentation: star-setup body and dSFMT state hashes in the shipped program. Off by default.
SETUP_HASH ?= 0
CPPFLAGS += -DNBODY_SETUP_HASH=$(SETUP_HASH)
DF_VECTOR8 ?= 0
DF_VECTOR8_GUARD ?= 0
DF_VECTOR8_SCALAR_LOG_ATAN ?= 0
CPPFLAGS += -DNBODY_DF_VECTOR8=$(DF_VECTOR8) -DNBODY_DF_VECTOR8_GUARD=$(DF_VECTOR8_GUARD) -DNBODY_DF_VECTOR8_SCALAR_LOG_ATAN=$(DF_VECTOR8_SCALAR_LOG_ATAN)
ifneq ($(strip $(DF_VECTOR8_MARGIN)),)
CPPFLAGS += -DNBODY_DF_VECTOR8_MARGIN=$(DF_VECTOR8_MARGIN)
endif
ifeq ($(DF_VECTOR8),1)
ifneq ($(DF_SPECIAL),1)
$(error DF_VECTOR8 requires DF_SPECIAL=1)
endif
ifeq ($(TARGET),card)
CFLAGS_DF8 := -mveclibabi=knc -fno-math-errno
COMMON_LDLIBS := -lknc_vmath $(COMMON_LDLIBS)
else
DF8_HOST_LIB ?= /cygdrive/c/Users/xuzhi/Documents/gcc_knc/.work/_shared/S10-02/host/libknc_vmath.a
COMMON_LDLIBS := $(DF8_HOST_LIB) $(COMMON_LDLIBS)
endif
endif
ifeq ($(DF_VMATH),1)
ifeq ($(strip $(DFS_TREE)),)
$(error DF_VMATH is an isolated experiment: use scripts/build-s10-df-special.sh)
endif
endif
CPPFLAGS += -DNBODY_DF_SPECIAL=$(DF_SPECIAL) -DNBODY_DF_VMATH=$(DF_VMATH)
DF_VECTOR ?= 0
DF_STATS ?= 0
DF_SOURCE ?=
ifeq ($(DF_VECTOR),1)
ifeq ($(strip $(DF_SOURCE)),)
$(error DF_VECTOR is a rejected experiment: use scripts/build-s9-df.sh with vector=1)
endif
endif
CPPFLAGS += -DNBODY_DF_REUSE=$(DF_REUSE) -DNBODY_DF_VECTOR=$(DF_VECTOR) -DNBODY_DF_STATS=$(DF_STATS)
TREE_VARIANT ?= 0
TREE_IDENTITY ?= 0
WALK_LAYOUT ?= 0
WALK_COUNTERS ?= 0
WALK_PROFILE ?= 0
WALK_PROOF ?= 0
WALK_PREFETCH ?= 0
WALK_HOT ?= 0
WALK_SCHEDULE ?= 0
WALK_ORDER ?= 0
WALK_HUGEPAGES ?= 0
WALK_MEMORY_PROOF ?= 0
CPPFLAGS += -DNBODY_WALK_ORDER=$(WALK_ORDER) -DNBODY_WALK_HUGEPAGES=$(WALK_HUGEPAGES)
CPPFLAGS += -DNBODY_WALK_MEMORY_PROOF=$(WALK_MEMORY_PROOF)
CPPFLAGS += -DNBODY_WALK_PROFILE=$(WALK_PROFILE) -DNBODY_WALK_PROOF=$(WALK_PROOF)
CPPFLAGS += -DNBODY_WALK_PREFETCH=$(WALK_PREFETCH) -DNBODY_WALK_HOT=$(WALK_HOT) -DNBODY_WALK_SCHEDULE=$(WALK_SCHEDULE)
CPPFLAGS += -DNBODY_TREE_VARIANT=$(TREE_VARIANT) -DNBODY_TREE_IDENTITY=$(TREE_IDENTITY)
CPPFLAGS += -DNBODY_WALK_LAYOUT=$(WALK_LAYOUT) -DNBODY_WALK_COUNTERS=$(WALK_COUNTERS)
# PGO is opt-in; both compilation and linking need its runtime flags.
PGOFLAGS ?=
CFLAGS := $(PGOFLAGS) $(COMMON_CFLAGS) $(TARGET_FLAGS) $(C_LANGUAGE_FLAGS)
CFLAGS += $(CFLAGS_DF8)
CXXFLAGS := $(PGOFLAGS) $(COMMON_CFLAGS) $(TARGET_FLAGS) $(CXX_LANGUAGE_FLAGS)
# S13-15 Correctness/portability: extra compile flags for one build (the shareable x86 build passes
# -ffile-prefix-map so no build-machine path is embedded). Empty by default: default flags unchanged.
EXTRA_CFLAGS ?=
ifneq ($(strip $(EXTRA_CFLAGS)),)
CFLAGS += $(EXTRA_CFLAGS)
CXXFLAGS += $(EXTRA_CFLAGS)
endif
# Always local scratch, even when invoked directly from a fresh checkout.
export TMPDIR := $(shell $(TOOLCHAIN)/cygpath -am $(ROOT)/build/tmp)
export TMP := $(TMPDIR)
export TEMP := $(TMPDIR)
ifeq ($(TARGET),card)
# DT_RPATH, not RUNPATH: dependencies of bundled runtimes must find peers too.
COMMON_LDFLAGS += -Wl,--disable-new-dtags,-rpath,'$$ORIGIN:$$ORIGIN/../lib'
endif
ifeq ($(TARGET),card)
ifeq ($(DF_VECTOR),1)
CFLAGS += -mveclibabi=knc
endif
endif
COMMON_LDFLAGS += $(PGOFLAGS)
.PHONY: x86 card program
# S13-18: the card compiler's identity (driver, cc1 and cc1plus hashes, VERSION text), so a prefix reinstalled in
# place at the same KNC_ROOT path also rebuilds every object. Hashed once per make invocation.
ifeq ($(TARGET),card)
KNC_LIBEXEC := $(KNC_ROOT)/libexec/gcc/k1om-mpss-linux/16.2.0
KNC_IDENTITY := $(subst ',,$(shell cd $(KNC_ROOT) && $(TOOLCHAIN)/sha256sum bin/k1om-mpss-linux-gcc.exe \
    bin/k1om-mpss-linux-g++.exe $(KNC_LIBEXEC)/cc1.exe $(KNC_LIBEXEC)/cc1plus.exe 2>&1; \
    $(TOOLCHAIN)/cat VERSION 2>/dev/null || echo '(no VERSION file)'))
endif
# Track the complete compile/link configuration, including command-line flags, the compiler drivers and (card)
# their identity (S13-18: a KNC_ROOT change or an in-place reinstall rebuilds every object). Integration
# experiments must not silently reuse objects from another variant.
.PHONY: build-config-check
build-config-check:
$(OUT)/.build-options: build-config-check
	@$(TOOLCHAIN)/mkdir -p $(OUT)
	@printf '%s\n' '$(CC)' '$(CXX)' '$(KNC_IDENTITY)' '$(CPPFLAGS)' '$(CFLAGS)' '$(CXXFLAGS)' '$(COMMON_LDFLAGS)' '$(COMMON_LDLIBS)' > $@.tmp
	@$(TOOLCHAIN)/cmp -s $@.tmp $@ || $(TOOLCHAIN)/cp $@.tmp $@
	@$(TOOLCHAIN)/rm -f $@.tmp
$(OBJECTS): $(OUT)/.build-options
# Reusing an OUT directory must not silently keep the other macro setting.
.PHONY: phase-config-check
phase-config-check:
$(OUT)/.phase-options: phase-config-check
	@$(TOOLCHAIN)/mkdir -p $(OUT)
	@printf '%s\n' '$(PHASE_TIMERS) $(STATIC_INTEGRATE)$(if $(filter 1,$(STEP_OVERHEAD)), step-overhead)' > $@.tmp
	@$(TOOLCHAIN)/cmp -s $@.tmp $@ || $(TOOLCHAIN)/cp $@.tmp $@
	@$(TOOLCHAIN)/rm -f $@.tmp
$(addprefix $(OUT)/nbody/src/,$(addsuffix .c.o,main nbody nbody_plain nbody_grav)): $(OUT)/.phase-options
.PHONY: vector-config-check
vector-config-check:
$(OUT)/.vector-gravity: vector-config-check
	@$(TOOLCHAIN)/mkdir -p $(OUT)
	@printf '%s\n' '$(VECTOR_GRAVITY) $(WALK_PACKET)' > $@.tmp
	@$(TOOLCHAIN)/cmp -s $@.tmp $@ || $(TOOLCHAIN)/cp $@.tmp $@
	@$(TOOLCHAIN)/rm -f $@.tmp
$(OUT)/nbody/src/nbody_grav.c.o: $(OUT)/.vector-gravity
.PHONY: quad-config-check
quad-config-check:
$(OUT)/.parallel-quad: quad-config-check
	@$(TOOLCHAIN)/mkdir -p $(OUT)
	@echo '$(PARALLEL_QUAD)' > $@.tmp
	@$(TOOLCHAIN)/cmp -s $@.tmp $@ || $(TOOLCHAIN)/cp $@.tmp $@
	@$(TOOLCHAIN)/rm -f $@.tmp
$(OUT)/nbody/src/nbody_mixeddwarf.c.o: $(OUT)/.parallel-quad
x86:
	$(MAKE) TARGET=x86 program
card:
	$(MAKE) TARGET=card program
	$(SHELL) ../scripts/package_card.sh
program: $(OUT)/$(PROGRAM)
$(OUT)/$(PROGRAM): $(OBJECTS) Makefile
	$(CXX) $(COMMON_LDFLAGS) $(OBJECTS) $(COMMON_LDLIBS) -o $@
$(OUT)/%.c.o: $(UPSTREAM)/%.c sources.mk Makefile $(wildcard $(ROOT)/config/*.h) $(ROOT)/src/knc_graphics_format.h
	@$(TOOLCHAIN)/mkdir -p $(dir $@) ../build/tmp
	$(CC) $(CPPFLAGS) $(CFLAGS) -MMD -MP -c $< -o $@
$(OUT)/%.cc.o: $(UPSTREAM)/%.cc sources.mk Makefile $(wildcard $(ROOT)/config/*.h) $(ROOT)/src/knc_graphics_format.h
	@$(TOOLCHAIN)/mkdir -p $(dir $@) ../build/tmp
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -MMD -MP -c $< -o $@
ifneq ($(strip $(DF_SOURCE)),)
$(OUT)/nbody/src/nbody_mixeddwarf.c.o: $(DF_SOURCE) $(dir $(DF_SOURCE))../include/nbody_df_vector.h
	@$(TOOLCHAIN)/mkdir -p $(dir $@) ../build/tmp
	$(CC) $(CPPFLAGS) $(CFLAGS) -I$(dir $(DF_SOURCE))../include -MMD -MP -c $(DF_SOURCE) -o $@
endif
$(OUT)/nbody_step_overhead.o: $(ROOT)/src/nbody_step_overhead.c $(ROOT)/src/nbody_step_overhead.h $(OUT)/.build-options
	@$(TOOLCHAIN)/mkdir -p $(dir $@) ../build/tmp
	$(CC) $(CPPFLAGS) $(CFLAGS) -MMD -MP -c $< -o $@
$(filter $(OUT)/nbody/src/nbody_lua%,$(OBJECTS)): CPPFLAGS += $(NBODY_LUA_CPPFLAGS)
$(filter $(OUT)/milkyway/src/milkyway_lua%,$(OBJECTS)): CPPFLAGS += $(MW_LUA_CPPFLAGS)
-include $(OBJECTS:.o=.d)

include boinc.mk

# S13-15 Correctness/portability, off by default: BOINC_APP=1 builds the x86 science app as a BOINC application
# linked against the pinned BOINC 8.2.8 API (build/boinc/libboinc_api.a), as the stock 1.96 app is. The BOINC
# C++ glue (milkyway_boinc_util.cc) takes the library's own Cygwin/Win32 flags so APP_INIT_DATA matches its layout;
# the C sources see only boinc_api.h's C interface. Nothing changes unless BOINC_APP=1.
BOINC_APP ?= 0
ifeq ($(BOINC_APP),1)
ifneq ($(TARGET),x86)
$(error BOINC_APP=1 is the x86 build only)
endif
CPPFLAGS += -DBOINC_APPLICATION=1 -I$(BOINC)/api -I$(BOINC)/lib
$(OUT)/milkyway/src/milkyway_boinc_util.cc.o: private CPPFLAGS += $(filter-out -DHAVE_CONFIG_H,$(BOINC_CPPFLAGS))
COMMON_LDLIBS += $(BOINC_OUT)/libboinc_api.a $(BOINC_LDLIBS)
$(OUT)/$(PROGRAM): $(BOINC_OUT)/libboinc_api.a
endif

include graphics.mk

# S11 host checkpoint I/O probe. Uses the actual standalone writer/scheduler.
.PHONY: checkpoint-cost
checkpoint-cost: $(OUT)/checkpoint_cost.exe
$(OUT)/checkpoint_cost.o: $(ROOT)/tests/checkpoint_cost.c $(OUT)/.build-options
	$(CC) $(CPPFLAGS) $(CFLAGS) -c $< -o $@
$(OUT)/checkpoint_cost.exe: $(OUT)/checkpoint_cost.o $(filter-out $(OUT)/nbody/src/main.c.o,$(OBJECTS))
	$(CXX) $(COMMON_LDFLAGS) $^ $(COMMON_LDLIBS) -o $@
