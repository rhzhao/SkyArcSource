#!/usr/bin/env python3
"""render025 / CACHE: CPU model of the 192 m district shadow cache.

Incremental update (scroll reuse, static/dynamic split, versioned background
jobs, indirect-light dependency) checked bit-for-bit against a forced full
rebuild every frame.  Offline only: no device, GPU, git or engine build.

  python3 -B cache_sim.py OUT_DIR [--quick]

Constants mirror frozen 210 (graphics/src/apple/frame.rs `district`,
shaders/common.wgsl `district_shadow`, world/lighting/period.rs suns).
Everything else (boxes, probes, indirect term, job queue) is a model.
"""
import hashlib
import json
import math
import sys
import time

import numpy as np

CELL = 192.0          # focus cell, frame.rs:86
TEXEL = 2.0           # (aim*0.5).round()*2
N = 2048              # ortho +-2048 m / 2 m
HALF_Z = 3000.0       # ortho depth 0.01..6000, shift -3000
BIAS = 0.00049 * 6000.0
FADE0, FADE1, EDGE = 0.424, 0.495, 0.498
SUNS = {              # period.rs
    "day": (0.63, 0.92, 0.42),
    "dusk": (-0.46, 0.162, -1.0),
    "sunset": (-0.285, 0.086, -1.0),
}
PROBE = 32.0          # receiver / indirect probe spacing (model)
WORLD = 5000.0
R_IND = 160.0         # one-bounce gather radius (model)
VIEW_R = 600.0        # "camera range" used only by a negative control
NEG = float("-inf")


class Light:
    def __init__(self, name):
        s = np.array(SUNS[name], dtype=np.float64)
        self.name = name
        self.s = s / np.linalg.norm(s)
        r = np.cross(self.s, [0.0, 1.0, 0.0])
        self.r = r / np.linalg.norm(r)
        self.u = np.cross(self.r, self.s)
        self.elev = math.degrees(math.asin(self.s[1]))

    def to(self, p):
        p = np.asarray(p, dtype=np.float64)
        x, y, z = p[..., 0], p[..., 1], p[..., 2]
        return tuple(x * a[0] + y * a[1] + z * a[2] for a in (self.r, self.u, self.s))

    def window(self, focus):
        cx, cz = round(focus[0] / CELL), round(focus[1] / CELL)
        ax, ay, az = self.to([cx * CELL, 35.0, cz * CELL])
        ox = int(round(ax / TEXEL)) - N // 2
        oy = int(round(ay / TEXEL)) - N // 2
        zc = round(az / TEXEL) * TEXEL
        return (ox, oy, zc - HALF_Z, zc + HALF_Z, (cx, cz))


def box_light(L, b):
    """Light-space texel rect and z extent of a box (id, lo, hi, albedo)."""
    lo, hi = b[1], b[2]
    c = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1])
                  for z in (lo[2], hi[2])], dtype=np.float64)
    x, y, z = L.to(c)
    return (int(math.floor(x.min() / TEXEL)), int(math.floor(x.max() / TEXEL)) + 1,
            int(math.floor(y.min() / TEXEL)), int(math.floor(y.max() / TEXEL)) + 1,
            float(z.min()), float(z.max()))


