# S13-07 diagnostic generators: one release-option object tree, one generator TU per variant.
include Makefile
V ?= batch
VFLAGS ?=
.PHONY: s13-capture
s13-capture: $(OUT)/$(V).exe
$(OUT)/$(V).o: ../build/s13-setup/src/$(V).c ../tests/s13_setup_capture.h ../src/nbody_df_batch.h ../src/nbody_df_ahead.h ../src/nbody_df_hoist.h ../src/nbody_df_vector8.h $(OUT)/.build-options
	$(CC) $(CPPFLAGS) $(VFLAGS) $(CFLAGS) -I../tests -I../build/s13-setup/src -c $< -o $@
$(OUT)/$(V).exe: $(filter-out $(OUT)/nbody/src/nbody_mixeddwarf.c.o,$(OBJECTS)) $(OUT)/$(V).o
	$(CXX) $(COMMON_LDFLAGS) $^ $(COMMON_LDLIBS) -o $@
# Card timing binary with DF_AHEAD=1 (and DF_HOIST=1): the release object tree plus one generator object.
DFA_OUT ?= $(OUT)/ahead
DFA_FLAGS ?= -UNBODY_DF_AHEAD -DNBODY_DF_AHEAD=1
$(DFA_OUT)/nbody_mixeddwarf.ahead.o: $(UPSTREAM)/nbody/src/nbody_mixeddwarf.c ../src/nbody_df_batch.h ../src/nbody_df_ahead.h ../src/nbody_df_hoist.h ../src/nbody_df_vector8.h $(OUT)/.build-options
	$(CC) $(CPPFLAGS) $(DFA_FLAGS) $(CFLAGS) -c $< -o $@
$(DFA_OUT)/milkyway_nbody.mic: $(filter-out $(OUT)/nbody/src/nbody_mixeddwarf.c.o,$(OBJECTS)) $(DFA_OUT)/nbody_mixeddwarf.ahead.o
	$(CXX) $(COMMON_LDFLAGS) $^ $(COMMON_LDLIBS) -o $@
