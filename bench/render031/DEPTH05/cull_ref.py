"""Float32 mirror of the DEPTH05 pyramid and cull kernels, randomized against
brute force. Light CPU only (NumPy). It checks the algorithm, not the MSL
compiler or the GPU: those remain for the main thread's observe run.

python3 -I -B cull_ref.py [trials] [seed]
"""
import sys
import numpy as np

f32 = np.float32
REL, ABS, WMIN = f32(1 / 65536), f32(1e-9), f32(1e-3)


def layout(w, h):
    w, h = (w + 1) // 2, (h + 1) // 2
    levels = [(0, 0, w, h)]
    col, y = w, 0
    ext = [w, h]
    while w > 1 or h > 1:
        w, h = (w + 1) // 2, (h + 1) // 2
        levels.append((col, y, w, h))
        y += h
        ext = [max(ext[0], col + w), max(ext[1], y)]
    return levels, ext


def pyramid(depth):
    H, W = depth.shape
    levels, ext = layout(W, H)
    atlas = np.full((ext[1], ext[0]), np.nan, f32)
    for l, (ox, oy, w, h) in enumerate(levels):
        if l == 0:
            src, sw, sh = depth, W, H
        else:
            px, py, sw, sh = levels[l - 1]
            src = atlas[py:py + sh, px:px + sw]
        for y in range(h):
            for x in range(w):
                x0, y0 = 2 * x, 2 * y
                x1, y1 = min(x0 + 1, sw - 1), min(y0 + 1, sh - 1)
                atlas[oy + y, ox + x] = min(src[y0, x0], src[y0, x1], src[y1, x0], src[y1, x1])
    return levels, atlas


def cull(lo, hi, vp, W, H, levels, atlas, flags=0):
    if flags & 1:
        return 0, -1.0, -1.0
    zmax = f32(-1)
    mn, mx = np.array([1e30, 1e30], f32), np.array([-1e30, -1e30], f32)
    for c in range(8):
        q = np.array([hi[0] if c & 1 else lo[0], hi[1] if c & 2 else lo[1], hi[2] if c & 4 else lo[2], 1], f32)
        h = (vp @ q).astype(f32)
        if not (h[3] > WMIN):
            return 1, zmax, -1.0
        n = (h[:3] / h[3]).astype(f32)
        if not np.all(np.isfinite(n)):
            return 1, zmax, -1.0
        zmax = max(zmax, n[2])
        mn, mx = np.minimum(mn, n[:2]), np.maximum(mx, n[:2])
    if not (zmax < 1):
        return 1, zmax, -1.0
    sx, sy = f32(W), f32(H)
    x0 = (mn[0] * f32(0.5) + f32(0.5)) * sx - f32(1)
    x1 = (mx[0] * f32(0.5) + f32(0.5)) * sx + f32(1)
    y0 = (f32(0.5) - mx[1] * f32(0.5)) * sy - f32(1)
    y1 = (f32(0.5) - mn[1] * f32(0.5)) * sy + f32(1)
    if x1 < 0 or y1 < 0 or x0 > sx - 1 or y0 > sy - 1:
        return 2, zmax, -1.0
    px0, px1 = int(max(np.floor(x0), 0)), int(min(np.ceil(x1), sx - 1))
    py0, py1 = int(max(np.floor(y0), 0)), int(min(np.ceil(y1), sy - 1))
    L = 0
    while L + 1 < len(levels) and ((px1 >> (L + 1)) - (px0 >> (L + 1)) > 3 or (py1 >> (L + 1)) - (py0 >> (L + 1)) > 3):
        L += 1
    ox, oy, w, h = levels[L]
    s = L + 1
    m = f32(1e30)
    for ty in range(py0 >> s, min(py1 >> s, h - 1) + 1):
        for tx in range(px0 >> s, min(px1 >> s, w - 1) + 1):
            m = min(m, atlas[oy + ty, ox + tx])
    eps = max(ABS, REL * m)
    return (4 if zmax < m - eps else 3), zmax, m


def perspective(fovy, aspect, near):
    f = 1 / np.tan(fovy / 2)
    return np.array([[f / aspect, 0, 0, 0], [0, f, 0, 0], [0, 0, 0, near], [0, 0, -1, 0]], np.float64)