def raster(L, boxes, rect, zwin):
    """Max sun-side depth per texel of `rect` (abs texel ix0,ix1,iy0,iy1).

    Pure function of (box, absolute texel, z window): the property that makes
    scrolled texels reusable.  Returns (array, number of box draws).
    """
    ix0, ix1, iy0, iy1 = rect
    out = np.full((iy1 - iy0, ix1 - ix0), NEG)
    draws = 0
    zn, zf = zwin
    for b, lb in boxes:
        ax0, ax1, ay0, ay1 = max(lb[0], ix0), min(lb[1], ix1), max(lb[2], iy0), min(lb[3], iy1)
        if ax0 >= ax1 or ay0 >= ay1 or lb[5] < zn or lb[4] > zf:
            continue
        draws += 1
        x = (np.arange(ax0, ax1) + 0.5) * TEXEL
        y = (np.arange(ay0, ay1) + 0.5) * TEXEL
        tmin = np.full((ay1 - ay0, ax1 - ax0), NEG)
        tmax = np.full((ay1 - ay0, ax1 - ax0), np.inf)
        for a in range(3):
            o = x[None, :] * L.r[a] + y[:, None] * L.u[a]
            t1 = (b[1][a] - o) / L.s[a]
            t2 = (b[2][a] - o) / L.s[a]
            tmin = np.maximum(tmin, np.minimum(t1, t2))
            tmax = np.minimum(tmax, np.maximum(t1, t2))
        ok = (tmin <= tmax) & (tmax >= zn) & (tmax <= zf)
        sub = out[ay0 - iy0:ay1 - iy0, ax0 - ix0:ax1 - ix0]
        np.maximum(sub, np.where(ok, tmax, NEG), out=sub)
    return out, draws


def slots(rect):
    return np.ix_(np.arange(rect[2], rect[3]) % N, np.arange(rect[0], rect[1]) % N)


def clip(rect, win):
    r = (max(rect[0], win[0]), min(rect[1], win[0] + N), max(rect[2], win[1]), min(rect[3], win[1] + N))
    return r if r[0] < r[1] and r[2] < r[3] else None


def area(r):
    return (r[1] - r[0]) * (r[3] - r[2])


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


class Points:
    """Receiver sample points in light space (probes or box roof samples)."""

    def __init__(self, L, xyz):
        x, y, self.z = L.to(xyz)
        self.x, self.y = x / TEXEL, y / TEXEL
        self.ix = np.floor(self.x).astype(np.int64)
        self.iy = np.floor(self.y).astype(np.int64)

    def edge(self, win):
        cx, cy = win[0] + N / 2, win[1] + N / 2
        return np.maximum(np.abs(self.x - cx), np.abs(self.y - cy)) / N

    def cover(self, win):
        return (self.edge(win) <= EDGE) & (self.z > win[2]) & (self.z < win[3])


def visibility(pts, sel, win, smap, dmap):
    """district_shadow model: 3x3 compare, bias, edge fade.  sel: indices."""
    ix, iy, z = pts.ix[sel], pts.iy[sel], pts.z[sel]
    lit = np.zeros(len(sel))
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            jx, jy = ix + dx, iy + dy
            inside = (jx >= win[0]) & (jx < win[0] + N) & (jy >= win[1]) & (jy < win[1] + N)
            d = np.maximum(smap[jy % N, jx % N], dmap[jy % N, jx % N])
            lit += np.where(inside & (d > z + BIAS), 0.0, 1.0)
    vis = lit / 9.0
    f = smooth(FADE0, FADE1, pts.edge(win)[sel])
    return (0.26 + 0.74 * vis) * (1.0 - f) + f


def make_world(seed):
    rng = np.random.default_rng(seed)
    boxes = {}
    for i in range(1500):
        x, z = rng.uniform(-WORLD, WORLD, 2)
        w, d, h = rng.uniform(20, 60), rng.uniform(20, 60), rng.uniform(10, 80)
        boxes[i] = (i, (x - w / 2, 0.0, z - d / 2), (x + w / 2, h, z + d / 2), float(rng.uniform(0.2, 0.8)))
    for k in range(40):   # towers, some several km up-sun of the route
        i = 1500 + k
        x, z = rng.uniform(-WORLD, WORLD, 2)
        boxes[i] = (i, (x - 25, 0.0, z - 25), (x + 25, float(rng.uniform(150, 300)), z + 25), 0.5)
    # T0: off-screen tower whose dusk shadow reaches the valley receivers.
    boxes[2000] = (2000, (-1025.0, 0.0, -525.0), (-975.0, 120.0, -475.0), 0.6)
    return boxes


def ground(x, z):
    """Receiver height.  The valley is lower than the flat-ground formula assumes."""
    return np.where((x > -800) & (x < -450) & (z > 150) & (z < 500), -40.0, 0.0)


