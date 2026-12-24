"""Capability semantics of the frozen F facade route (part fixed to 3.5).

paths(w, up) replays the branch order of f1_forward + district_paving on one
raw fragment value. closure(m) unions every branch reachable while
rint(w) == m, so no exact interpolation is assumed inside a material.
"""
import math
import numpy as np

f32 = np.float32
HEAVY = {"water31", "window1_5", "kovik54_60", "glass32_37_63"}   # reach hardware queries of their own
ORDER = ("water31 window1_5 glass32_37_63 kovik54_60 metal33 paint34_35 wall38_45_64 pool51 fall52 lamp47_53 "
         "dark49 road24_28 street_contact turf50 slab65_66 wood67 asphalt48 cobble46 roof6_7_11_12_19 panel23 "
         "signal13_20_21 louver14_18_22 rock9_16_30 bank29 plain").split()


def rint(x):                       # MSL rint, ties to even
    return float(np.rint(f32(x)))


def paving(w, up):
    k = rint(w)
    if k == 50: return {"turf50"}
    if k in (65, 66): return {"slab65_66"}
    if k == 67: return {"wood67"}
    if k == 48: return {"asphalt48"}
    if k == 46: return {"cobble46"}
    if 24 <= k <= 28: return {"road24_28"}
    if k == 31: return {"water31"}
    if 1 <= k <= 5 and not up: return {"window1_5"}
    if k in (6, 7, 11, 12, 19): return {"roof6_7_11_12_19"}
    if k == 23: return {"panel23"}
    if k in (13, 20, 21): return {"signal13_20_21"}
    if k in (14, 18, 22): return {"louver14_18_22"}
    if k in (9, 16, 30): return {"rock9_16_30"}
    if k == 29: return {"bank29"}
    return {"plain"}


def paths(w, up):
    """Returns (capabilities, complete). up means abs(n.y) >= 0.58."""
    w = float(f32(w))
    if w == 51: return {"pool51"}, True
    if w == 52: return {"fall52"}, True
    if w in (47, 53): return {"lamp47_53"}, True
    if w == 49: return {"dark49"}, True
    m = rint(w)
    if m >= 32:
        if w == 33: return {"metal33"}, True
        if w in (34, 35): return {"paint34_35"}, True
        if 38 <= w <= 45 or m == 64: return {"wall38_45_64"}, True
        if 54 <= m <= 60: return {"kovik54_60"}, True
        if m in (32, 37, 63): return {"glass32_37_63"}, True
    out = paving(w, up)
    if 24 <= w <= 28 or w in (46, 48): out = out | {"street_contact"}
    return out, (1 <= m <= 5 and not up) or w == 31


def probes(m):
    lo, hi = f32(m - .5), f32(m + .5)
    inf = f32(math.inf)
    v = [lo, np.nextafter(lo, inf), np.nextafter(f32(m), -inf), f32(m), np.nextafter(f32(m), inf), np.nextafter(hi, -inf), hi]
    return [x for x in v if rint(x) == m]


def closure(m):
    out = set()
    for w in probes(m):
        for up in (False, True):
            out |= paths(w, up)[0]
    return out


CAPS = {m: closure(m) for m in range(-128, 128)}
EXACT = {m: set().union(*(paths(m, u)[0] for u in (False, True))) for m in range(-128, 128)}
