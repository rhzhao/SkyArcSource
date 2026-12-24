"""Lightweight source checks only. Never opens a device or modifies the clone."""
import ast
import hashlib
import re
import unittest

from pathlib import Path
from unittest.mock import patch as mock

import patch
import probe
from test_hits import Hits

A1 = patch._BASE / "baseline/A1"
RT = ("hardware", "daylight", "clear_dusk", "nocturnal", "night")


def function(src, name):
    start = src.index("metal::float3 " + name + "(\n")
    return src[start:src.index("\n}\n", start) + 3]


def trace(body, decisions, late_rgb: bool = False, *, immutable=False):
    """Expand local names in exactly the one-statement-per-line 218/F3 subset.
    Compare expression trees, preserving argument order and all parenthesization
    that affects operations. Calls are opaque. Branch outcomes are forced.
    """
    if late_rgb and immutable is not True:
        raise ValueError("symbolic substitution needs an immutable page assumption")
    scopes = [{}]
    types = {
        "bool": "_e16",
        "uint": "cityID",
        "float": "_e14 sun_4 filtered _e154 haze_3 incidence sun footprint coverage weight climate haze finish",
        "metal::float2": "uv_10 window band_1 tangent uv edge band",
        "metal::float3": "result q_14 _e26 wall_1 finish_1 _e97 _e124 glazing _e128 _e161 _e162 wall radiance coating point sky glass",
        "metal::float4": "_e11 tint",
    }
    declared = {key: t for t, group in types.items() for key in group.split()}
    events = []
    branches = iter(decisions)

    def parse(s):
        s = s.replace("metal::", "metal_").replace("&&", "and").replace("0.0f", "zero_f")
        s = re.sub(r'(sunset\(g\)|_e16) \? 0\.0 : (\w+)', r'choose(\1, 0.0, \2)', s)
        s = re.sub(r'\(((?:hit_2\.color\.w|hit_2\.tag|finish) (?:==|>) [03]\.0)\) \? (metal_float3\([^)]+\)|0\.\d+) : (metal_float3\([^)]+\)|0\.\d+)',
                   r'choose(\1, \2, \3)', s)
        try:
            return ast.parse(s, mode="eval").body
        except SyntaxError as exc:
            raise ValueError("unsupported expression " + s) from exc

    def matches(node, token):
        return ast.dump(node) == ast.dump(parse(token))

    class CheckReads(ast.NodeVisitor):
        def visit_Attribute(self, node):
            if node.attr == "w" and matches(node.value, "hit_2.color"):
                return
            if isinstance(node.value, ast.Name) and node.value.id == "hit_2":
                if node.attr not in ("tag", "d", "face", "id"):
                    raise ValueError("late RGB placeholder or aggregate")
                return
            self.generic_visit(node)

        def visit_Name(self, node):
            if node.id == "hit_2":
                raise ValueError("late RGB placeholder via whole hit")

    class Resolve(ast.NodeTransformer):
        def visit_Name(self, node):
            for scope in reversed(scopes):
                if node.id in scope:
                    return scope[node.id][0]
            if node.id in declared:
                raise ValueError("out-of-scope " + node.id)
            return node

        def visit_Attribute(self, node):
            if isinstance(node.value, ast.Name) and node.value.id == "hit_2":
                if node.attr == "tag":
                    return parse("hit_2.color.w")
                if node.attr == "early":
                    return parse("surfaceColors[hit_2.id]")
            node = self.generic_visit(node)
            if node.attr == "xyz" and matches(node.value, "surfaceColors[hit_2.id]"):
                return parse("hit_2.color.xyz")
            return node

        def visit_Call(self, node):
            node = self.generic_visit(node)
            if isinstance(node.func, ast.Name) and node.func.id == "f3_tag":
                if not matches(node, "f3_tag(surfaceColors[hit_2.id].w)"):
                    raise ValueError("wrong tag source")
                return parse("hit_2.color.w")
            return node

    def expression(s):
        return Resolve().visit(parse(s))

    if late_rgb:
        # Check every branch before substituting aliases. Parentheses disappear
        # in the AST. Taking an aggregate or alias to a placeholder also fails.
        for line in map(str.strip, body.split(") {\n", 1)[1].splitlines()):
            if line.startswith("if ("):
                CheckReads().visit(parse(line[4:-3]))
            elif line.startswith("return "):
                CheckReads().visit(parse(line[7:-1]))
            elif " = " in line and not line.startswith("//"):
                CheckReads().visit(parse(line[:-1].split(" = ", 1)[1]))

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


