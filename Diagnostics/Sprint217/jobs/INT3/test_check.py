"""Text fixtures only. No MSL files are written, compiled or loaded."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import check

A = check.DEFAULT


class StaticMSL(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = check.baseline(A)
        cls.text = (A / "hardware.metal").read_text()
        cls.a = cls.base["hardware.metal"]

    def mutated(self, *changes):
        source = self.text
        for before, after in changes:
            self.assertIn(before, source)
            source = source.replace(before, after, 1)
        return check.compare(self.a, check.inspect(source))

    def test_batch_status_and_local_math(self):
        # Simulate candidate files using in-memory text. All other files are A.
        actual = Path.read_bytes
        def serve(path):
            if path.name != "hardware.metal":
                return actual(A / path.name)
            d = path.parent.name
            if d == "local":
                return self.text.replace("0.87 +", "0.87001 +", 1).encode()
            if d == "bad":
                return self.text.replace("optional_skin [[texture(12)]]", "optional_skin [[texture(15)]]", 1).encode()
            return actual(path)
        with patch.object(Path, "read_bytes", serve), patch.object(Path, "is_dir", return_value=True), \
             patch.object(Path, "glob", return_value=[]), patch.object(check, "baseline", return_value=self.base), \
             patch.object(sys, "argv", ["check.py", "--json", str(A / "bad"), str(A / "local"), str(A)]), \
             redirect_stdout(io.StringIO()) as stream:
            rc = check.main()
        rows = json.loads(stream.getvalue())["candidates"]
        self.assertEqual(rc, 1)
        self.assertEqual([r["status"] for r in rows], ["mismatch", "review", "identical"])
        self.assertIn("bindings/air_fs", rows[0]["files"]["hardware.metal"]["mismatches"])
        self.assertTrue(rows[1]["files"]["hardware.metal"]["changed_functions"])

    def test_entry_resources_and_layout(self):
        diff = self.mutated(("vertex sea_vsOutput sea_vs(", "vertex sea_vsOutput moved_vs("),
                            ("[[sampler(1)]]", "[[sampler(7)]]"),
                            ("[[buffer(20)]]", "[[buffer(22)]]"),
                            ("metal::float4x4 vp;", "metal::float4 vp;"),
                            ("typedef metal::float4 type_15", "typedef metal::float3 type_15"),
                            ("float part [[user(loc4), flat]]", "float part [[user(loc4), center_perspective]]"))
        keys = diff["mismatches"]
        for key in ["entry/sea_vs", "entry/moved_vs", "layout/Globals", "entry/air_fs"]:
            self.assertIn(key, keys)
        self.assertTrue(any(k.startswith("bindings/") for k in keys))
        self.assertTrue(any(k.startswith("layout/") and k != "layout/Globals" for k in keys))

    def test_hostile_intersection_edits(self):
        diff = self.mutated(("accept_any_intersection(true);", "accept_any_intersection(false);"),
                            ("candidate < index", "candidate > index"),
                            ("rayBias + 0.001f", "rayBias + 0.0011f"),
                            ("vehicleColors[18u +", "vehicleColors[17u +"),
                            ("_e26.xyz, 12741.0, 16.0, nativeRelief", "_e26.xyz, 12741.0, 1.6, nativeRelief"),
                            ("_e16.x <= (0.84 * limit_2)", "_e16.x <= (0.85 * limit_2)"))
        for key in ["provider/nativeAny", "provider/reflectedHit", "provider/airHit",
                    "hit/vehiclePaint", "ray-call/building_eclipse", "hit/city_query"]:
            self.assertIn(key, diff["mismatches"])

    def test_disconnected_provider_and_half(self):
        diff = self.mutated(("air_intersection(id_6,", "dummy(id_6,"),
                            ("float stone", "half stone"))
        self.assertIn("reachable/solar_depth", diff["mismatches"])
        self.assertIn("precision/low", diff["mismatches"])

    def test_arc49(self):
        diff = self.mutated(("external_uv_, metal::level(0.0)", "external_uv_, metal::level(1.0)"),
                            ("external_uv_1 = metal::float2", "external_uv_1 = -metal::float2"),
                            ("0.44 * flex", "0.43 * flex"), ("near, near) >= 144.", "near, near) >= 128."),
                            ("radial < 0.66", "radial < 0.70"), ("0.65 - (0.225", "0.64 - (0.225"),
                            ("_e43 + (basis_2 *", "_e43 - (basis_2 *"))
        for fn in check.ARC_SITES:
            self.assertIn("arc49/" + fn, diff["mismatches"])

    def test_atlas_derivative_and_hood(self):
        diff = self.mutated(("metal::fwidth(s_15.local[2])", "metal::fwidth(s_15.local[1])"),
                            ("z_3 > -5.73", "z_3 > -5.70"))
        self.assertIn("arc49/skin_fs", diff["mismatches"])
        self.assertIn("arc49/air_fs", diff["mismatches"])

    def test_cosmetic_suffix_and_private_helper(self):
        src = self.text.replace("type_15", "type_121").replace("pos_10", "pos_130").replace("rayStart_2", "rayStart_15")
        src = src.replace("float bar =", "float bar_42 =").replace(", bar)", ", bar_42)")
        src += "\n// dummy fragment bad() { half x; }\nstruct ExtraOutput { float a; };\nfloat extra(float n) { return n; }\n"
        diff = check.compare(self.a, check.inspect(src))
        self.assertEqual(diff["mismatches"], {})
        self.assertIn("extra", diff["changed_functions"])

    def test_lib_roles(self):
        for left, right, key in (("apple.metal", "hardware.metal", "provider/airHit"),
                                 ("daylight.metal", "clear_dusk.metal", "specialization/frame-reads"),
                                 ("night.metal", "nocturnal.metal", "period/period_has")):
            self.assertIn(key, check.compare(self.base[left], self.base[right])["mismatches"])

    def test_malformed_missing_input(self):
        with self.assertRaises(ValueError):
            check.inspect(self.text + "}")
        with self.assertRaises(ValueError):
            check.inspect(self.text + "fragment void air_fs() {}")
        self.assertEqual(check.candidate(A / "_missing_", self.base)["status"], "error")
        self.assertEqual(check.candidate(Path(__file__).resolve().parent, self.base)["status"], "error")


if __name__ == "__main__":
    unittest.main(verbosity=2)
