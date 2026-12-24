"""F3 offline validation. M5-ID is winner-only; a full ray needs side records."""
from dataclasses import dataclass, fields
from math import isfinite, sqrt
from struct import pack, unpack
from typing import Optional, Tuple

Vec = Tuple[int, int, int]
Words = Tuple[int, int]
KINDS = ("no_ray", "miss", "air_0", "air_1", "air_2", "city", "terrain")
SITES = ("none", "facade_glass", "pane_glass", "water_radiance_district",
         "water_radiance_land", "sea_rayRT", "night_water")
EFFECTS = ("main", "shadow", "mirror", "as", "hit", "geometry", "materials", "lights")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def uint(x, limit=1 << 32):
    return type(x) is int and 0 <= x < limit


def f32(x):
    return unpack("<f", pack("<f", x))[0]


def value(word):
    require(uint(word), "expected a u32 word")
    x = unpack("<f", pack("<I", word))[0]
    require(isfinite(x), "non-finite float")
    return x


def vector(words, n=3):
    require(type(words) is tuple and len(words) == n, "missing vector")
    return tuple(map(value, words))


def decode_id(words):
    """The two raw little-endian uint32 words of M5-ID, never G1 flags."""
    require(type(words) is tuple and len(words) == 2 and all(map(uint, words)), "missing M5-ID")
    code, bits = words
    kind, primitive = (code >> 24) & 7, code & 0xffffff
    require(code >> 28 == 14 and kind != 7, "wrong magic, overflow or multiple rays")
    require(kind or code == 0xe0000000, "noncanonical no_ray")
    if kind < 2:
        require(primitive == bits == 0, "ID or distance on empty result")
    else:
        require(value(bits) > 0, "invalid positive distance")
    return KINDS[kind], bool(code & 0x08000000), primitive if kind >= 2 else None, bits


@dataclass(frozen=True)
class Key:
    frame: str  # includes shot, frame, camera
    x: int
    y: int
    sample: int
    receiver: str
    mirror_view: bool


@dataclass(frozen=True)
class City:
    primitive_id: int
    distance_bits: int
    packed_material: Tuple[int, int, int, int]
    face_bits: Vec


@dataclass(frozen=True)
class Sample:
    key: Key
    generations: Tuple[int, ...]  # EFFECTS order, committed snapshot IDs
    water_flag: bool
    winner: Words
    pixel_bits: Vec
    ray_bits: Optional[Vec] = None
    origin_bits: Optional[Vec] = None
    reach_bits: Optional[int] = None
    city_hit: Optional[City] = None  # accepted city before terrain
    vehicle_hit: Optional[Words] = None  # final flying() result before city
    building_bits: Optional[Vec] = None  # only required for city winners


def decoded_face(packed, ray):
    """Reference octahedral decode and front/back selection from surface_hit."""
    q = [f32(f32(i * f32(0.007843138)) - 1.) for i in (packed & 255, (packed >> 8) & 255)]
    x, y = q
    z = f32(f32(1. - abs(x)) - abs(y))
    if z < 0:
        x, y = (f32(1. - abs(y)) * (-1 if x < 0 else 1),
                f32(1. - abs(x)) * (-1 if y < 0 else 1))
    n = (x, y, z)
    length = sqrt(sum(i*i for i in n))
    n = tuple(f32(i / length) for i in n)
    return tuple(-i for i in n) if sum(i*j for i, j in zip(n, ray)) > 0 else n


def _city(c, ray, limit):
    require(type(c) is City and uint(c.primitive_id, 1 << 24), "city ID outside 24 bits")
    require(not (f32(.11 - 1e-6) <= value(c.distance_bits) < f32(.11)),
            "hardware 0.11 undershoot requires review")
    require(f32(.11) <= value(c.distance_bits) < limit, "city outside strict reach/air limit")
    w = vector(c.packed_material, 4)[3]
    require(w >= .5 and w.is_integer() and 65536 <= w < (1 << 24), "invalid material.w")
    # CPU consistency check only. Cross-arm comparisons below require exact words.
    face = vector(c.face_bits)
    ref = decoded_face(int(w), ray)
    grazing = abs(sum(a*b for a, b in zip(ref, ray))) <= 1e-5
    signs = (1, -1) if grazing else (1,)
    require(any(max(abs(a-sign*b) for a, b in zip(face, ref)) <= 2e-6 for sign in signs),
            "face disagrees with material/ray")


