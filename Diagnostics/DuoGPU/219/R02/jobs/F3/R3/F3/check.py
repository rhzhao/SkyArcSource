"""Lightweight source checks only. Never opens a device or modifies the clone."""
import ast
import hashlib
import re
import unittest

from pathlib import Path
from unittest.mock import patch as mock

import patch
from test_hits import Hits

A1 = patch._BASE / "baseline/A1"
RT = ("hardware", "daylight", "clear_dusk", "nocturnal", "night")


def function(src, name):
    start = src.index("metal::float3 " + name + "(\n")
    return src[start:src.index("\n}\n", start) + 3]


def trace(body, decisions, late_rgb: bool = False):
    """Expand local names in exactly the one-statement-per-line 218/F3 subset.
    Compare expression trees, preserving argument order and all parenthesization
    that affects operations. Calls are opaque. Branch outcomes are forced.
    """
    if late_rgb and re.search(r"\bhit_2\s*\.\s*color\s*\.\s*xyz\b", body):
        raise ValueError("late RGB placeholder")
    scopes = [{}]
    types = {
        "bool": "_e16",
        "float": "_e14 sun_4 filtered _e154 haze_3 incidence sun footprint coverage weight climate haze",
        "metal::float2": "uv_10 window band_1 tangent uv edge band",
        "metal::float3": "result q_14 _e26 wall_1 finish_1 _e97 _e124 glazing _e128 _e161 _e162 wall radiance coating point sky glass",
        "metal::float4": "_e11",
    }
    declared = {key: t for t, group in types.items() for key in group.split()}
    events = []
    branches = iter(decisions)

    class Resolve(ast.NodeTransformer):
        def visit_Name(self, node):
            for scope in reversed(scopes):
                if node.id in scope:
                    return scope[node.id][0]
            if node.id in declared:
                raise ValueError("out-of-scope " + node.id)
            return node

    def expression(s):
        # _late binds cityID to this same accepted city, checked separately.
        s = s.replace("surfaceColors[cityID].xyz", "hit_2.color.xyz")
        s = s.replace("metal::", "metal_").replace("&&", "and").replace("0.0f", "zero_f")
        s = re.sub(r'(sunset\(g\)|_e16) \? 0\.0 : (\w+)', r'choose(\1, 0.0, \2)', s)
        s = re.sub(r'\((hit_2\.color\.w (?:==|>) [03]\.0)\) \? (metal_float3\([^)]+\)|0\.\d+) : (metal_float3\([^)]+\)|0\.\d+)',
                   r'choose(\1, \2, \3)', s)
        return Resolve().visit(ast.parse(s, mode="eval").body)

    active = [True]
    for raw in body.split(") {\n", 1)[1].splitlines():
        line = raw.strip()
        if not line or line.startswith("//"):
            continue
        if line.startswith("if (") and line.endswith(") {"):
            scopes.append({})
            if active[-1]:
                events.append(("guard", ast.dump(expression(line[4:-3]))))
                active.append(next(branches))
            else:
                active.append(False)
        elif line == "} else {":
            scopes[-1] = {}
            active[-1] = active[-2] and not active[-1]
        elif line == "}":
            scopes.pop()
            active.pop()
        elif active[-1]:
            if not line.endswith(";"):
                raise ValueError(line)
            if line.startswith("return "):
                events.append(("return", ast.dump(expression(line[7:-1]))))
                if list(branches):
                    raise ValueError("unconsumed branches")
                return events
            lhs, value = line[:-1].split(" = ", 1)
            expr = expression(value)
            if "sky_from(" in value:
                events.append(("sky", ast.dump(expr)))
            tokens = lhs.removeprefix("const ").split()
            name = tokens[-1]
            owner = next((scope for scope in reversed(scopes) if name in scope), None)
            if len(tokens) == 1:
                if owner is None or lhs != name:
                    raise ValueError("assignment without declaration " + lhs)
                if owner[name][1]:
                    raise ValueError("assignment to const " + name)
                owner[name] = (expr, False)
            else:
                if len(tokens) != 2 or declared.get(name) != tokens[0] or owner is not None:
                    raise ValueError("type mismatch or shadowing " + lhs)
                scopes[-1][name] = (expr, lhs.startswith("const "))
    raise ValueError("no return")


