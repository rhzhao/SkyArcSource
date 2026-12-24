"""Optional M5-ID integration tests. All captures and all host edits are in memory."""
import io
import re
import struct
from hashlib import sha256
from pathlib import Path
import unittest
from unittest.mock import patch as mock
import zlib

import numpy as np
import patch
import probe
import read_id
from hit_guard import EFFECTS, KINDS
from test_hits import bits, words


def planes():
    gp = [words(k, False, 37 if i >= 2 else 0, 8 if i >= 2 else 0)
          for i, k in enumerate(KINDS)]
    sites = [(0xc0000000, 0)] + [(0xc1000000, 0)] * 4
    sites.extend(((0xc2000025, bits(8)), (0xc1000025, bits(16))))
    for i in range(3, 7):
        gp.append(words("city", True, 0, 7))
        sites.append((0xc0000000 | (i << 24), bits(7)))
    return tuple(np.array(data, dtype="<u4")[None, :, :] for data in (gp, sites))


def assert_late(s, arm):
    query = patch.block(s, "CityHit f3_city_query(")
    if query.index("gp.candidate > 0x00ffffffu || cityID != gp.candidate") >= query.index("surfaceColors[cityID]"):
        raise ValueError("read before ID guard")
    scene = patch.block(s, "Bounce f3_scene_ray(")
    helper = patch.block(s, "metal::float3 f3_building_light(")
    pos = 0
    for token in ("if (cityID != gp.candidate) { gp.code = 0x07000000u; }",
                  "m5_keep(gp, 5u, _e43.d);", "f3_building_light(", "surfaceColors, cityID, gp);",
                  "if (gp.consumed != " + ("1u" if arm == "late_control" else "2u") + ")",
                  "hit_3 = Bounce {_e43.d,", "reliefHit(", "m5_keep(gp, 6u,",
                  "hit_3 = _e89;", "as_type<uint>(hit_3.d) != as_type<uint>(gp.d)"):
        pos = scene.index(token, pos) + len(token)
    if "cityWins" in scene or scene.count("f3_building_light(") != 1:
        raise ValueError("reordered late shading")
    for token in ("((gp.code >> 24u) & 7u) != 5u || cityID != gp.city",
                  "as_type<uint>(hit_2.d) != as_type<uint>(gp.cityD)", "gp.consumed != 0u"):
        helper.index(token)
    if arm == "late_rgb":
        reader = patch.block(s, "metal::float3 f3_read_rgb(")
        reader.index("if (index != gp.city || gp.consumed != 1u)")
        reader.index("return surfaceColors[index].xyz;")
        if helper.count("f3_read_rgb(gp, surfaceColors, cityID)") != 3:
            raise ValueError("unobserved RGB load")


def capture(files, arm, gp, city, run, *, q=1, period=1, shot="21", weather=0, lib=3):
    s = (probe.D/"baseline/A1"/(read_id.LIBS[lib-1]+".metal")).read_text()
    h = sha256(probe.diagnostic(s, arm).encode()).hexdigest()
    p = Path(run) / (shot+".gp219")
    w = gp.shape[1] * q
    rec = dict(run=run, arm="GP", requested="GP", target_arm=arm, payload="M5-ID", lib=lib,
               library_sha256=h, files={},
               common=dict(build=219,package=("a" if arm=="off" else "b")*64,device="CPU",os="fixture",
                           quality=q,scene="synthetic",weather=weather,
                           rt=1, fx=1, aircraft="Arc07", replay="test", resources="a"*16,
                           input=[w,1],output=[w,1],period=period),
               frames={shot:dict(frame=504, camera="fixed", snapshot="rev7",
                                 published={k:"rev7" for k in EFFECTS})})
    for suffix, magic, plane in ((".gp219","GP219v1",gp), (".f3city","F3CITYv1",city)):
        header = f"{magic} {w} 1 505 {int(shot)} {period} 16.80000 {lib} {h} aaaaaaaaaaaaaaaa 0 0 {run}\n".encode()
        payload = np.tile(plane, (1,q,1)).tobytes()
        data = header + payload + struct.pack("<I", zlib.crc32(payload))
        files[p.with_suffix(suffix)] = data
        rec["files"][shot+suffix] = sha256(data).hexdigest()
    return p, rec