G = int(2 * WORLD / PROBE)
PX = (np.arange(G) + 0.5) * PROBE - WORLD
PXX, PZZ = np.meshgrid(PX, PX)          # [iz, ix]
PYY = ground(PXX, PZZ)
PROBES = np.stack([PXX.ravel(), PYY.ravel(), PZZ.ravel()], axis=1)


def roof_samples(b):
    lo, hi = b[1], b[2]
    cx, cz, y = (lo[0] + hi[0]) / 2, (lo[2] + hi[2]) / 2, hi[1]
    qx, qz = (hi[0] - lo[0]) / 4, (hi[2] - lo[2]) / 4
    return [(cx, y, cz), (cx - qx, y, cz - qz), (cx + qx, y, cz - qz), (cx - qx, y, cz + qz), (cx + qx, y, cz + qz)]


def probe_span(b):
    cx, cz = (b[1][0] + b[2][0]) / 2, (b[1][2] + b[2][2]) / 2
    i0 = max(0, int(math.floor((cx - R_IND + WORLD) / PROBE)))
    i1 = min(G, int(math.ceil((cx + R_IND + WORLD) / PROBE)) + 1)
    j0 = max(0, int(math.floor((cz - R_IND + WORLD) / PROBE)))
    j1 = min(G, int(math.ceil((cz + R_IND + WORLD) / PROBE)) + 1)
    return i0, i1, j0, j1, cx, cz


def bounce(b, lit, span):
    """One-bounce contribution of box b on its probe span (0 beyond R_IND)."""
    i0, i1, j0, j1, cx, cz = span
    d = np.hypot(PXX[j0:j1, i0:i1] - cx, PZZ[j0:j1, i0:i1] - cz)
    w = np.where(d < R_IND, (1.0 - d / R_IND) ** 2, 0.0)
    foot = (b[2][0] - b[1][0]) * (b[2][2] - b[1][2]) * 1e-3
    return b[3] * lit * foot * w


def indirect(boxes, lit, mask=None):
    """Sum in box-id order so a partial recompute reproduces the same floats."""
    out = np.zeros((G, G))
    for i in sorted(boxes):
        sp = probe_span(boxes[i])
        i0, i1, j0, j1 = sp[:4]
        if i0 >= i1 or j0 >= j1 or (mask is not None and not mask[j0:j1, i0:i1].any()):
            continue
        out[j0:j1, i0:i1] += bounce(boxes[i], lit[i], sp)
    return out


def frame_inputs(L, boxes, movers):
    ids = sorted(boxes)
    cast = [(boxes[i], box_light(L, boxes[i])) for i in ids]
    roofs = Points(L, np.array([p for i in ids for p in roof_samples(boxes[i])]))
    mcast = [(m, box_light(L, m)) for m in movers]
    return ids, cast, roofs, mcast


def full(L, boxes, movers, focus, work):
    """Forced full rebuild.  Shares only the pure kernels with the cache path."""
    win = L.window(focus)
    ids, cast, roofs, mcast = frame_inputs(L, boxes, movers)
    wr = (win[0], win[0] + N, win[1], win[1] + N)
    smap = np.full((N, N), NEG)
    dmap = np.full((N, N), NEG)
    v, d = raster(L, cast, wr, win[2:4])
    smap[slots(wr)] = v
    work["full_texels"] += N * N
    work["full_draws"] += d
    v, _ = raster(L, mcast, wr, win[2:4])
    dmap[slots(wr)] = v
    probes = Points(L, PROBES)
    V = np.ones(len(PROBES))
    c = np.flatnonzero(probes.cover(win))
    V[c] = visibility(probes, c, win, smap, dmap)
    work["full_points"] += len(c)
    rl = np.ones(len(ids) * 5)
    c = np.flatnonzero(roofs.cover(win))
    rl[c] = visibility(roofs, c, win, smap, dmap)
    lit = dict(zip(ids, rl.reshape(-1, 5).sum(axis=1) / 5.0))
    I = indirect(boxes, lit)
    work["full_bounce"] += len(ids)
    return {"win": win, "static": smap[slots(wr)], "V": V, "lit": lit, "I": I}


