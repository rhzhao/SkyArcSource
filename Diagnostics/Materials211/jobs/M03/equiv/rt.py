"""float32 runtime with WGSL semantics for the harness."""
import numpy as np, struct as _s
F = np.float32
class V(np.ndarray):
    def __new__(cls, a): return np.asarray(a, dtype=np.float32).view(cls)
    def __getattr__(self, k):
        if k and all(c in 'xyzwrgba' for c in k):
            idx = ['xyzw'.find(c) if c in 'xyzw' else 'rgba'.find(c) for c in k]
            return F(np.ndarray.__getitem__(self, idx[0])) if len(idx) == 1 else V([np.ndarray.__getitem__(self, i) for i in idx])
        raise AttributeError(k)
def _flat(args):
    r = []
    for a in args:
        if isinstance(a, np.ndarray): r += list(a)
        else: r.append(a)
    return r
def mk(n):
    def f(*a):
        v = _flat(a)
        if len(v) == 1: v = v * n
        assert len(v) == n
        return V(v)
    return f
vec2f, vec3f, vec4f = mk(2), mk(3), mk(4)
def vec2u(*a): return V(np.floor(np.asarray(_flat(a), dtype=np.float32)))
def _w(x): return V(x) if isinstance(x, np.ndarray) and x.shape else F(x)
def clamp(x, a, b): return _w(np.minimum(np.maximum(x, a), b))
def sat(x): return clamp(x, F(0), F(1))
def smoothstep(a, b, x):
    t = clamp((x - a) / (b - a), F(0), F(1)); return _w(t * t * (F(3) - F(2) * t))
def mix(a, b, t): return _w(a + (b - a) * t)
def fract(x): return _w(x - np.floor(x))
def floor(x): return _w(np.floor(x))
def abs_(x): return _w(np.abs(x))
def sin(x): return _w(np.sin(x)); 
def cos(x): return _w(np.cos(x))
def exp(x): return _w(np.exp(x))
def pow(a, b): return _w(np.power(a, b))
def max_(a, b): return _w(np.maximum(a, b))
def min_(a, b): return _w(np.minimum(a, b))
def dot(a, b): return F(np.sum(a * b, dtype=np.float32))
def length(a): return F(np.sqrt(dot(a, a)))
def normalize(a): return V(a / length(a))
def reflect(i, n): return V(i - F(2) * dot(n, i) * n)
def select(f, t, c): return t if c else f
def all_(x): return bool(np.all(x))
def any_(x): return bool(np.any(x))
def rotate(v, a): return vec2f(cos(a)*v.x-sin(a)*v.y, sin(a)*v.x+cos(a)*v.y)
def _h(*xs):
    h = 2166136261
    for x in xs:
        h = ((h ^ _s.unpack('<I', _s.pack('<f', float(x)))[0]) * 16777619) & 0xffffffff
    return F((h >> 8) / 16777215.0)
def noise(p): return _h(1, *np.floor(p * F(4)))   # coarse: keeps it a pure function of input
def noise3(p): return _h(2, *np.floor(p * F(4)))
def fbm(p):
    r = np.array([[1.58, -1.29], [1.29, 1.58]], dtype=np.float32)  # mat2x2f column-major
    u = V(p); s = F(0); k = F(.53)
    for i in range(5):
        s = s + k * noise(u); u = V(r @ u + F(1.43)); k = k * F(.5)
    return s