def look(eye, at):
    fwd = (at - eye) / np.linalg.norm(at - eye)
    side = np.cross(fwd, [0, 1, 0]); side /= np.linalg.norm(side)
    up = np.cross(side, fwd)
    m = np.eye(4)
    m[0, :3], m[1, :3], m[2, :3] = side, up, -fwd
    m[:3, 3] = -m[:3, :3] @ eye
    return m


def main(trials=300, seed=5):
    rng = np.random.default_rng(seed)
    counts = np.zeros(5, int)
    checked_points = 0
    for trial in range(trials):
        W, H = int(rng.integers(17, 140)), int(rng.integers(13, 100))
        vp = (perspective(rng.uniform(0.5, 1.4), W / H, 0.5) @ look(np.zeros(3), np.array([0, rng.uniform(-0.3, 0.3), -1.0]))).astype(f32)
        # Terrain depth: random rectangles at random distances over sky (0).
        depth = np.zeros((H, W), f32)
        for _ in range(rng.integers(1, 6)):
            x0, y0 = rng.integers(0, W), rng.integers(0, H)
            x1, y1 = rng.integers(x0, W) + 1, rng.integers(y0, H) + 1
            depth[y0:y1, x0:x1] = np.maximum(depth[y0:y1, x0:x1], f32(0.5 / rng.uniform(20, 400)))
        levels, atlas = pyramid(depth)
        # Pyramid texel == min over its exact pixel footprint.
        for l, (ox, oy, w, h) in enumerate(levels):
            k = 2 ** (l + 1)
            for _ in range(4):
                x, y = rng.integers(0, w), rng.integers(0, h)
                ref = depth[y * k:min((y + 1) * k, H), x * k:min((x + 1) * k, W)].min()
                assert atlas[oy + y, ox + x] == ref, (trial, l, x, y)
        for _ in range(40):
            c = np.array([rng.uniform(-150, 150), rng.uniform(-80, 80), -rng.uniform(-30, 600)])
            size = rng.uniform(0.5, 60, 3)
            lo, hi = (c - size).astype(f32), (c + size).astype(f32)
            v, zmax, m = cull(lo, hi, vp, W, H, levels, atlas)
            counts[v] += 1
            if v != 4:
                continue
            for _ in range(300):
                p = np.append(rng.uniform(lo, hi), 1).astype(f32)
                hc = vp @ p
                if hc[3] <= 0:
                    raise AssertionError('candidate box reaches behind the eye')
                n = hc[:3] / hc[3]
                if not (-1 <= n[0] <= 1 and -1 <= n[1] <= 1 and 0 <= n[2] <= 1):
                    continue
                px = min(int((n[0] * 0.5 + 0.5) * W), W - 1)
                py = min(int((0.5 - n[1] * 0.5) * H), H - 1)
                assert n[2] < depth[py, px], (trial, n, depth[py, px], zmax, m)
                checked_points += 1
    print(f'verdicts unknown/near/offscreen/tested/candidate = {counts.tolist()}, '
          f'{checked_points} candidate points strictly behind the prepass')
    # Adversarial: a box whose nearest depth equals the prepass depth.
    W, H = 64, 48
    vp = (perspective(1.0, W / H, 0.5) @ look(np.zeros(3), np.array([0, 0, -1.0]))).astype(f32)
    wall = f32(0.5 / 200)
    depth = np.full((H, W), wall, f32)
    levels, atlas = pyramid(depth)
    v0, zmax, m = cull(np.array([-5, -5, -260], f32), np.array([5, 5, -200], f32), vp, W, H, levels, atlas)
    assert v0 == 3, (v0, zmax, m)
    v, _, _ = cull(np.array([-5, -5, -260], f32), np.array([5, 5, -200.01], f32), vp, W, H, levels, atlas)
    v2, _, _ = cull(np.array([-5, -5, -260], f32), np.array([5, 5, -201], f32), vp, W, H, levels, atlas)
    print(f'equal depth -> {v0}, 1 cm behind -> {v}, 1 m behind -> {v2}')
    assert v2 == 4
    print('PASS')


if __name__ == '__main__':
    main(*(int(a) for a in sys.argv[1:3]))