class Cache:
    """Incremental path.  `neg` switches on one deliberately wrong shortcut."""

    def __init__(self, delays=(0,), neg=None):
        self.delays, self.neg = delays, neg
        self.L = None
        self.out = np.full((N, N), NEG)     # published or dynamically evaluated static depth
        self.valid = np.zeros((N, N), bool)  # texel comes from a published cache result
        self.gen = np.zeros((N, N), np.int64)
        self.dyn = np.full((N, N), NEG)
        self.counter = 0
        self.jobs, self.todo, self.njob = [], [], 0
        self.win = None
        self.boxes, self.movers, self.mrects = {}, [], []
        self.probes = None
        self.V = np.ones(len(PROBES))
        self.pcov = np.zeros(len(PROBES), bool)
        self.lit, self.I = {}, np.zeros((G, G))
        self.roof_prev = {}
        self.log = []

    def invalidate(self, rect, why):
        r = clip(rect, self.win)
        if r is None:
            return
        self.counter += 1
        s = slots(r)
        self.gen[s] = self.counter
        self.valid[s] = False
        self.todo.append(r)
        self.note["static_invalid"].append({"rect": r, "why": why})

    def step(self, L, boxes, movers, focus, changes, work):
        self.note = note = {"static_invalid": [], "jobs_discarded": 0, "jobs_published": 0}
        chg = np.zeros((N, N), bool)
        sun_changed = self.L is None or self.L.name != L.name
        old = None if sun_changed else self.win
        # dynamic layer: clear last frame's movers through the *old* window
        for r in self.mrects:
            self.dyn[slots(r)] = NEG
            chg[slots(r)] = True
        self.L, self.boxes, self.movers = L, boxes, movers
        win = self.win = L.window(focus)
        ids, cast, roofs, mcast = frame_inputs(L, boxes, movers)
        zwin = win[2:4]
        wr = (win[0], win[0] + N, win[1], win[1] + N)

        # 1. invalidation of the static layer
        if sun_changed:
            self.jobs, self.todo = [], []
            self.probes = Points(L, PROBES)
            self.pcov[:] = False
            self.V[:] = 1.0   # receivers leaving coverage must not keep the old period's value
            self.roof_prev = {}
            self.invalidate(wr, "sun or period changed: whole effect")
        else:
            if win[:2] != old[:2]:   # 192 m crossing: only the newly exposed strips
                keep = clip((old[0], old[0] + N, old[1], old[1] + N), win)
                if keep is None:
                    self.invalidate(wr, "cell jump without overlap")
                else:
                    for r in ((wr[0], keep[0], wr[2], wr[3]), (keep[1], wr[1], wr[2], wr[3]),
                              (keep[0], keep[1], wr[2], keep[2]), (keep[0], keep[1], keep[3], wr[3])):
                        if r[0] < r[1] and r[2] < r[3]:
                            self.invalidate(r, "cell crossing: exposed strip")
            if zwin != old[2:4] and self.neg != "no_depth_slab":
                # Casters straddling a depth-clip plane change which fragment wins
                # in texels that were otherwise reusable (low sun, far off-screen).
                lo_n, hi_n = sorted((old[2], win[2]))
                lo_f, hi_f = sorted((old[3], win[3]))
                for b, lb in cast:
                    if (lb[5] >= lo_n and lb[4] <= hi_n) or (lb[5] >= lo_f and lb[4] <= hi_f):
                        self.invalidate(lb[:4], "depth window slab: caster %d" % b[0])
            for ch in changes:   # edits: old and new bounds, also when off-screen
                for b in (ch["old"], ch["new"]):
                    if b is not None and ch["geometry"]:
                        self.invalidate(box_light(L, b)[:4], "change %d: %s box %d" % (ch["id"], ch["op"], b[0]))

        # 2. background jobs: finished ones first, then new ones from the backlog
        done = [j for j in self.jobs if j["due"] <= self.frame]
        self.jobs = [j for j in self.jobs if j["due"] > self.frame]
        for r in self.todo:
            v, d = raster(L, cast, r, zwin)
            work["inc_texels"] += area(r)
            work["inc_draws"] += d
            j = {"rect": r, "val": v, "gen": self.gen[slots(r)].copy(), "zwin": zwin, "sun": L.name,
                 "due": self.frame + self.delays[self.njob % len(self.delays)]}
            self.njob += 1
            (done if j["due"] <= self.frame else self.jobs).append(j)
        self.todo = []
        for j in done:
            r = clip(j["rect"], win)
            stale_key = j["sun"] != L.name or j["zwin"] != zwin
            if r is None or (stale_key and self.neg != "accept_stale"):
                note["jobs_discarded"] += 1
                if r is not None:
                    self.todo.append(r)
                continue
            jr = j["rect"]
            sl = (slice(r[2] - jr[2], r[3] - jr[2]), slice(r[0] - jr[0], r[1] - jr[0]))
            s = slots(r)
            ok = (j["gen"][sl] == self.gen[s]) if self.neg != "accept_stale" else np.ones(j["gen"][sl].shape, bool)
            cur = self.out[s]
            new = np.where(ok, j["val"][sl], cur)
            chg[s] |= (new != cur) & ~np.isnan(new)
            self.out[s] = new
            self.valid[s] |= ok
            if ok.all():
                note["jobs_published"] += 1
            else:
                note["jobs_discarded"] += 1   # partly superseded: only matching texels published
        # texels left invalid with no job in flight go back to the backlog
        if self.todo:
            pending = self.todo
            self.todo = [r for r in pending if not self.valid[slots(r)].all()]

        # 3. dynamic path for texels whose cache entry is not published yet
        for r in [j["rect"] for j in self.jobs] + self.todo:
            r = clip(r, win)
            if r is None:
                continue
            s = slots(r)
            inv = ~self.valid[s]
            if not inv.any():
                continue
            v, d = raster(L, cast, r, zwin)
            work["dyn_texels"] += int(inv.sum())
            work["dyn_draws"] += d
            cur = self.out[s]
            new = np.where(inv, v, cur)
            chg[s] |= new != cur
            self.out[s] = new

        # 4. dynamic layer (movers), rebuilt every frame over their own rects only
        self.mrects = []
        for m, lb in mcast:
            r = clip(lb[:4], win)
            if r is None:
                continue
            v, _ = raster(L, [(m, lb)], r, zwin)
            s = slots(r)
            self.dyn[s] = np.maximum(self.dyn[s], v)
            chg[s] = True
            self.mrects.append(r)
            work["mover_texels"] += area(r)

        # 5. receivers: reuse unless a texel in the filter footprint changed,
        #    coverage flipped, or the point sits in the window-relative edge fade
        def dirty_points(pts, cov_old, cov_new, known):
            d = cov_new & ~(cov_old & known)
            if self.neg != "no_filter_margin":
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        d |= cov_new & chg[(pts.iy + dy) % N, (pts.ix + dx) % N]
            else:
                d |= cov_new & chg[pts.iy % N, pts.ix % N]
            if old is not None and old != win:
                d |= cov_new & ((pts.edge(old) > FADE0) | (pts.edge(win) > FADE0))
            return d

        pc = self.probes.cover(win)
        known = np.ones(len(PROBES), bool)
        d = dirty_points(self.probes, self.pcov, pc, known)
        if self.neg == "camera_range_only" and changes and old == win:
            d &= np.hypot(PROBES[:, 0] - focus[0], PROBES[:, 2] - focus[1]) < VIEW_R
        self.V[self.pcov & ~pc] = 1.0
        sel = np.flatnonzero(d)
        self.V[sel] = visibility(self.probes, sel, win, self.out, self.dyn)
        self.pcov = pc
        work["inc_points"] += len(sel)
        note["probes_recomputed"] = int(len(sel))
        note["probes_covered"] = int(pc.sum())

        # 6. roof samples -> lit fraction per box -> indirect dependency
        rc = roofs.cover(win)
        prev = np.ones(len(ids) * 5)
        cov_old = np.zeros(len(ids) * 5, bool)
        known = np.zeros(len(ids) * 5, bool)
        for k, i in enumerate(ids):
            p = self.roof_prev.get(i)
            if p is not None and p[0] is boxes[i]:
                prev[k * 5:k * 5 + 5], cov_old[k * 5:k * 5 + 5], known[k * 5:k * 5 + 5] = p[1], p[2], True
        d = dirty_points(roofs, cov_old, rc, known)
        rl = np.where(rc, prev, 1.0)
        sel = np.flatnonzero(d)
        rl[sel] = visibility(roofs, sel, win, self.out, self.dyn)
        work["inc_points"] += len(sel)
        lit = dict(zip(ids, rl.reshape(-1, 5).sum(axis=1) / 5.0))
        self.roof_prev = {i: (boxes[i], rl[k * 5:k * 5 + 5].copy(), rc[k * 5:k * 5 + 5].copy()) for k, i in enumerate(ids)}

        mask = np.zeros((G, G), bool)
        touched = 0
        def mark(b):
            i0, i1, j0, j1 = probe_span(b)[:4]
            mask[j0:j1, i0:i1] = True
        for ch in changes:          # direct: the edited object, old and new place
            for b in (ch["old"], ch["new"]):
                if b is not None:
                    mark(b)
                    touched += 1
        if self.neg != "indirect_by_distance":
            for i in ids:           # indirect: untouched boxes whose sunlight changed
                if self.lit.get(i) != lit[i]:
                    mark(boxes[i])
                    touched += 1
        if sun_changed:
            mask[:] = True
        part = indirect(boxes, lit, mask)
        self.I = np.where(mask, part, self.I)
        self.lit = lit
        work["inc_bounce"] += touched
        note["indirect_probes"] = int(mask.sum())
        note["indirect_sources"] = touched
        note["pending_jobs"] = len(self.jobs)
        return {"win": win, "static": self.out[slots(wr)], "V": self.V, "lit": lit, "I": self.I}


