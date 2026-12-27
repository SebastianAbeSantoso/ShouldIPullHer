"""How far apart are the vectors of two builds, for example from two machines?

    python compare_vectors.py output/index/vectors.npy other/index/vectors.npy

Prints the largest difference in one number, and for how many passages the ten closest other passages change or change places."""
import sys

import numpy as np

a, b = (np.load(p) for p in sys.argv[1:3])
if a.shape != b.shape:
    raise SystemExit(f"Different sizes: {a.shape} and {b.shape}")
near = lambda v: np.argsort(-(v @ v.T), axis=1, kind="stable")[:, :10]
x, y = near(a), near(b)
print("same bytes:", a.tobytes() == b.tobytes(), "| largest difference:", float(np.abs(a - b).max()))
print("of", len(a), "passages, other ten closest:", sum(set(p) != set(q) for p, q in zip(x, y)), "| other order:", int((x != y).any(axis=1).sum()))
