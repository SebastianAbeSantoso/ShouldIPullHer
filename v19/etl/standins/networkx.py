"""Small stand-in for the parts of networkx the project uses. Test harness only."""
class MultiDiGraph:
    def __init__(self):
        self.graph, self._n, self._out, self._in = {}, {}, {}, {}
        self._keys = {}
    def _touch(self, n):
        if n not in self._n:
            self._n[n] = {}; self._out[n] = []; self._in[n] = []
    def add_node(self, n, **a): self._touch(n); self._n[n].update(a)
    def add_edge(self, u, v, **a):
        self._touch(u); self._touch(v)
        self._out[u].append((u, v, a)); self._in[v].append((u, v, a))
        self._keys.setdefault((u, v), []).append(a)
    def __contains__(self, n): return n in self._n
    def __iter__(self): return iter(self._n)
    class _Nodes:
        def __init__(s, g): s.g = g
        def __getitem__(s, n): return s.g._n[n]
        def __call__(s, data=False): return list(s.g._n.items()) if data else list(s.g._n)
        def __iter__(s): return iter(s.g._n)
    @property
    def nodes(self): return self._Nodes(self)
    def out_edges(self, n, data=False):
        by = {}
        for u, v, a in self._out[n]: by.setdefault(v, []).append((u, v, a))
        return [e for es in by.values() for e in es]
    def in_edges(self, n, data=False):
        by = {}
        for u, v, a in self._in[n]: by.setdefault(u, []).append((u, v, a))
        return [e for es in by.values() for e in es]
    def edges(self, data=False, keys=False):
        if keys: return [(u, v, i, a) for (u, v), k in self._keys.items() for i, a in enumerate(k)]
        return [e for n in self._n for e in self.out_edges(n)]
    def remove_edges_from(self, gone):
        dead = {id(self._keys[(u, v)][k]) for u, v, k in gone}
        for side in (self._out, self._in):
            for n in side: side[n] = [e for e in side[n] if id(e[2]) not in dead]
        self._keys = {p: left for p, k in self._keys.items() if (left := [a for a in k if id(a) not in dead])}
    def number_of_nodes(self): return len(self._n)
    def number_of_edges(self): return sum(map(len, self._out.values()))
    def get_edge_data(self, u, v, default=None):
        k = self._keys.get((u, v)); return dict(enumerate(k)) if k else default