def digest(res):
    h = hashlib.sha256()
    h.update(res["static"].tobytes())
    h.update(res["V"].tobytes())
    h.update(res["I"].tobytes())
    return h.hexdigest()[:16]


def script(quick):
    """(frame -> focus, sun, changes, movers).  Edits carry stable ids and versions."""
    n = 46
    frames = []
    pos = np.array([-644.0, -636.0])
    for f in range(n):
        if f < 12:
            pos = pos + (37.0, 53.0)
        elif f < 16:                       # flap across a cell boundary
            pos = np.array([-96.0 + (5 if f % 2 else -5), 0.0])
        elif 28 <= f < 38:
            pos = pos + (-61.0, 44.0)
        frames.append(tuple(pos))
    return frames[:26] if quick else frames


def run(sun_plan, delays, neg, quick, verbose):
    boxes = make_world(7)
    work = dict.fromkeys(("full_texels", "full_draws", "full_points", "full_bounce", "inc_texels", "inc_draws",
                          "dyn_texels", "dyn_draws", "mover_texels", "inc_points", "inc_bounce"), 0)
    cache = Cache(delays, neg)
    hist, rows, first_bad = [], [], None
    version, cid = 0, 0
    undo = []
    marks = {}
    prev_full = None
    stale = published = 0
    for f, focus in enumerate(script(quick)):
        sun = sun_plan(f)
        L = Light(sun)
        changes = []

        def edit(op, old, new, geometry=True):
            nonlocal version, cid
            version += 1
            cid += 1
            boxes_new = dict(boxes)
            if new is None:
                del boxes_new[old[0]]
            else:
                boxes_new[new[0]] = new
            changes.append({"id": cid, "op": op, "old": old, "new": new, "geometry": geometry, "version": version})
            undo.append((old, new, geometry))
            return boxes_new

        if f == 17:
            boxes = edit("delete", boxes[2000], None)           # off-screen tower
        if f == 19:                                               # undo = new version
            o, nw, g = undo[-1]
            boxes = edit("undo", nw, o, g)
        if f == 20:
            boxes = edit("delete", boxes[2000], None)           # redo
        if f == 21:
            b = boxes[3]
            boxes = edit("recolor", b, (b[0], b[1], b[2], 0.05), geometry=False)
        if f == 22:
            boxes = edit("add", None, (3000, (-120.0, 0.0, 40.0), (-70.0, 140.0, 90.0), 0.7))
        if f == 23:
            b = boxes[3000]
            boxes = edit("move", b, (3000, (30.0, 0.0, 40.0), (80.0, 140.0, 90.0), 0.7))
        if f == 24:
            b = boxes[3000]
            boxes = edit("move", b, (3000, (30.0, 0.0, 190.0), (80.0, 140.0, 240.0), 0.7))
        if f == 25:
            boxes = edit("delete", boxes[3000], None)
        if f == 33:
            boxes = edit("add", None, (3001, (-560.0, 0.0, 500.0), (-510.0, 200.0, 550.0), 0.4))
        parked = 16 <= f <= 20
        t = 16 if parked else f
        movers = [(-1, (focus[0] - 9 + 3 * t, 60.0, focus[1] - 9), (focus[0] + 9 + 3 * t, 66.0, focus[1] + 9), 0.5),
                  (-2, (-300.0 + 14 * t, 0.0, 20.0), (-295.0 + 14 * t, 2.0, 22.0), 0.5)]

        cache.frame = f
        t0 = time.time()
        inc = cache.step(L, boxes, movers, focus, changes, work)
        t1 = time.time()
        ref = full(L, boxes, movers, focus, work)
        t2 = time.time()
        same = {k: bool(np.array_equal(inc[k], ref[k])) for k in ("static", "V", "I")}
        same["lit"] = inc["lit"] == ref["lit"]
        ok = all(same.values())
        if not ok and first_bad is None:
            first_bad = {"frame": f, "equal": same,
                         "V_diff_probes": int((inc["V"] != ref["V"]).sum()),
                         "I_diff_probes": int((inc["I"] != ref["I"]).sum()),
                         "static_diff_texels": int((inc["static"] != ref["static"]).sum())}
        note = cache.note
        stale += note["jobs_discarded"]
        published += note["jobs_published"]
        # misjudgement audit against consecutive forced-full results
        row = {"frame": f, "sun": sun, "cell": list(ref["win"][4]), "equal": ok,
               "probes_recomputed": note["probes_recomputed"], "probes_covered": note["probes_covered"],
               "indirect_probes": note["indirect_probes"], "pending_jobs": note["pending_jobs"],
               "jobs_discarded": note["jobs_discarded"], "invalid_rects": len(note["static_invalid"]),
               "invalid_texels": sum(area(x["rect"]) for x in note["static_invalid"]),
               "ms_inc": round((t1 - t0) * 1e3, 1), "ms_full": round((t2 - t1) * 1e3, 1),
               "digest": digest(ref)}
        if prev_full is not None and prev_full["sun"] == sun:
            dv = ref["V"] != prev_full["V"]
            row["probes_really_changed"] = int(dv.sum())
            row["indirect_really_changed"] = int((ref["I"] != prev_full["I"]).sum())
            for ch in changes:
                b = ch["old"] or ch["new"]
                cx, cz = (b[1][0] + b[2][0]) / 2, (b[1][2] + b[2][2]) / 2
                di = ref["I"] != prev_full["I"]
                ent = {"change": ch["id"], "op": ch["op"], "object": b[0], "version": ch["version"],
                       "height_m": b[2][1], "flat_shadow_m": round(b[2][1] / math.tan(math.radians(L.elev)), 1),
                       "from_focus_m": round(float(math.hypot(cx - focus[0], cz - focus[1])), 1),
                       "V_changed_far_m": round(float(np.hypot(PROBES[dv, 0] - cx, PROBES[dv, 2] - cz).max()), 1) if dv.any() else 0.0,
                       "I_changed_far_m": round(float(np.hypot(PXX[di] - cx, PZZ[di] - cz).max()), 1) if di.any() else 0.0}
                row.setdefault("changes", []).append(ent)
        if changes and verbose:
            row["invalidations"] = note["static_invalid"][:12]
        marks[f] = digest(ref)
        prev_full = {"V": ref["V"].copy(), "I": ref["I"].copy(), "sun": sun}
        rows.append(row)
        if verbose:
            print("  f%02d %-6s cell=%s eq=%s inval=%7d texels probes %5d/%5d ind %5d jobs %d stale %d  inc %5.0f ms full %5.0f ms"
                  % (f, sun, row["cell"], "Y" if ok else "N", row["invalid_texels"], row["probes_recomputed"],
                     row["probes_covered"], row["indirect_probes"], row["pending_jobs"], row["jobs_discarded"],
                     row["ms_inc"], row["ms_full"]), flush=True)
        if first_bad is not None and neg:
            break
    out = {"frames": len(rows), "all_equal": first_bad is None, "first_mismatch": first_bad, "work": work,
           "jobs_discarded": stale, "jobs_published": published,
           "undo_restores_pre_edit": marks.get(19) == marks.get(16) if 19 in marks else None,
           "reuse": {"static_texels": round(1 - (work["inc_texels"] + work["dyn_texels"]) / max(1, work["full_texels"]), 4),
                     "receiver_points": round(1 - work["inc_points"] / max(1, work["full_points"]), 4),
                     "bounce_sources": round(1 - work["inc_bounce"] / max(1, work["full_bounce"]), 4)},
           "rows": rows}
    return out