def verify_simd(out):
    query = patch.block(out, "CityHit f3_city_query(")
    pos = 0
    for token in ("const uint cityID = static_cast<uint>(_e39.y);",
                  "const uint firstID = metal::simd_broadcast_first(cityID);",
                  "const bool uniformID = metal::simd_all(cityID == firstID);",
                  "if (uniformID && cityID == firstID) {", "if (metal::simd_is_first()) {",
                  "leader = surfaceColors[firstID];", "decoded = f3_decode_oct(leader.w);",
                  "metal::simd_broadcast_first(leader);", "metal::simd_broadcast_first(decoded);",
                  "f3_face(objectData.xyz, ray_3)", "const metal::float4 tint = surfaceColors[cityID];",
                  "return surface_hit(_e39.x, ray_3, tint);"):
        pos = query.index(token, pos) + len(token)
    if re.findall(r"surfaceColors\s*\[([^]]+)\]", query) != ["firstID","cityID"]:
        raise ValueError("unexpected surface read")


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
                    if mode == "split":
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
                    if mode in ("late_control", "simd_coalesce"):
                        is_simd = mode == "simd_coalesce"
                        query = patch.block(out, ("CityHit" if is_simd else "F3City") + " f3_city_query(")
                        self.assertNotIn("shadow", query)
                        self.assertNotIn("nativeAny(", query)
                        self.assertNotIn("nativeHit(", query)
                        self.assertNotIn("thread uint&", query)
                        self.assertNotIn("_buffer_sizes", query)
                        restored = patch.one(restored, "limit_6, g, nativeScene, surfaceColors);",
                                             "limit_6, g, nativeScene, surfaceColors, _buffer_sizes);")
                        base_query = patch.block(src, "CityHit city_query(")
                        self.assertIn(base_query[base_query.index("    metal::float2 _e39 ="):
                                                 base_query.index("    metal::float4 _e44 =")], query)
                        self.assertIn("if (_e12 < 0.5)", query)
                        self.assertIn("const uint cityID = static_cast<uint>(_e39.y);", query)
                        raw = patch.block(src, "CityHit surface_hit(")
                        decode = patch.block(out, "metal::float4 f3_decode_oct(")
                        self.assertIn(raw[raw.index("    metal::float3 n_5"):raw.index("    metal::float3 _e51")]
                                      .replace("tint_2.w", "word"), decode)
                        self.assertIn("return metal::float4(n_5, f3_tag(word));", decode)
                        self.assertNotIn("ray_", decode)
                        self.assertIn("return static_cast<float>(packed >> 16u) - 2.0;",
                                      patch.block(out, "float f3_tag("))
                        self.assertIn("return (metal::dot(_e54, ray_2) > 0.0) ? -(_e52) : _e51;",
                                      patch.block(out, "metal::float3 f3_face("))
                        restored = patch.one(restored, "f3_city_query(", "city_ray(")
                        if is_simd:
                            self.assertEqual(helper, function(patch.transform(src), "f3_building_light"))
                            for token in ("metal::simd_all(cityID == firstID)", "if (uniformID && cityID == firstID)",
                                          "if (metal::simd_is_first())", "leader = surfaceColors[firstID];",
                                          "if (!(leader.w < 0.5))", "decoded = f3_decode_oct(leader.w);",
                                          "metal::simd_broadcast_first(leader)", "metal::simd_broadcast_first(decoded)",
                                          "f3_face(objectData.xyz, ray_3)", "return surface_hit(_e39.x, ray_3, tint);"):
                                self.assertIn(token, query)
                            self.assertNotIn("cityID", private)
                        else:
                            restored = patch.one(restored, "F3City _e43 =", "CityHit _e43 =")
                            self.assertNotIn("CityHit", query)
                            self.assertIn("if (word < 0.5)", query)
                            self.assertIn("f3_face(data.xyz, ray_3), _e39.x, data.w, " + "early", query)
                            side = helper.split("if (metal::abs", 1)[1].split("} else {", 1)[0]
                            self.assertNotIn("hit_2.tag", side.split("sky_from(", 1)[1])
                            self.assertIn("early = surfaceColors[cityID];", query)
                            self.assertEqual(helper.count("hit_2.early"), 3)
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
                    for decisions in ((True,), (False, False), (False, True, False), (False, True, True)):
                        expected = trace(orig, decisions)
                        # JF3-02 schedules sky before the finish-only conditional.
                        actual = trace(helper, decisions)
                        self.assertEqual(sorted(actual, key=lambda e:e[0]), sorted(expected, key=lambda e:e[0]))
                        self.assertEqual(sum(k == "sky" for k, _ in expected), int(len(decisions) == 3))
                    print(name, mode, hashlib.sha256(out.encode()).hexdigest())

    def test_held_modes(self):
        for name in RT:
            src = (A1 / (name + ".metal")).read_text()
            for mode in ("halfspace_sky","late_rgb"):
                self.assertRaises(ValueError, patch.transform, src, mode)
            self.assertRaises(ValueError, probe.diagnostic, src, "halfspace_sky")
            helper = function(probe.diagnostic(src, "late_rgb"), "f3_building_light")
            self.assertRaises(ValueError, trace, helper, (True,), True)
            for decisions in ((True,), (False,False), (False,True,False), (False,True,True)):
                actual = trace(helper, decisions, late_rgb=True, immutable=True)
                self.assertEqual(sorted(actual), sorted(trace(function(src,"building_light"), decisions)))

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
            helper = function(probe.diagnostic(src, mode), "f3_building_light")
            for before, after in (("const float weight", "int weight"),
                                  ("const metal::float3 wall", "const metal::half3 wall"),
                                  ("const metal::float3 wall", "const metal::float2 wall"),
                                  ("radiance = metal::mix(wall, coating", "metal::float3 radiance = metal::mix(wall, coating"),
                                  ("radiance, glass, weight", "coating, glass, weight")):
                self.assertIn(before, helper)
                self.assertRaises(ValueError, trace, helper.replace(before, after), (False, True, True))

    def test_placeholder_const_and_far_rounding(self):
        src = (A1 / "daylight.metal").read_text()
        late = function(probe.diagnostic(src, "late_rgb"), "f3_building_light")
        for path in ((True,), (False, False), (False, True, False), (False, True, True)):
            for term in ("hit_2.color.xyz", "(hit_2.color).xyz", "((hit_2).color).rgb", "hit_2.color",
                         "(hit_2.color).x", "(hit_2.color).y", "(hit_2.color).z", "hit_2.color[0]",
                         "hit_2.early.xyz", "hit_2"):
                with self.assertRaisesRegex(ValueError, "placeholder"):
                    trace(late.replace("surfaceColors[cityID].xyz", term), path, late_rgb=True, immutable=True)
            with self.assertRaisesRegex(ValueError, "placeholder"):
                trace(late.replace("tint = surfaceColors[cityID]", "tint = (hit_2.color)"), path, late_rgb=True, immutable=True)
        self.assertNotIn("far_fp", patch.MODES)
        self.assertRaises(ValueError, patch.transform, src, "far_fp")
        body = function(patch.transform(src), "f3_building_light")
        with self.assertRaisesRegex(ValueError, "assignment to const"):
            trace(body.replace("metal::float3 radiance =", "const metal::float3 radiance ="), (False, False))
        from hit_guard import f32
        from test_hits import bits
        target = f32(.35)
        rounded = f32(1. + f32(target - 1.))
        self.assertNotEqual(bits(rounded), bits(target))
        print("mix(1,.35,1) alternate FP32 lowering", hex(bits(rounded)), "vs", hex(bits(target)))

    def test_simd_generated_mutations(self):
        for name in RT:
            src = (A1 / (name + ".metal")).read_text()
            generated = patch.transform(src,"simd_coalesce")
            verify_simd(generated)
            for old,new in (("metal::simd_all(cityID == firstID)", "true"),
                            ("metal::simd_all(cityID == firstID)", "metal::simd_any(cityID == firstID)"),
                            ("uniformID && cityID == firstID", "uniformID"),
                            ("surfaceColors[firstID]", "surfaceColors[cityID ^ 1u]"),
                            ("surfaceColors[cityID]", "surfaceColors[firstID]"),
                            ("f3_face(objectData.xyz, ray_3)", "objectData.xyz")):
                self.assertRaises(ValueError, verify_simd, patch.one(generated, old, new))

    def test_assembly(self):
        expected = patch.assemble()
        self.assertEqual(set(expected), set(patch.MODES[1:]))
        clone = patch._BASE / "work/mock_f3"
        original = Path.read_bytes
        def read_frozen(p):
            if clone in p.parents:
                return original(A1.parent / "src218" / p.relative_to(clone))
            return original(p)
        with mock.object(Path, "read_bytes", read_frozen), mock.object(Path, "is_dir", return_value=True), mock.object(Path, "resolve", lambda p, **kw:p):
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
        clone = patch._BASE / "work/mock_f3"
        original = Path.read_bytes
        for dep in patch._DEPENDENCIES:
            def altered(p):
                if p == clone / dep:
                    return b"drift"
                if clone in p.parents:
                    return original(A1.parent / "src218" / p.relative_to(clone))
                return original(p)
            with mock.object(Path, "read_bytes", altered), mock.object(Path, "is_dir", return_value=True), mock.object(Path, "resolve", lambda p, **kw:p):
                with self.assertRaisesRegex(ValueError, dep):
                    patch.check_clone(clone)


if __name__ == "__main__":
    unittest.main(verbosity=2)
