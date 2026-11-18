include Makefile
CAPTURE ?= capture
CAPTURE_PROGRAM := $(CAPTURE)$(if $(filter card,$(TARGET)),.mic,.exe)
.PHONY: capture
capture: $(OUT)/$(CAPTURE_PROGRAM)
$(OUT)/$(CAPTURE).o: ../build/s13/exactness/$(CAPTURE).c ../tests/quad_capture.h $(OUT)/.build-options
	$(CC) $(CPPFLAGS) $(CFLAGS) -I../tests -MMD -MP -c $< -o $@
$(OUT)/$(CAPTURE_PROGRAM): $(filter-out $(OUT)/nbody/src/nbody_mixeddwarf.c.o,$(OBJECTS)) $(OUT)/$(CAPTURE).o
	$(CXX) $(COMMON_LDFLAGS) $^ $(COMMON_LDLIBS) -o $@
-include $(OUT)/$(CAPTURE).d
