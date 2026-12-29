import warnings
import numpy as np

H = 0.5            # grid size in mm, set by submit()
N = 1 << 21        # packing base: one int64 per grid point
_rank = np.linalg.matrix_rank

# ---------- packed point sets ----------
def _pack(p):
    q = np.rint(np.asarray(p, float).reshape(-1, 3) / H).astype(np.int64)
    return np.unique(q @ np.array([N * N, N, 1]))

def _unpack(k):
    z = (k + N // 2) % N - N // 2
    r = (k - z) // N
    y = (r + N // 2) % N - N // 2
    return np.stack([(r - y) // N, y, z], -1)

def _minkowski(a, b):
    if len(a) < len(b):
        a, b = b, a
    step = max(1, 20_000_000 // max(1, len(a)))
    parts = [np.unique(np.add.outer(a, b[i:i + step]))
             for i in range(0, len(b), step)]
    return np.unique(np.concatenate(parts))

# ---------- lazy shapes ----------
class Shape:
    """f(M) samples the shape after matrix M. D's columns span the shape."""
    def __init__(self, f, D):
        self.f, self.D = f, np.asarray(D, float)

    def __add__(a, b):
        return Shape(lambda M: np.union1d(a.f(M), b.f(M)), np.hstack([a.D, b.D]))

    def __sub__(a, b):
        D = np.hstack([a.D, b.D])
        def f(M):
            if _rank(M @ D) == _rank(D):
                return np.setdiff1d(a.f(M), b.f(M), assume_unique=True)
            I = np.eye(3)      # M flattens: subtract first, then transform
            k = np.setdiff1d(a.f(I), b.f(I), assume_unique=True)
            return _pack(_unpack(k) * H @ M.T)
        return Shape(f, D)

    def __mul__(a, b):
        b = b if isinstance(b, Shape) else Point(b)
        return Shape(lambda M: _minkowski(a.f(M), b.f(M)), np.hstack([a.D, b.D]))

    def __matmul__(a, v):
        x, y, z = v
        T = np.array([[0, z, -y], [-z, 0, x], [y, -x, 0]], float)
        if _rank(T @ a.D) < _rank(a.D):
            warnings.warn(f"@ {tuple(v)} may flatten this shape", stacklevel=2)
        return a.apply(T)

    def scale(a, k):
        return a.apply(k * np.eye(3))

    def apply(a, T):
        return Shape(lambda M: a.f(M @ T), T @ a.D)

# ---------- primitives ----------
def Point(p):
    p = np.asarray(p, float).reshape(-1, 3)
    return Shape(lambda M: _pack(p @ M.T), p.T)

def _curve(fn, length, D):         # fn maps t in 0..1 to points
    def f(M):
        n = int(np.ceil(2 * length * np.linalg.norm(M, 2) / H)) + 1
        return _pack(fn(np.linspace(0, 1, n)[:, None]) @ M.T)
    return Shape(f, D)

def Line(a, b=None):
    a, b = ((0, 0, 0), a) if b is None else (a, b)
    a, b = np.array(a, float), np.array(b, float)
    return _curve(lambda t: a + t * (b - a), np.linalg.norm(b - a),
                  np.stack([a, b], 1))

def Circle(r):
    def fn(t):
        t = 2 * np.pi * t
        return np.hstack([r * np.cos(t), r * np.sin(t), 0 * t])
    return _curve(fn, 2 * np.pi * r, np.diag([1, 1, 0]))

def Arc(start, mid, end):
    a, b, c = (np.array(p, float) for p in (start, mid, end))
    u, w = b - a, c - a
    n = np.cross(u, w)
    if n @ n < 1e-12:
        raise ValueError("Arc points are in a straight line")
    o = a + (np.cross(n, u) * (w @ w) + np.cross(w, n) * (u @ u)) / (2 * n @ n)
    e1 = a - o
    e2 = np.cross(n / np.linalg.norm(n), e1)
    sweep = np.arctan2((c - o) @ e2, (c - o) @ e1) % (2 * np.pi)
    return _curve(lambda t: o + e1 * np.cos(sweep * t) + e2 * np.sin(sweep * t),
                  np.linalg.norm(e1) * sweep, np.stack([a, b, c], 1))

def _ball(r, dims):
    def f(M):
        step = H / max(np.linalg.norm(M, 2), 1e-9)
        if (np.abs(M) > 1e-9).sum(0).max() > 1:
            step /= 2              # off-axis: oversample to avoid holes
        n = int(r / step + 1e-6)
        g = np.arange(-n, n + 1) * step
        p = np.stack(np.meshgrid(*[g] * dims, indexing="ij"), -1).reshape(-1, dims)
        p = p[(p ** 2).sum(1) <= r * r + 1e-9]
        return _pack(np.pad(p, ((0, 0), (0, 3 - dims))) @ M.T)
    return Shape(f, np.eye(3)[:, :dims])

def Disc(r):   return _ball(r, 2)
def Sphere(r): return _ball(r, 3)

def Rectangle(w, d):
    return Line((-w/2, 0, 0), (w/2, 0, 0)) * Line((0, -d/2, 0), (0, d/2, 0))
def RectangularPrism(w, d, t):
    return Rectangle(w, d) * Line((0, 0, -t/2), (0, 0, t/2))
def Square(a): return Rectangle(a, a)
def Cube(a):   return RectangularPrism(a, a, a)
def Slot(length, r):
    return Line((-length/2, 0, 0), (length/2, 0, 0)) * Disc(r)

# ---------- soften ----------
def _dilate(V, r):                 # r in voxels
    n, Z, out = int(r + 1e-6), V.copy(), np.zeros_like(V)
    for k in range(n + 1):
        if k:
            Z = Z | np.roll(V, k, 2) | np.roll(V, -k, 2)
        for i in range(-n, n + 1):
            for j in range(-n, n + 1):
                s = r * r - i * i - j * j + 1e-6
                if s >= 0 and int(np.sqrt(s)) == k:
                    out |= np.roll(Z, (i, j), (0, 1))
    return out

def _soften(V, r):
    V = _dilate(~_dilate(~V, r), r)      # shrink, grow: outward edges
    return ~_dilate(~_dilate(V, r), r)   # grow, shrink: inward corners

# ---------- surface nets ----------
def _mesh(V):
    F = V.astype(np.float32)
    for ax in range(3):                  # light blur removes the stairs
        F = (np.roll(F, 1, ax) + 2 * F + np.roll(F, -1, ax)) / 4
    F -= 0.5
    I = F > 0
    count = np.zeros([s - 1 for s in F.shape], np.uint8)
    for c in np.ndindex(2, 2, 2):
        count += I[tuple(slice(o, s - 1 + o) for o, s in zip(c, F.shape))]
    active = (count > 0) & (count < 8)
    cells = np.argwhere(active)
    index = np.full(active.shape, -1, np.int64)
    index[active] = np.arange(len(cells))

    total, hits = np.zeros((len(cells), 3)), np.zeros(len(cells))
    E = np.eye(3, dtype=np.int64)
    for a in range(3):
        b, c = (a + 1) % 3, (a + 2) % 3
        for u, v in np.ndindex(2, 2):
            off = u * E[b] + v * E[c]
            f0 = F[tuple((cells + off).T)]
            f1 = F[tuple((cells + off + E[a]).T)]
            hit = (f0 > 0) != (f1 > 0)
            p = np.tile(off.astype(float), (len(cells), 1))
            p[hit, a] = f0[hit] / (f0[hit] - f1[hit])
            total[hit] += p[hit]
            hits += hit
    verts = cells + total / hits[:, None]

    tris = []
    for a in range(3):
        b, c = (a + 1) % 3, (a + 2) % 3
        lo, hi = [slice(None)] * 3, [slice(None)] * 3
        lo[a], hi[a] = slice(None, -1), slice(1, None)
        p = np.argwhere(I[tuple(lo)] != I[tuple(hi)])
        q = np.stack([index[tuple((p - d).T)]
                      for d in (0 * E[b], E[b], E[b] + E[c], E[c])], 1)
        flip = ~I[tuple(p.T)]
        q[flip] = q[flip][:, ::-1]
        tris += [q[:, [0, 1, 2]], q[:, [0, 2, 3]]]
    return verts, np.concatenate(tris)

def _relax(verts, tris, steps=60, limit=0.5):
    i, j = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]).T
    deg = np.bincount(i, minlength=len(verts))
    v = verts.copy()
    for _ in range(steps):
        avg = np.stack([np.bincount(i, v[j, a], minlength=len(v)) / deg
                        for a in range(3)], 1)
        v = verts + np.clip((v + avg) / 2 - verts, -limit, limit)
    return v
  
# ---------- output ----------
def submit(shape, soften=0, h=0.5, file="out.stl"):
    global H
    H = h
    q = _unpack(shape.f(np.eye(3)))
    pad = 3 + int(np.ceil(soften / h))
    lo = q.min(0) - pad
    V = np.zeros(q.max(0) - lo + pad + 1, bool)
    V[tuple((q - lo).T)] = True
    if soften:
        V = _soften(V, soften / h)
    verts, tris = _mesh(V)
    verts = _relax(verts, tris)
    verts = (verts + lo) * h

    t = verts[tris]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    rec = np.zeros(len(t), [("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec["n"], rec["v"] = n, t
    with open(file, "wb") as out:
        out.write(b"saber".ljust(80, b"\0"))
        out.write(np.uint32(len(t)).astype("<u4").tobytes())
        out.write(rec.tobytes())
    print(f"{file}: size {np.ptp(verts, axis=0).round(1)} mm, "
          f"{V.sum() * h**3 / 1000:.0f} cm3, {len(t):,} triangles")