class F3(unittest.TestCase):
    def test_frozen(self):
        for line in (A1.parent / "A1.sha256").read_text().splitlines():
            expected, file = line.split()
            data = (A1 / file).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), expected)
            self.assertEqual(patch.transform(data.decode(), "off").encode(), data)
            if file in ("apple.metal", "post.metal"):
                for mode in patch.MODES[1:]:
                    self.assertEqual(patch.transform(data.decode(), mode).encode(), data)
        self.assertRaises(ValueError, patch.apply, A1.parent / "src218")
        self.assertRaises(ValueError, patch.transform, "", "bad")

    def test_route_and_graph(self):
        for name in RT:
            src = (A1 / (name + ".metal")).read_text()
            for m in patch.MODES:
                self.assertRaises(ValueError, patch.transform, src + "\n", m)
            orig = function(src, "building_light")
            for mode in patch.MODES[1:]:
                with self.subTest(library=name, mode=mode):
                    out = patch.transform(src, mode)
                    self.assertEqual(out, patch.transform(src, mode))
                    for repeat in patch.MODES:
                        self.assertRaises(ValueError, patch.transform, out, repeat)
                    self.assertEqual(function(out, "building_light"), orig)
                    helper = function(out, "f3_building_light")
                    self.assertEqual(helper.count("sky_from("), 1)
                    if mode in ("split", "simd_coalesce"):
                        self.assertEqual(helper.replace("f3_building_light", "building_light"), orig)
                    else:
                        self.assertEqual("climate = 0.0f;" in helper, name == "clear_dusk")
                        self.assertNotIn(" + direct", helper)
                    scene = patch.block(src, "Bounce scene_ray(")
                    private = patch.block(out, "Bounce f3_scene_ray(")
                    self.assertEqual(patch.block(out, "Bounce scene_ray("), scene)
                    self.assertIn("const bool water_1 = false;", private)
                    self.assertNotIn("water_1 ?", out)
                    self.assertNotIn("cityWins", private)
                    self.assertLess(private.index("f3_building_light("), private.index("reliefHit("))
                    restored = private.replace("    const bool water_1 = false;\n", "")
                    if mode in ("late_control", "late_rgb", "simd_coalesce"):
                        query = patch.block(out, "CityHit f3_city_query(")
                        # Only the table access and thread index output may change.
                        begin = query.index("    cityID = static_cast<uint>(_e39.y);")
                        end = query.index("    if (_e44.w < 0.5)", begin)
                        self.assertEqual((query[:begin] +
                                          "    metal::float4 _e44 = material(_e39.y, surfaceColors, _buffer_sizes);\n"
                                          + query[end:]).replace("f3_city_query", "city_query")
                                         .replace("    thread uint& cityID,\n", ""),
                                         patch.block(src, "CityHit city_query("))
                        restored = patch.one(restored, "        uint cityID = 0u;\n", "")
                        restored = patch.one(restored, "f3_city_query(cityID, p_20, r_3, limit_6, false,",
                                             "city_ray(p_20, r_3, limit_6,")
                        if mode == "simd_coalesce":
                            self.assertIn("metal::simd_all(cityID == firstID)", query)
                            self.assertIn("if (uniformID && cityID == firstID)", query)
                            self.assertIn("if (metal::simd_is_first())", query)
                            self.assertIn("leader = surfaceColors[firstID];", query)
                            self.assertIn("_e44 = metal::simd_broadcast_first(leader);", query)
                            self.assertIn("_e44 = surfaceColors[cityID];", query)
                            self.assertEqual(query.count("surface_hit("), 1)
                        else:
                            restored = patch.one(restored, ", surfaceColors, cityID);", ");")
                            if mode == "late_rgb":
                                self.assertEqual(query.count("surfaceColors[cityID]"), 1)
                                self.assertIn("surfaceColors[cityID].w", query)
                                self.assertEqual(helper.count("surfaceColors[cityID].xyz"), 3)
                                side = helper.split("if (metal::abs", 1)[1]
                                self.assertLess(side.index("sky_from("), side.index("surfaceColors[cityID]"))
                            else:
                                self.assertIn("_e44 = surfaceColors[cityID];", query)
                                self.assertEqual(helper.count("hit_2.color.xyz"), 3)
                    elif mode == "outline_bl":
                        self.assertIn("__attribute__((noinline))\nmetal::float3 f3_building_light(", out)
                        self.assertNotIn("CityHit", helper)
                        restored = patch.one(restored, "_e43.d, _e43.face, _e43.color,", "_e43,")
                    restored = restored.replace("f3_", "").replace("    float dist_3,\n",
                                                                   "    float dist_3,\n    bool water_1,\n")
                    self.assertEqual(restored, scene)
                    # Remove only private functions and restore one glass call.
                    start = out.index(scene) + len(scene)
                    stop = out.index(private) + len(private)
                    self.assertIn(helper, out[start:stop])
                    old = " = scene_ray(o_3, ray_6, fp_2, dist_15, false, g,"
                    new = " = f3_scene_ray(o_3, ray_6, fp_2, dist_15, g,"
                    self.assertEqual(out.count(new), 1)
                    self.assertEqual((out[:start] + out[stop:]).replace(new, old), src)
                    self.assertEqual([", true, g," in line for line in out.splitlines()
                                      if " = scene_ray(" in line], [True, True])
                    for key, n in (("tracer.intersect(", 5), ("opaque.intersect(", 1),
                                   ("intersection_query<triangle_data>", 1),
                                   ("accept_any_intersection(true)", 2), ("commit_triangle_intersection(", 0)):
                        self.assertEqual(out.count(key), n)
                    if mode == "outline_bl":
                        helper = patch.one(helper, "    float hit_d,\n    metal::float3 hit_face,\n    metal::float4 hit_color,",
                                           "    CityHit hit_2,")
                        for member in ("d", "face", "color"):
                            helper = helper.replace("hit_" + member, "hit_2." + member)
                        self.assertEqual(helper, function(patch.transform(src), "f3_building_light"))
                    if mode == "far_fp":
                        if name in ("daylight", "clear_dusk"):
                            self.assertIn("(1.0f - windowBlend) == 0.0f", helper)
                            self.assertIn("as_type<uint>(originalCoverage) == as_type<uint>(0.35f)", helper)
                            self.assertIn("? 0.35f : originalCoverage;", helper)
                            helper = patch.one(helper, patch._FAR, patch._COVERAGE)
                        self.assertEqual(helper, function(patch.transform(src), "f3_building_light"))
                    for decisions in ((True,), (False, False), (False, True, False), (False, True, True)):
                        expected = trace(orig, decisions)
                        # JF3-02 schedules sky before the finish-only conditional.
                        actual = trace(helper, decisions, late_rgb=mode == 'late_rgb')
                        self.assertEqual(sorted(actual, key=lambda e:e[0]), sorted(expected, key=lambda e:e[0]))
                        self.assertEqual(sum(k == "sky" for k, _ in expected), int(len(decisions) == 3))
                    print(name, mode, hashlib.sha256(out.encode()).hexdigest())

    def test_graph_negative_controls(self):
        src = (A1 / "hardware.metal").read_text()
        helper = function(patch.transform(src), "f3_building_light")
        for before, after in (("0.245", "0.246"), ("< 0.5", "<= 0.5"), ("0.91", "0.92"),
                              ("sky_from(point,", "sky_from(o_1,"), ("0.073", "0.074"),
                              ("0.00075", "0.00076"), ("0.95 * sun", "sun * 0.95")):
            self.assertNotEqual(trace(helper, (False, True, True)),
                                trace(helper.replace(before, after), (False, True, True)))


    def test_scope_and_type_mutations(self):
        src = (A1 / "hardware.metal").read_text()
        for mode in ("on", "late_rgb"):
            helper = function(patch.transform(src, mode), "f3_building_light")
            for before, after in (("const float weight", "int weight"),
                                  ("const metal::float3 wall", "const metal::half3 wall"),
                                  ("const metal::float3 wall", "const metal::float2 wall"),
                                  ("radiance = metal::mix(wall, coating", "metal::float3 radiance = metal::mix(wall, coating"),
                                  ("radiance, glass, weight", "coating, glass, weight")):
                self.assertIn(before, helper)
                self.assertRaises(ValueError, trace, helper.replace(before, after), (False, True, True))

    def test_placeholder_const_and_far_rounding(self):
        src = (A1 / "daylight.metal").read_text()
        late = function(patch.transform(src, "late_rgb"), "f3_building_light")
        for path in ((True,), (False, False), (False, True, False), (False, True, True)):
            with self.assertRaisesRegex(ValueError, "placeholder"):
                trace(late.replace("surfaceColors[cityID].xyz", "hit_2.color.xyz"), path, late_rgb=True)
        body = function(patch.transform(src), "f3_building_light")
        with self.assertRaisesRegex(ValueError, "assignment to const"):
            trace(body.replace("metal::float3 radiance =", "const metal::float3 radiance ="), (False, False))
        from hit_guard import f32
        from test_hits import bits
        target = f32(.35)
        rounded = f32(1. + f32(target - 1.))
        self.assertNotEqual(bits(rounded), bits(target))
        print("mix(1,.35,1) alternate FP32 lowering", hex(bits(rounded)), "vs", hex(bits(target)))
        for blend, value, group_ok in ((1., rounded, True), (1., target, True),
                                       (.99999994, rounded, True), (1., rounded, False)):
            use = group_ok and f32(1.-blend) == 0 and bits(value) == bits(target)
            self.assertEqual(bits(target if use else value), bits(value))

    def test_simd_same_id_only(self):
        # CPU model checks the eligibility rule, not hardware subgroup formation.
        from test_hits import PACKED, RGB, bits, decoded_face
        same_color = RGB + (bits(PACKED),)
        table = {0: same_color, 37: same_color, 63: same_color, 0xffffff: same_color}
        for active, allowed in (((0,), True), ((37,)*32, True), ((0xffffff,)*7, True),
                                ((37,63), False), ((37,37,0,63), False)):
            share = all(index == active[0] for index in active)
            self.assertEqual(share, allowed)
            indices = (active[0],)*len(active) if share else active
            self.assertEqual(indices, active)
            if not share:
                self.assertEqual(len({table[i] for i in active}), 1)
                self.assertNotEqual((active[0],)*len(active), active)
        self.assertNotEqual(decoded_face(PACKED, (1.,0.,0.)), decoded_face(PACKED, (-1.,0.,0.)))

    def test_assembly(self):
        expected = patch.assemble()
        self.assertEqual(set(expected), set(patch.MODES[1:]))
        clone = patch._BASE / "work/app"
        original = Path.read_bytes
        def read_frozen(p):
            if clone in p.parents:
                return original(A1.parent / "src218" / p.relative_to(clone))
            return original(p)
        with mock.object(Path, "read_bytes", read_frozen):
            self.assertEqual(patch.apply(clone), expected)
        for mode, libs in expected.items():
            self.assertEqual(set(libs), {k + ".metal" for k in RT})
            for name, result in libs.items():
                self.assertEqual(result, patch.transform((A1/name).read_text(), mode))

    def test_gate_and_specialization(self):
        for mode in patch.MODES:
            day = patch.transform((A1 / "daylight.metal").read_text(), mode)
            dusk = patch.transform((A1 / "clear_dusk.metal").read_text(), mode)
            self.assertEqual(day.replace("g.sun.w", "0.24f").replace("g.climate.x", "0.0f")
                             .replace("g.atmosphere.x", "0.0f"), dusk)
        src = (A1 / "hardware.metal").read_text()
        with mock.object(Path, "read_bytes", return_value=b"changed"):
            for mode in ("on", "late_rgb", "late_control"):
                self.assertRaises(ValueError, patch.transform, src, mode)
        with mock.object(patch, "_BASE", Path(__file__).parent / "tmp/nonexistent"):
            self.assertRaises(ValueError, patch.apply, A1)
        # Simulate one drift at a time in memory, never change the real clone.
        clone = patch._BASE / "work/app"
        original = Path.read_bytes
        for dep in patch._DEPENDENCIES:
            def altered(p):
                if p == clone / dep:
                    return b"drift"
                if clone in p.parents:
                    return original(A1.parent / "src218" / p.relative_to(clone))
                return original(p)
            with mock.object(Path, "read_bytes", altered):
                with self.assertRaisesRegex(ValueError, dep):
                    patch.check_clone(clone)


if __name__ == "__main__":
    unittest.main(verbosity=2)
