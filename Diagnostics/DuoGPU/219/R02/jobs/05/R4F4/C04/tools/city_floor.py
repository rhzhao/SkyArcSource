"""C04 R4F4 · offline reproduction of the Apple city_floor paving bitmap and
conservative coverage bounds for JF4-R3-02 (read only, dev221c sources).

Bitmap (Apple path, atlas Some(127)): reflection_grid writes studio06::PAVING
(lo, hi) into the 128x128 downtown grid, then kovik::replace_paving(mask 127)
(paving.bin, atlas152/zones.bin, atlas148/soil.bin, bridge box). Shader rule
(A1 hardware.metal city_floor): box x in [512,4550], z in [-5600,-510],
y >= 1; grid = (xz + (2048,7168))/64; cell = uint(grid); sub = uint(fract*6);
bit = sub.x + 6 sub.y; flags.x for bit < 18 else flags.y, bit % 18.
Outputs: per-subcell bitmap stats inside the shader box, guard-ring interior
counts (r = 1, 2 subcells all paved around), slope gate from the kovik height
lattice (grade.f32 layer 0, 16 m), and the boundary length (subcell edges
where the bit changes) as the derivative-change counterexample set.
Usage: python3 -B city_floor.py SRC221 OUT.json"""
import json, math, re, struct, sys
import numpy as np


def load(src):
    s = open(f"{src}/graphics/src/world/district/studio06.rs").read()
    a = s.index("const PAVING: &[(usize, u32, u32)] = &[")
    body = s[a:s.index("];", a)]
    paving_tbl = [tuple(map(int, t)) for t in re.findall(r"\((\d+),\s*(\d+),\s*(\d+)\)", body)]
    grid = np.zeros((128 * 128, 4), dtype=np.float64)
    for i, lo, hi in paving_tbl:
        grid[i, 2] = float(np.float32(lo)); grid[i, 3] = float(np.float32(hi))
    pav = open(f"{src}/maps/02-Kovik-v5/paving.bin", "rb").read()
    nxt = np.zeros((128 * 128, 4))
    for o in range(0, len(pav), 12):
        i, a_, b_ = struct.unpack_from("<3I", pav, o)
        nxt[i, 2] = float(np.float32(a_)); nxt[i, 3] = float(np.float32(b_))
    zones = open(f"{src}/graphics/assets/atlas152/zones.bin", "rb").read()
    soil = open(f"{src}/graphics/assets/atlas148/soil.bin", "rb").read()
    return grid, nxt, zones, soil, len(paving_tbl)


def atlas_cell(x, z):
    x, z = np.float32(x), np.float32(z)
    if not (-512 <= x < 4608 and -5632 <= z < -512):
        return None
    row = (int(math.floor(z)) + 5632) // 4; col = (int(math.floor(x)) + 512) // 4
    return row * 1280 + col


def replace_paving(grid, nxt, zones, soil, mask=127):
    for i in range(128 * 128):
        x = float(np.float32((i % 128) * 64. - 2048.)); z = float(np.float32((i // 128) * 64. - 7168.))
        if not (-512 <= x < 4608 and -5632 <= z < -512):
            continue
        for j in range(36):
            u = float(np.float32(x + np.float32((j % 6 + .5) * 64. / 6.)))
            v = float(np.float32(z + np.float32((j // 6 + .5) * 64. / 6.)))
            si = atlas_cell(u, v)
            if si is None:
                continue
            zone = zones[si] & mask
            grass = mask == 127 and (soil[si // 8] & (1 << (si % 8))) != 0
            bridge = 1728 <= u < 1840 and -2648 <= v < -2372
            if zone == 0 and not grass and not (mask == 127 and bridge):
                continue
            k = 2 + j // 18; bit = 1 << (j % 18)
            new = 0 if (grass or zone & 12 or (mask == 127 and (zone != 0 or bridge))) else int(nxt[i, k])
            grid[i, k] = float(np.float32((int(grid[i, k]) & ~bit) | (new & bit)))
    return grid


def bit_at(grid, x, z):
    gx = (np.float32(x) + np.float32(2048.)) / np.float32(64.); gz = (np.float32(z) + np.float32(7168.)) / np.float32(64.)
    cx, cz = int(gx), int(gz)
    sx, sz = int((gx - np.floor(gx)) * np.float32(6.)), int((gz - np.floor(gz)) * np.float32(6.))
    b = sx + 6 * sz
    f = grid[cx + 128 * cz, 3 if b >= 18 else 2]
    return (int(f) >> (b % 18)) & 1


def main():
    src, out = sys.argv[1:3]
    grid, nxt, zones, soil, ntab = load(src)
    grid = replace_paving(grid, nxt, zones, soil)
    # subcell raster over the shader box: subcell size 64/6 m
    step = 64. / 6.
    x0, x1, z0, z1 = 512., 4550., -5600., -510.
    nx, nz = int((x1 - x0) // step), int((z1 - z0) // step)
    B = np.zeros((nz, nx), dtype=np.uint8)
    for iz in range(nz):
        for ix in range(nx):
            B[iz, ix] = bit_at(grid, x0 + (ix + .5) * step, z0 + (iz + .5) * step)
    def interior(r):
        k = np.ones_like(B, dtype=bool)
        for dz in range(-r, r + 1):
            for dx in range(-r, r + 1):
                k &= np.roll(np.roll(B, dz, 0), dx, 1).astype(bool)
        k[:r, :] = k[-r:, :] = False; k[:, :r] = k[:, -r:] = False
        return int(k.sum())
    edges = int((B[:, 1:] != B[:, :-1]).sum() + (B[1:, :] != B[:-1, :]).sum())
    # slope gate from the kovik height lattice (layer 0 of grade.f32, 16 m)
    g = open(f"{src}/graphics/assets/atlas148/grade.f32", "rb").read()
    W, H, X, Z = 292, 322, 64, -5536
    def height(x, z):
        i, j = int((x - X) // 16), int((z - Z) // 16)
        if not (0 <= i < W - 1 and 0 <= j < H - 1):
            return None
        v = [struct.unpack_from("<f", g, 8 * (jj * W + ii))[0] for ii, jj in ((i, j), (i + 1, j), (i, j + 1))]
        return v if all(math.isfinite(t) for t in v) else None
    flat = steep = unknown = 0
    for iz in range(nz):
        for ix in range(nx):
            if not B[iz, ix]:
                continue
            h = height(x0 + (ix + .5) * step, z0 + (iz + .5) * step)
            if h is None:
                unknown += 1; continue
            dx, dz = (h[1] - h[0]) / 16., (h[2] - h[0]) / 16.
            ny = 1 / math.sqrt(1 + dx * dx + dz * dz)
            flat += ny >= 0.9685; steep += ny < 0.9685
    res = dict(studio06_rows=ntab, box=[x0, x1, z0, z1], subcell_m=step, subcells=int(B.size), paved=int(B.sum()),
               paved_fraction=round(float(B.mean()), 4), interior_r1=interior(1), interior_r2=interior(2),
               bit_change_edges=edges, paved_flat_lattice=flat, paved_steep_lattice=steep, paved_no_lattice=unknown,
               note="area bounds only: buildings, trees and view are not applied; slope uses the 16 m kovik lattice, not the rendered mesh")
    np.save(out.replace(".json", "-bitmap.npy"), B)
    json.dump(res, open(out, "x"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