def validate(key, generation, s):
    require(type(key) is Key and type(key.frame) is str and key.frame and
            all(uint(i) for i in (key.x, key.y, key.sample)) and key.receiver in SITES and
            type(key.mirror_view) is bool, "invalid frame key")
    require(type(s) is Sample and s.key == key and type(s.key.mirror_view) is bool
            and all(uint(i) for i in (s.key.x, s.key.y, s.key.sample)), "wrong ray key")
    require(uint(generation, 1 << 64) and s.generations == (generation,) * len(EFFECTS)
            and all(type(v) is int for v in s.generations), "stale or mixed publication")
    kind, water, index, bits = decode_id(s.winner)
    require(s.water_flag is water, "water flag disagreement")
    vector(s.pixel_bits)
    if kind == "no_ray":
        require(key.receiver == "none" and all(x is None for x in
                (s.ray_bits, s.origin_bits, s.reach_bits, s.city_hit, s.vehicle_hit, s.building_bits)),
                "payload on no_ray")
        return
    require(key.receiver != "none" and not key.mirror_view, "unexpected emitted receiver")
    require(water == (key.receiver in SITES[3:]), "water/receiver mismatch")
    ray = vector(s.ray_bits)
    origin = vector(s.origin_bits)
    require(abs(sum(v*v for v in ray) - 1) < 1e-4, "nonunit ray")
    night = key.receiver == "night_water"
    reach = value(s.reach_bits)
    require(reach == 850 if night else 500 <= reach <= 1100, "invalid reach")
    if water and key.receiver != "sea_rayRT":
        require(ray[1] > 0, "water ray must point up")
    bound = 12600.
    if s.vehicle_hit is not None:
        part, vehicle_water, _, db = decode_id(s.vehicle_hit)
        require(not night and part in KINDS[2:5] and vehicle_water == water, "bad aircraft candidate")
        bound = value(db)
        require(f32(.035) <= bound <= 12600., "air distance")
    c = s.city_hit
    if c is not None:
        require(night or not water or abs(origin[2]) < 7750, "water outside city domain")
        _city(c, ray, min(reach, bound))
        bound = value(c.distance_bits)
    if kind == "terrain":
        d = value(bits)
        require(not night and ray[1] <= f32(.78) and bound > 6, "ineligible terrain")
        # The hardware minimum interval can extend to 6.001. Fail closed on
        # overshoot: it needs explicit review, never change the shader's bound.
        require(not (6 < bound < d <= f32(6.001)), "hardware 6.001 overshoot requires review")
        require(6 <= d <= bound, "terrain outside winner bound")
        if water:
            require(ray[1] > 0, "downward water terrain")
            require(f32(origin[1] + f32(d * ray[1])) > f32(origin[1] + f32(.26)), "shore gate")
    elif c is not None:
        require(kind == "city" and (index, bits) == (c.primitive_id, c.distance_bits),
                "city winner disagrees with candidate")
    elif s.vehicle_hit is not None:
        require(s.winner == s.vehicle_hit, "aircraft winner disagrees with candidate")
    else:
        require(kind == "miss", "winner lacks candidate")
    if kind == "city" and not night:
        vector(s.building_bits)
    else:
        require(s.building_bits is None, "unexpected building color")


def compare(key, generation, a, b):
    for s in (a, b):
        validate(key, generation, s)
    for field in fields(Sample):
        if getattr(a, field.name) != getattr(b, field.name):
            raise ValueError(f"{key}: {field.name} differs")


def compare_frame(expected_keys, arm_a, arm_b, *, generation):
    """Require an independently registered frame, not the intersection of captures."""
    keys = tuple(expected_keys)
    require(keys and all(type(k) is Key for k in keys) and len(set(keys)) == len(keys),
            "empty or duplicate plan")
    require(len({k.frame for k in keys}) == 1, "mixed frames")
    def index(samples):
        table = {}
        for s in samples:
            require(type(s) is Sample and s.key not in table, "missing or duplicate sample")
            table[s.key] = s
        require(table.keys() == set(keys), "missing or unexpected rays")
        return table
    a, b = index(arm_a), index(arm_b)
    for key in keys:
        compare(key, generation, a[key], b[key])