def main():
    out_dir = sys.argv[1]
    quick = "--quick" in sys.argv
    report = {"constants": {"cell_m": CELL, "texel_m": TEXEL, "map": N, "depth_half_m": HALF_Z, "bias_m": BIAS,
                            "probe_m": PROBE, "indirect_radius_m": R_IND},
              "sun_elevation_deg": {k: round(Light(k).elev, 2) for k in SUNS}, "runs": {}, "negative_controls": {}}
    fail = False
    for sun in SUNS:
        for label, delays in (("sync", (0,)), ("async", (3, 5, 1, 4))):
            name = "%s/%s" % (sun, label)
            print(name, flush=True)
            r = run(lambda f, s=sun: s, delays, None, quick, True)
            report["runs"][name] = r
            fail |= not r["all_equal"]
            print("  -> equal=%s reuse=%s discarded=%d published=%d undo=%s" % (
                r["all_equal"], r["reuse"], r["jobs_discarded"], r["jobs_published"], r["undo_restores_pre_edit"]), flush=True)
    name = "switch day>dusk>sunset/async"
    print(name, flush=True)
    r = run(lambda f: "day" if f < 14 else "dusk" if f < 30 else "sunset", (3, 5, 1, 4), None, quick, True)
    report["runs"][name] = r
    fail |= not r["all_equal"]
    print("  -> equal=%s reuse=%s discarded=%d" % (r["all_equal"], r["reuse"], r["jobs_discarded"]), flush=True)
    # Negative controls: each shortcut must be caught by the forced-full comparison.
    for neg, sun, delays in (("no_filter_margin", "dusk", (0,)), ("camera_range_only", "dusk", (0,)),
                             ("indirect_by_distance", "dusk", (0,)), ("accept_stale", "dusk", (3, 5, 1, 4)),
                             ("no_depth_slab", "sunset", (0,)), ("no_depth_slab", "dusk", (0,))):
        r = run(lambda f, s=sun: s, delays, neg, quick, False)
        key = "%s@%s" % (neg, sun)
        report["negative_controls"][key] = {"caught": not r["all_equal"], "first_mismatch": r["first_mismatch"]}
        print("negative %-28s caught=%s %s" % (key, not r["all_equal"], r["first_mismatch"]), flush=True)
    report["pass"] = not fail
    with open(out_dir + "/report.json", "w") as fh:
        json.dump(report, fh, indent=1, default=lambda o: o.item() if hasattr(o, "item") else list(o))
    print("PASS" if not fail else "FAIL")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
