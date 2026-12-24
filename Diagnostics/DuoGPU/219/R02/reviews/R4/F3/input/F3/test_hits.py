"""Synthetic controls for M5-ID and the additional F3 ray records."""
from dataclasses import replace
import struct
import unittest

from hit_guard import (City, Key, Sample, compare, compare_frame, decoded_face,
                       decode_id, SITES, KINDS, value, validate)


def bits(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def vec(*xyz):
    return tuple(map(bits, xyz))


RGB = vec(.25, .375, .5)
PACKED = (5 << 16) | (128 << 8) | 255


def words(kind, water=False, primitive=0, distance=0):
    return (0xe0000000 | (int(water) << 27) | (KINDS.index(kind) << 24) | primitive, bits(distance))


def sample(kind="city", receiver="facade_glass", x=0, index=37):
    if kind == "no_ray":
        receiver = "none"
    water = receiver in SITES[3:]
    key = Key("E085/42/camera1", x, 11, 0, receiver, False)
    s = Sample(key, (42,)*8, water, words(kind, water), RGB)
    if kind == "no_ray":
        return s
    ray = vec(-.8, .6, 0)
    s = replace(s, ray_bits=ray, origin_bits=vec(0, 2, 0),
                reach_bits=bits(850 if receiver == "night_water" else 900))
    if kind == "miss":
        return s
    if kind.startswith("air"):
        w = words(kind, water, index, 10)
        return replace(s, winner=w, vehicle_hit=w)
    face = vec(*decoded_face(PACKED, tuple(map(value, ray))))
    c = City(index, bits(16), RGB + (bits(PACKED),), face)
    if kind == "terrain":
        return replace(s, city_hit=c, winner=words(kind, water, 3, 8))
    return replace(s, city_hit=c, winner=words(kind, water, index, 16),
                   building_bits=None if receiver == "night_water" else RGB)


class Hits(unittest.TestCase):
    def invalid(self, s):
        with self.assertRaises(ValueError):
            compare(s.key, 42, s, s)

    def test_all_winners(self):
        samples = [sample(k, x=x) for x, k in enumerate(KINDS)]
        keys = [s.key for s in samples]
        compare_frame(keys, samples, reversed(samples), generation=42)
        for a in samples:
            for b in samples:
                if a is b:
                    continue
                with self.assertRaises(ValueError):
                    compare(a.key, 42, a, replace(b, key=a.key))
        for part in KINDS[2:5]:
            a = sample(part)
            b = sample(part, index=63)
            self.assertRaises(ValueError, compare, a.key, 42, a, b)
            self.invalid(replace(a, vehicle_hit=b.winner))
            self.invalid(replace(a, vehicle_hit=None))
            t = replace(sample("terrain"), city_hit=None, vehicle_hit=a.winner)
            compare(t.key, 42, t, t)
            self.invalid(replace(t, winner=words("terrain", False, 2, 11)))
        self.invalid(replace(sample(), vehicle_hit=sample("air_0").winner))
        self.invalid(replace(sample("miss"), city_hit=sample().city_hit))
        self.invalid(replace(sample("no_ray"), city_hit=sample().city_hit))
        self.invalid(replace(sample("miss"), winner=words("miss", False, 1)))
        self.invalid(replace(sample("no_ray"), winner=words("no_ray", True)))
        self.invalid(replace(sample("miss"), winner=words("miss", False, 0, 1)))
        self.invalid(replace(sample("miss"), winner=words("terrain", False, 0, 3)))

    def test_frame_set_and_snapshot(self):
        a, b = sample(), sample("miss", x=1)
        keys, shots = [a.key, b.key], [a, b]
        for plan, left, right in ((keys, shots, [a]), (keys, [a], [a]), (keys, shots, shots+[a]),
                                  (keys, shots+[sample(x=4)], shots), (keys+[a.key], shots, shots),
                                  ([], [], []), (keys, shots, [a, sample("miss", "pane_glass", 1)])):
            self.assertRaises(ValueError, compare_frame, plan, left, right, generation=42)
        for i in range(8):
            g = list(a.generations)
            g[i] -= 1
            self.invalid(replace(a, generations=tuple(g)))
        self.assertRaises(ValueError, compare_frame, keys, shots, shots, generation=43)
        self.invalid(replace(a, key=replace(a.key, mirror_view=True)))
        self.invalid(replace(a, key=replace(a.key, x=True)))

    def test_same_color_and_water(self):
        for site in SITES[1:]:
            a = sample("city", site)
            compare(a.key, 42, a, a)
            self.invalid(replace(a, water_flag=not a.water_flag))
            self.assertRaises(ValueError, compare, a.key, 42, a, sample("city", site, index=63))
            if site == "night_water":
                self.invalid(sample("terrain", site))
                self.invalid(sample("air_0", site))
                continue
            t = sample("terrain", site)
            compare(t.key, 42, t, t)
            with self.assertRaisesRegex(ValueError, "city_hit"):
                compare(t.key, 42, t, sample("terrain", site, index=63))
            self.assertRaises(ValueError, compare, t.key, 42, t, replace(t, winner=words("terrain", t.water_flag, 4, 8)))
            self.invalid(replace(t, winner=words("terrain", t.water_flag, 3, 17)))
            self.invalid(replace(t, winner=words("terrain", t.water_flag, 3, 5.999)))
            for d in (4, 6):
                self.invalid(replace(t, city_hit=replace(t.city_hit, distance_bits=bits(d)),
                                     winner=words("terrain", t.water_flag, 3, 16)))
            narrow = replace(t, city_hit=replace(t.city_hit, distance_bits=bits(6.0005)),
                             winner=words("terrain", t.water_flag, 3, 6.00025))
            validate(narrow.key, 42, narrow)
            if t.water_flag:
                self.invalid(replace(t, origin_bits=vec(0, 0, 7750)))
                self.invalid(replace(t, ray_bits=vec(-1, .001, 0)))
        sea = replace(sample("miss", "sea_rayRT"), ray_bits=vec(-.8, -.6, 0))
        validate(sea.key, 42, sea)

    def test_material_and_identity_domain(self):
        s = sample(index=0xffffff)
        validate(s.key, 42, s)
        for index in (-1, True, 1 << 24, (1 << 24)+1, 0xffffffff):
            self.invalid(replace(s, city_hit=replace(s.city_hit, primitive_id=index)))
        for w in (-1, 0, .5, 1, 65536.5, 1 << 24):
            self.invalid(replace(s, city_hit=replace(s.city_hit, packed_material=RGB+(bits(w),))))
        for face in (vec(0, 0, 0), vec(0, 0, 1), vec(-1, 0, 0), (0x7fc00000, 0, 0)):
            self.invalid(replace(s, city_hit=replace(s.city_hit, face_bits=face)))
        for d in (.109, 900, 901):
            self.invalid(replace(s, city_hit=replace(s.city_hit, distance_bits=bits(d)),
                                 winner=words("city", False, 0xffffff, d)))
        for word in (0xd5000000, 0xe7000000, 0xef000000, 0xf5000000):
            self.assertRaises(ValueError, decode_id, (word, bits(8)))
        for bad in (0, bits(-1), 0x7f800000, 0x7fc00000, True):
            self.assertRaises(ValueError, decode_id, (0xe5000000, bad))
        # Normal fold + face-forward flip, including a signed z hemisphere.
        for packed in (0x10000, 0x1ffff, 0x18080, 0xff8080):
            n = decoded_face(packed, (0, 0, 1))
            self.assertLess(n[2], 0)
            self.assertEqual(n, tuple(-x for x in decoded_face(packed, (0, 0, -1))))

    def test_grazing_direction_and_overshoot(self):
        s = sample()
        n = decoded_face(PACKED, (0, 0, 0))
        for epsilon in (1e-7, -1e-7, 2e-5, -2e-5):
            ray = vec(-n[2]+epsilon*n[0], 0, n[0]+epsilon*n[2])
            ref = decoded_face(PACKED, tuple(map(value, ray)))
            a = replace(s, ray_bits=ray, city_hit=replace(s.city_hit, face_bits=vec(*ref)))
            b = replace(a, city_hit=replace(a.city_hit, face_bits=vec(*(-x for x in ref))))
            validate(a.key, 42, a)
            if abs(epsilon) < 1e-5:
                validate(b.key, 42, b)
                with self.assertRaisesRegex(ValueError, "city_hit differs"):
                    compare(a.key, 42, a, b)
            else:
                self.invalid(b)
        t = sample("terrain")
        for distance, reason in ((6.0008, "requires review"), (6.001, "requires review"),
                                 (6.002, "outside winner bound")):
            t = replace(t, city_hit=replace(t.city_hit, distance_bits=bits(6.0005)),
                        winner=words("terrain", False, 3, distance))
            with self.assertRaisesRegex(ValueError, reason):
                compare(t.key, 42, t, t)
