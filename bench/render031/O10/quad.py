"""O10 · independent read-only re-check of the 217 Ss2audit A:cross dumps.

Different method from N10/audit.py: tests whether the differing pixels are
organised on the hardware 2x2 fragment-quad lattice (derivative / helper-lane
granularity) or on rasterisation edges, separately for main and mirror.
Reads raw BGRA only; prints to stdout; writes nothing.

usage: python3 -B quad.py <dir with mismatch-NNN-{A,B}[-mirror].bgra> [idx ...]
       python3 -B quad.py --partner <same dir>
"""
import sys
from pathlib import Path
import numpy as np

SIZES = {"": (1536, 1081), "-mirror": (768, 541)}


def load(p, w, h):
    b = np.fromfile(p, dtype=np.uint8)
    assert b.size == w * h * 4, (p, b.size)
    return b.reshape(h, w, 4).astype(np.int16)


def lattice(m, bx, by, ox, oy):
    """Diff pixels per touched block for a bx*by tiling starting at (ox, oy)."""
    h, w = m.shape
    sub = m[oy:, ox:]
    H, W = (sub.shape[0] // by) * by, (sub.shape[1] // bx) * bx
    blk = sub[:H, :W].reshape(H // by, by, W // bx, bx).sum(axis=(1, 3))
    touched = int((blk > 0).sum())
    full = int((blk == bx * by).sum())
    return touched, full, int(blk.sum())


def edges(a):
    g = a[..., :3].max(axis=2)
    e = np.zeros(g.shape, bool)
    e[:, 1:] |= np.abs(g[:, 1:] - g[:, :-1]) >= 16
    e[:, :-1] |= np.abs(g[:, 1:] - g[:, :-1]) >= 16
    e[1:, :] |= np.abs(g[1:, :] - g[:-1, :]) >= 16
    e[:-1, :] |= np.abs(g[1:, :] - g[:-1, :]) >= 16
    return e


def main():
    d = Path(sys.argv[1])
    idx = [int(x) for x in sys.argv[2:]] or [0, 1, 3, 5, 7, 9]
    for i in idx:
        for suf, (w, h) in SIZES.items():
            pa, pb = d / f"mismatch-{i:03d}-A{suf}.bgra", d / f"mismatch-{i:03d}-B{suf}.bgra"
            if not pa.exists():
                print(f"{i:03d}{suf or '-main'} missing")
                continue
            a, b = load(pa, w, h), load(pb, w, h)
            delta = np.abs(a - b).max(axis=2)
            m = delta > 0
            n = int(m.sum())
            if n == 0:
                print(f"{i:03d}{suf or '-main'} n=0")
                continue
            e = edges(a)
            big = delta >= 16
            row = [f"{i:03d}{suf or '-main'}", f"n={n}", f"lvl1={int((delta == 1).sum())}",
                   f"ge16={int(big.sum())}", f"ge16_on_edge={int((big & e).sum())}",
                   f"edge_share={e.mean():.3f}", f"alpha_diff={int((a[..., 3] != b[..., 3]).sum())}"]
            # 2x2 quad lattice: fill = diff px / touched block.  A quad-granular
            # mechanism gives markedly higher fill and full-quad counts at (0,0).
            for ox, oy in ((0, 0), (1, 0), (0, 1), (1, 1)):
                t, f, s = lattice(m, 2, 2, ox, oy)
                row.append(f"q{ox}{oy}:touched={t},full={f},fill={s / max(t, 1):.3f}")
            for name, bx, by in (("h", 2, 1), ("v", 1, 2)):
                for o in (0, 1):
                    t, f, s = lattice(m, bx, by, o if bx == 2 else 0, o if by == 2 else 0)
                    row.append(f"{name}{o}:pairs={f}")
            print(" ".join(row))


def partner(d, idx=(0, 1, 5, 7, 9)):
    """For mirror diffs: is the strong vertical edge inside the 2x2 quad
    (partner row y^1) or across the quad boundary?  A discard / helper-lane
    derivative mechanism predicts edges inside the quad."""
    w, h = SIZES["-mirror"]
    for i in idx:
        pa = d / f"mismatch-{i:03d}-A-mirror.bgra"
        if not pa.exists():
            continue
        a, b = load(pa, w, h), load(d / f"mismatch-{i:03d}-B-mirror.bgra", w, h)
        g = a[..., :3].max(axis=2)
        gb = b[..., :3].max(axis=2)
        m = np.abs(a - b).max(axis=2) > 0
        ys, xs = np.nonzero(m)
        ok = (ys > 0) & (ys < h - 1)
        ys, xs = ys[ok], xs[ok]
        py = ys ^ 1
        cy = np.where(ys % 2 == 0, ys - 1, ys + 1)
        inq = np.abs(g[ys, xs] - g[py, xs]) >= 16
        acr = np.abs(g[ys, xs] - g[cy, xs]) >= 16
        inqb = np.abs(gb[ys, xs] - gb[py, xs]) >= 16
        # baseline over all interior pixels
        Y, X = np.mgrid[1:h - 1, 0:w]
        bi = (np.abs(g[Y, X] - g[Y ^ 1, X]) >= 16).mean()
        bc = (np.abs(g[Y, X] - g[np.where(Y % 2 == 0, Y - 1, Y + 1), X]) >= 16).mean()
        print(f"{i:03d}-mirror n={len(ys)} edge_in_quad={int(inq.sum())} edge_across={int(acr.sum())} "
              f"edge_in_quad_B={int(inqb.sum())} baseline_in={bi:.3f} baseline_across={bc:.3f} "
              f"rows_even={int((ys % 2 == 0).sum())}")


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--partner":
        partner(Path(sys.argv[2]))
    else:
        main()
