"""Lightweight source checks only. Never opens a device or modifies the clone."""
import ast
import hashlib
import re
import unittest

from dataclasses import replace

import patch
from hit_guard import Sample, compare

A1 = patch._BASE / "baseline/A1"
RT = ("hardware", "daylight", "clear_dusk", "nocturnal", "night")


def function(src, name):
    start = src.index("metal::float3 " + name + "(\n")
    return src[start:src.index("\n}\n", start) + 3]


def trace(body, decisions):
    """Expand local names in exactly the one-statement-per-line 218/F3 subset.
    Compare expression trees, preserving argument order and all parenthesization
    that affects operations. Calls are opaque. Branch outcomes are forced.
    """
    names = {}
    events = []
    branches = iter(decisions)

    class Resolve(ast.NodeTransformer):
        def visit_Name(self, node):
            return names.get(node.id, node)

    def expression(s):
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
            if active[-1]:
                events.append(("guard", ast.dump(expression(line[4:-3]))))
                active.append(next(branches))
            else:
                active.append(False)
        elif line == "} else {":
            active[-1] = active[-2] and not active[-1]
        elif line == "}":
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
            names[lhs.split()[-1]] = expr
    raise ValueError("no return")


class F3(unittest.TestCase):
    def test_frozen(self):
        for line in (A1.parent / "A1.sha256").read_text().splitlines():
            expected, file = line.split()
            data = (A1 / file).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), expected)
            self.assertEqual(patch.transform(data.decode(), "off").encode(), data)
            if file in ("apple.metal", "post.metal"):
                for mode in ("split", "on"):
                    self.assertEqual(patch.transform(data.decode(), mode).encode(), data)
        self.assertRaises(ValueError, patch.apply, A1.parent / "src218")
        self.assertRaises(ValueError, patch.transform, "", "bad")

    def test_route_and_graph(self):
        for name in RT:
            src = (A1 / (name + ".metal")).read_text()
            self.assertRaises(ValueError, patch.transform, src + "\n")
            orig = function(src, "building_light")
            for mode in ("split", "on"):
                with self.subTest(library=name, mode=mode):
                    out = patch.transform(src, mode)
                    self.assertEqual(out, patch.transform(src, mode))
                    for repeat in ("split", "on"):
                        self.assertRaises(ValueError, patch.transform, out, repeat)
                    self.assertEqual(function(out, "building_light"), orig)
                    helper = function(out, "f3_building_light")
                    self.assertEqual(helper.split(") {", 1)[0].replace("f3_building_light", "building_light"),
                                     orig.split(") {", 1)[0])
                    if mode == "split":
                        self.assertEqual(helper.replace("f3_building_light", "building_light"), orig)
                    else:
                        self.assertEqual(helper.count("sunColor(g)"), 1)
                        self.assertEqual(helper.count("sky_from("), 1)
                        self.assertEqual("climate = 0.0f;" in helper, name == "clear_dusk")
                    # Invert the two edits independently. This covers the whole
                    # file, including all three callers, bindings and hit logic.
                    args = "(p_20, r_3, _e43, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map)"
                    call = "building_light" + args
                    route = "water_1\n                ? " + call + "\n                : f3_" + call
                    self.assertEqual(out.count(route), 1)
                    self.assertEqual(out.count("f3_building_light("), 2)
                    start = out.index(orig) + len(orig)
                    stop = out.index(helper) + len(helper)
                    self.assertTrue(all(x.startswith("//") or not x for x in out[start:out.index(helper)].splitlines()))
                    self.assertEqual((out[:start] + out[stop:]).replace(route, call), src)
                    callers = [line for line in out.splitlines() if " = scene_ray(" in line]
                    self.assertEqual(len(callers), 3)
                    self.assertEqual([", true, g," in x for x in callers], [True, False, True])
                    self.assertIn(", false, g,", callers[1])
                    for decisions in ((True,), (False, False), (False, True, False), (False, True, True)):
                        expected = trace(orig, decisions)
                        self.assertEqual(trace(helper, decisions), expected)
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


    def test_equal_color_distinct_hits_and_water(self):
        ray = "E085/42/main/81,63/0"
        rgb = (0x3e800000, 0x3ec00000, 0x3f000000)
        for receiver in ("glass", "water_radiance", "rayRT"):
            a = Sample(ray, receiver, (42,) * 6, 37, 0x41800000,
                       rgb + (0x48901000,), (0, 0, 0x3f800000), rgb, "city", 37, 0x41800000, rgb)
            compare(ray, receiver, 42, a, a)
            # Coplanar twins, same distance/face/material/pixel.
            twin = replace(a, primitive_id=63, winner_id=63)
            with self.assertRaisesRegex(ValueError, "primitive_id"):
                compare(ray, receiver, 42, a, twin)
            # Terrain hides both city candidates at exactly the same pixel.
            t = replace(a, winner="terrain", winner_id=3, winner_distance_bits=0x41000000)
            with self.assertRaisesRegex(ValueError, "primitive_id"):
                compare(ray, receiver, 42, t, replace(t, primitive_id=63))
            for bad in (None, replace(a, primitive_id=None), replace(a, face_bits=()),
                        replace(a, generations=(42,42,42,41,42,42)), replace(a, ray=ray+"1"),
                        replace(a, winner_distance_bits=0x41800001, distance_bits=0x41800001),
                        replace(a, packed_material=rgb+(0x48901001,)), replace(a, building_bits=(0,0,0))):
                self.assertRaises(ValueError, compare, ray, receiver, 42, a, bad)
            self.assertRaises(ValueError, compare, ray, receiver, 43, a, a)
            other = "glass" if receiver != "glass" else "rayRT"
            self.assertRaises(ValueError, compare, ray, receiver, 42, a, replace(a, receiver=other))

if __name__ == "__main__":
    unittest.main(verbosity=2)
