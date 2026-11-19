# S13-15 test-only build: the program with nbody_mixeddwarf.c replaced by a copy that has the S8 capture hooks
# (tests/quad_capture.h: generation wall time and the initial-body dump). Same objects and flags as the program.
include Makefile
CAPTURE_SOURCE ?=
.PHONY: s13-15-capture
s13-15-capture: $(OUT)/capture.exe
$(OUT)/capture-mixeddwarf.o: $(CAPTURE_SOURCE) ../tests/quad_capture.h $(OUT)/.build-options
	$(CC) $(CPPFLAGS) $(CFLAGS) -I../tests -I$(UPSTREAM)/nbody/src -MMD -MP -c $< -o $@
$(OUT)/capture.exe: $(filter-out $(OUT)/nbody/src/nbody_mixeddwarf.c.o,$(OBJECTS)) $(OUT)/capture-mixeddwarf.o
	$(CXX) $(COMMON_LDFLAGS) $^ $(COMMON_LDLIBS) -o $@
-include $(OUT)/capture-mixeddwarf.d
