import numpy as np
METRIC_INNER_PRODUCT = 0
class Index: pass
class IndexFlatIP(Index):
    def __init__(self, d): self.d, self.metric_type, self.v = d, 0, np.zeros((0, d), "float32")
    @property
    def ntotal(self): return len(self.v)
    def add(self, x): self.v = np.vstack([self.v, x])
    def search(self, q, k):
        s = q @ self.v.T; o = np.argsort(-s, axis=1, kind="stable")[:, :k]
        return np.take_along_axis(s, o, 1), o
