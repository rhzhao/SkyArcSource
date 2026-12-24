"""02/M3 R7 · J02-R6-01 downstream reference (CPU only; G2 owns the receiver).

terrain_after_city_ok(accepted_city: bool, kind: int, t: float) -> bool
    For a GLASS plane sample with a trusted D word: if a city was accepted and
    terrain then won (kind 6), the terrain distance must satisfy
    6 <= t < 1100 strictly (by the interval contract t <= max(d_city, 6.001f)
    and 6 < d_city < min(reach, d_prev) <= 1100). Compared on the raw FP32
    word. Not applicable (returns True) without an accepted city, for other
    kinds, or for water (callers must not apply it there).
Exit condition for real use: G2/G1 implement the same rule on their trusted
glass D path; this module is only the M3-side reference and model check.
"""
import struct


def _w(x):
    return struct.unpack("<I", struct.pack("<f", float(x)))[0]


W1100 = _w(1100.0)
W6 = _w(6.0)


def terrain_after_city_ok(accepted_city, kind, t):
    if not accepted_city or kind != 6:
        return True
    w = _w(t)
    if w >> 31 or ((w >> 23) & 0xFF) == 255:
        return False
    return W6 <= w < W1100
