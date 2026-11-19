# S13-16: print the compile flags of the selected build (used with -f Makefile).
.PHONY: print-flags
print-flags:
	@echo '$(CPPFLAGS) $(CFLAGS)'
