"""S13-17 knc-twin inputs for the outlier pass (run from this folder: python make_inputs.py).
Writes bodies.bin (3.7 MB, not kept in git; its SHA-256 is in sim-orig2/result.json), use.bin, var.bin,
ave.bin, hist.bin, zeros.bin, stack.bin and the expected bin sums. 40,000 96-byte body records with the
int16 type at offset 48, the 5,000 light bodies first; 27 bins; 80% of light bodies in the histogram;
integer values so that sums and squares are exact; bin sigma 10 and cut 2.5 sigma: no outliers.
The kernel inits (orig-init.json, compact-init.json) were written by the same session script."""
import struct, random
random.seed(1717)
N, NL, BINS = 40000, 5000, 27
bodies = bytearray(N * 96)
for i in range(N):
    struct.pack_into('<h', bodies, i * 96 + 48, 1 if i < NL else -1)
open('bodies.bin', 'wb').write(bodies)
use = []; var = []
for i in range(NL):
    inb = random.random() < 0.8
    use.append(float(random.randrange(BINS)) if inb else -1.0)
    var.append(float(random.randint(-20, 20)))
open('use.bin', 'wb').write(struct.pack(f'<{NL}d', *use))
open('var.bin', 'wb').write(struct.pack(f'<{NL}d', *var))
ave = [float(random.randint(-3, 3)) for _ in range(BINS)]
open('ave.bin', 'wb').write(struct.pack(f'<{BINS}d', *ave))
hist = bytearray(8456 + 64 * BINS)
for b in range(BINS):
    struct.pack_into('<d', hist, 8456 + 64 * b, 10.0)
open('hist.bin', 'wb').write(hist)
ts = [0.0] * BINS; tq = [0.0] * BINS
for u, v in zip(use, var):
    if u >= 0:
        k = int(u); ts[k] += v; tq[k] += v * v
open('sum_expected.bin', 'wb').write(struct.pack(f'<{BINS}d', *ts))
open('sqr_expected.bin', 'wb').write(struct.pack(f'<{BINS}d', *tq))
open('zeros.bin', 'wb').write(struct.pack(f'<{BINS}d', *([0.0] * BINS)))
open('stack.bin', 'wb').write(bytes(512))
