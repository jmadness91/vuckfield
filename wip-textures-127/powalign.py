"""#135: do numpy's float32 power (the sRGB curves) and friends give the same bits for the same values at different
memory offsets, or for an element in the vector body against the scalar tail?

usage: python -I powalign.py"""
import numpy as np

print("numpy", np.__version__)
rng = np.random.default_rng(1)
x = rng.random(1_000_003).astype(np.float32)


def at(a, off):
    buf = np.empty(a.nbytes + 128, np.uint8)
    base = (-buf.ctypes.data) % 64
    v = buf[base + off: base + off + a.nbytes].view(a.dtype)
    v[...] = a
    return v


for name, f in (("x**2.4", lambda a: a ** 2.4), ("x**(1/2.4)", lambda a: a ** (1 / 2.4)),
                ("((x+0.055)/1.055)**2.4", lambda a: ((a + 0.055) / 1.055) ** 2.4),
                ("exp", np.exp), ("log", np.log), ("x*255", lambda a: a * 255)):
    ref = f(at(x, 0))
    diff = {off: int((f(at(x, off)) != ref).sum()) for off in (4, 8, 12, 16, 32, 60)}
    # the same element alone (scalar path) against inside the array
    single = sum(int(f(x[i:i + 1])[0] != ref[i]) for i in range(0, 1_000_003, 997))
    print(f"{name:24s} offsets -> differing elements {diff}; single-element calls differing {single} of 1004")