class Probe(unittest.TestCase):
    def test_m5_and_hidden_city_record(self):
        for name in patch._RT:
            src = (probe.D/"baseline/A1"/(name+".metal")).read_text()
            for arm in patch.MODES:
                s = probe.diagnostic(src, arm)
                self.assertEqual(s.count("gp.pending = "), 6)
                self.assertEqual(s.count("m5_keep("), 5 if arm=="off" else 7)
                self.assertEqual(s.count("gp.candidate = hit.primitive_id;"), 2)
                self.assertIn("gp.candidate = index;\n    return metal::float2(closest, float(index));", s)
                self.assertIn("gp.city = gp.candidate;", s)
                self.assertIn("gp.cityD = d;", s)
                self.assertEqual(s.count("gp219_pack(gp, g.direction.w, g.origin.w, "), 24)
                self.assertEqual(re.findall(r"\[\[.*?\]\]", s), re.findall(r"\[\[.*?\]\]", src))
                self.assertNotIn("gp219_pack", patch.transform(src, arm))
                self.assertRaises(ValueError, probe.diagnostic, s, arm)
                self.assertRaises(ValueError, probe.from_m5, s, arm)
                if arm != "off":
                    clone = patch.block(s, "Bounce f3_scene_ray(")
                    self.assertLess(clone.index("m5_keep(gp, 5u,"), clone.index("m5_keep(gp, 6u,"))
                if arm.startswith("late_"):
                    assert_late(s, arm)
                elif arm == "simd_coalesce":
                    self.assertIn("firstID != gp.candidate", s)
                    self.assertIn("as_type<metal::uint4>(surfaceColors[cityID])", s)
                elif arm == "far_fp":
                    self.assertEqual("const bool exactFar" in s, name in ("daylight", "clear_dusk"))
                print("GP", name, arm, sha256(s.encode()).hexdigest())

    def test_period_quality_weather_and_package_controls(self):
        gp, city = planes()
        files = {}
        original_open = Path.open
        def opened(p, *args, **kwargs):
            return io.BytesIO(files[p]) if p in files else original_open(p, *args, **kwargs)
        with mock.object(read_id, "SIZES", ((11, 1), (22, 1))), mock.object(Path, "open", opened):
            for q in (1, 2):
                for period, shot, weather, q1_lib in ((0,"07",0,2), (1,"21",0,3), (1,"21",1,2),
                                                     (2,"32",0,1), (2,"35",1,1),
                                                     (3,"46",0,4), (3,"49",1,4)):
                    expected = q1_lib if q == 1 else 1
                    for lib in range(1,5):
                        params = dict(q=q, period=period, shot=shot, weather=weather, lib=lib)
                        a = capture(files, "off", gp, city, "A", **params)
                        b = capture(files, "late_rgb", gp, city, "B", **params)
                        args = (shot, "rev7", a, b, "late_rgb")
                        if lib == expected:
                            self.assertTrue(read_id.compare_pair(*args)["diagnostic_only"])
                        else:
                            with self.assertRaisesRegex(ValueError, "wrong library"):
                                read_id.compare_pair(*args)
            a = capture(files, "off", gp, city, "A")
            b = capture(files, "late_rgb", gp, city, "B")
            args = ("21", "rev7", a, b, "late_rgb")
            for change in (dict(build=218), dict(build=True), dict(build=0), dict(build=-1),
                           dict(build="219"), dict(package="a"*64), dict(package="A"*64),
                           dict(build=218, package="a"*64), dict(package=None)):
                with mock.dict(b[1]["common"], change):
                    self.assertRaises(ValueError, read_id.compare_pair, *args)
            for change in (dict(climate=1, atmosphere=0), dict(climate=0, atmosphere=1),
                           dict(climate=0), dict(atmosphere=0), dict(climate=float("nan"), atmosphere=0)):
                with mock.dict(a[1]["common"], change), mock.dict(b[1]["common"], change):
                    self.assertRaises(ValueError, read_id.compare_pair, *args)
            for x,y in ((1,0),(0,1)):
                self.assertEqual(read_id.expected_lib(dict(quality=1,period=1,weather=1,
                                                            climate=x,atmosphere=y)), 2)

    def test_terrain_review_boundary(self):
        gp, city = planes()
        for d, terrain, reason in ((6.0005, 6.0008, "hardware 6.001 overshoot requires review"),
                                   (6.0005, 6.001, "hardware 6.001 overshoot requires review"),
                                   (6.0005, 6.002, "terrain bound"), (4, 16, "terrain bound"),
                                   (6, 6.0005, "terrain bound")):
            gp[0,6,1], city[0,6,1] = bits(terrain), bits(d)
            with self.assertRaisesRegex(ValueError, reason):
                read_id.validate_planes(gp, city)
        gp[0,6,1], city[0,6,1] = bits(6.00025), bits(6.0005)
        read_id.validate_planes(gp, city)

    def test_late_consumer_guards(self):
        # The validator is structural. It does not execute a shader or infer pixel equality.
        src = (probe.D/"baseline/A1/hardware.metal").read_text()
        for arm in ("late_control", "late_rgb"):
            s = probe.diagnostic(src, arm)
            assert_late(s, arm)
            for old, new in (("gp.candidate > 0x00ffffffu || cityID != gp.candidate", "false"),
                             ("if (cityID != gp.candidate)", "if (false)"),
                             ("cityID != gp.city", "false"),
                             ("surfaceColors, cityID, gp);", "surfaceColors, cityID ^ 1u, gp);"),
                             ("if (gp.consumed !=", "if (0u !="),
                             ("hit_3 = _e89;", "hit_3 = _e89;\n            cityWins = true;"),
                             ("as_type<uint>(hit_3.d)", "as_type<uint>(gp.d)")):
                self.assertIn(old, s)
                self.assertRaises(ValueError, assert_late, s.replace(old, new), arm)
            if arm == "late_rgb":
                self.assertRaises(ValueError, assert_late, s.replace("surfaceColors[index].xyz",
                                                                    "surfaceColors[index ^ 1u].xyz"), arm)
                self.assertRaises(ValueError, assert_late, s.replace("f3_read_rgb(gp, surfaceColors, cityID)",
                                                                    "hit_2.color.xyz"), arm)
        # Invalid marker is sticky through terrain replacement and rejected on both arms.
        gp, city = planes()
        for i in (5,6):
            bad = gp.copy()
            bad[0,i,0] = 0xe7000000
            with self.assertRaisesRegex(ValueError, "overflow or ambiguous"):
                read_id.validate_planes(bad, city)

    def test_plane_controls(self):
        gp, city = planes()
        self.assertEqual(read_id.validate_planes(gp, city), [1,1,1,1,1,5,1])
        for i, plane, v in ((0, 0, 0), (0, 0, 0xe7000000), (2, 1, 0xc5000000),
                            (0, 1, 0xc8000000), (1, 1, 0xc0000000), (4, 1, 0xc1000001),
                            (5, 1, 0xc2000001), (6, 1, 0xc6000025), (7, 1, 0xc1000000)):
            a, b = gp.copy(), city.copy()
            (a,b)[plane][0, i, 0] = v
            self.assertRaises(ValueError, read_id.validate_planes, a, b)
        city[0, 6, 1] = bits(4)
        self.assertRaises(ValueError, read_id.validate_planes, gp, city)

    def test_paired_crc_frame_and_id(self):
        gp, city = planes()
        files = {}
        a = capture(files, "off", gp, city, "R01")
        b = capture(files, "late_rgb", gp, city, "R02")
        original_open = Path.open
        def opened(p, *args, **kwargs):
            return io.BytesIO(files[p]) if p in files else original_open(p, *args, **kwargs)
        with mock.object(read_id, "SIZES", ((11, 1), (22, 2))), mock.object(Path, "open", opened):
            args = ("21", "rev7", a, b, "late_rgb")
            self.assertFalse(read_id.compare_pair(*args)["release_approved"])
            self.assertRaises(ValueError, read_id.compare_pair, *args[:-1], "on")
            self.assertRaises(ValueError, read_id.compare_pair, "21", "rev8", *args[2:])
            for suffix in (".gp219", ".f3city"):
                p = b[0].with_suffix(suffix)
                orig = files[p]
                files[p] = orig[:-1]
                self.assertRaises(ValueError, read_id.compare_pair, *args)
                files[p] = orig
            city[0,6,0] ^= 1  # terrain winner unchanged, hidden ordered city swapped
            b = capture(files, "late_rgb", gp, city, "R02")
            with self.assertRaisesRegex(ValueError, "F3CITY mismatch at 6,0"):
                read_id.compare_pair("21", "rev7", a, b, "late_rgb")
            city[0,6,0] ^= 1
            gp[0,3,0] ^= 1
            b = capture(files, "late_rgb", gp, city, "R02")
            with self.assertRaisesRegex(ValueError, "M5-ID mismatch at 3,0"):
                read_id.compare_pair("21", "rev7", a, b, "late_rgb")


if __name__ == "__main__":
    unittest.main(verbosity=2)
