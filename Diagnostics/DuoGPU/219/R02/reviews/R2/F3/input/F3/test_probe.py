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


def capture(files, arm, gp, city, run):
    s = (probe.D/"baseline/A1/clear_dusk.metal").read_text()
    h = sha256(probe.diagnostic(s, arm).encode()).hexdigest()
    p = Path(run) / "21.gp219"
    rec = dict(run=run, arm="GP", requested="GP", target_arm=arm, payload="M5-ID", lib=3,
               library_sha256=h, files={},
               common=dict(build=219,package="a"*64,device="CPU",os="fixture",quality=1,scene="synthetic",weather=0,
                           rt=1, fx=1, aircraft="Arc07", replay="test", resources="a"*16,
                           input=[11,1],output=[11,1],period=1),
               frames={"21":dict(frame=504, camera="fixed", snapshot="rev7",
                                 published={k:"rev7" for k in EFFECTS})})
    for suffix, magic, plane in ((".gp219","GP219v1",gp), (".f3city","F3CITYv1",city)):
        header = f"{magic} 11 1 505 21 1 16.80000 3 {h} aaaaaaaaaaaaaaaa 0 0 {run}\n".encode()
        payload = plane.tobytes()
        data = header + payload + struct.pack("<I", zlib.crc32(payload))
        files[p.with_suffix(suffix)] = data
        rec["files"]["21"+suffix] = sha256(data).hexdigest()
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
                print("GP", name, arm, sha256(s.encode()).hexdigest())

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
