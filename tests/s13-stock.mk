# Add to the normal x86 proof build via -f. No stock code enters the card binaries.
s13_pin := 1e640779f1cabf88aaa49e4db569cfe7e09016c4
$(OUT)/stock-nbody_tree.c $(OUT)/stock-nbody_grav.c: $(OUT)/stock-%.c: | $(OUT)/.build-options
	git --no-optional-locks -c safe.directory="$(abspath $(UPSTREAM))" -C $(UPSTREAM) show $(s13_pin):nbody/src/$*.c > $@.tmp
	mv $@.tmp $@

$(OUT)/stock-force.o: ../tests/s13_stock_force.c $(OUT)/stock-nbody_tree.c $(OUT)/stock-nbody_grav.c $(OUT)/.build-options
	$(CC) $(CPPFLAGS) $(CFLAGS) -I$(OUT) -MMD -MP -c $< -o $@

$(OUT)/walk-stock-proof.exe: $(OBJECTS) $(OUT)/stock-force.o
	$(CXX) $(COMMON_LDFLAGS) -Wl,--wrap=nbGravMap $^ $(COMMON_LDLIBS) -o $@

-include $(OUT)/stock-force.d
