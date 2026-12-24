"""Static PH1 checks. Run via python3 -B selfcheck.py > evidence.json."""
import ast
import hashlib
import itertools
import json
import operator
from pathlib import Path
import re
from patch import apply, KEYS

JOB = Path(__file__).resolve().parent
D = JOB.parents[1]
BLOCK = re.compile(r"^    // PH1 (\w+)\n(.*?)^    // PH1 end\n", re.M | re.S)
EXPECTED = {
    "building": ["landscape"],
    "vegetation": ["tree_fs"],
    "aircraft": ["air_fs", "canopy_fs", "canopy_fs", "rotor_fs", "skin_fs"],
    "terrain": ["landscape", "ridge_fs"],
    "water": ["landscape", "sea_fs"],
}


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def section(src, name):
    head = (f"fragment {name}Output " if name.endswith("_fs") else "metal::float4 ") + name + "(\n"
    start = src.index(head)
    end = src.index("\n}", start) + 2
    return src[start:end]


def opaque(src):
    # Trace the return values in the original opaque shaders. Validate alpha=1
    # at tonemap/sea exits and both endpoints of terrain distance interpolation.
    assert re.search(r"return metal::float4\(.*?, 1\.0\);", section(src, "tonemap"))
    funcs = ["tree_fs", "air_fs", "skin_fs", "ridge_fs", "hills", "landscape", "sea_fs"]
    if "metal::float4 terra_hills(" in src:
        funcs.append("terra_hills")
    for name in funcs:
        fn = section(src, name)
        opaque_ids = set(re.findall(r"metal::float4 (_e\d+) = (?:tonemap|hills|terra_hills)\(", fn))
        out = re.findall(r"return (.+);", fn)
        assert out
        for expr in out:
            if name.endswith("_fs"):
                assert expr.startswith(name + "Output { ") and expr.endswith(" }")
                expr = expr[len(name + "Output { "):-2]
            if name == "sea_fs":
                assert expr.startswith("metal::float4(") and expr.endswith(", 1.0)")
            elif expr.startswith("metal::mix("):
                a, b = expr[len("metal::mix("):].split(", ")[:2]
                assert {a, b} <= opaque_ids, (name, expr)
            else:
                assert expr in opaque_ids, (name, expr)
        expected_discards = {"tree_fs": 1, "air_fs": 2}.get(name, 0)
        assert fn.count("discard_fragment()") == expected_discards


def reject(src, key):
    try:
        apply(src, key)
    except ValueError:
        return
    raise AssertionError("Incorrect input accepted")


def check(src, generated, key):
    # Remove every added guard. If any other character changed, fail.
    assert BLOCK.sub("", generated) == src
    seen = []
    positions = []
    for m in BLOCK.finditer(generated):
        assert m[1] == key
        code = m[2].strip()
        assert code.startswith("if (g.origin.w == 0.0) {") and code.endswith("}")
        depth = 0
        for i, c in enumerate(code[code.index("{"):]):
            depth += int(c == "{") - int(c == "}")
            if depth == 0:
                assert i == len(code) - code.index("{") - 1
        assert depth == 0
        assert "[[" not in code and "sample_mask" not in code
        func = generated.rindex("\n}", 0, m.start())
        header = generated[func+2:m.start()]
        name = re.search(r"(?:fragment \w+Output |metal::float4 )(\w+)\(\n", header)[1]
        old = section(src, name)
        assert "constant Globals& g" in old
        if name == "landscape":
            assert header.index("district_normal(") < header.index("metal::fwidth(") < header.index("float footprint_1 =")
            assert "return " not in header
            surface = re.search(r"Surface (\w+),", header)[1]
            assert f"p = {surface}.part;" in code and f"k = metal::rint({surface}.paint.w);" in code
        if name == "tree_fs":
            assert header.count("grove_atlas.sample(") == 2
            assert header.index("leaf = metal::mix(") < header.index("if (_e66 < 0.415)") < header.index("discard_fragment()")
        if name == "air_fs":
            assert code.index("s_2.part >= 20.0") < code.index("return air_fsOutput") < code.index("discard_fragment()")
            assert old.index("s_2.part >= 20.0") < old.index("return air_fsOutput") < old.index("discard_fragment()")
            assert old[:old.index("discard_fragment()")].count("return air_fsOutput") == 2
            assert old.count("discard_fragment()") == code.count("discard_fragment()") == 2
            clip = old[old.index("bool _e1673 ="):old.index("metal::float3 _e1714 =")]
            assert " ".join(clip.split()) in " ".join(code.split())
            for field in ("x_8", "z_3", "glass_5"):
                assert re.search(rf"\b{field} = .+;", old)[0] in code
        if name in ("canopy_fs", "rotor_fs"):
            # Match the original alpha expression, then verify each moved definition.
            if name == "canopy_fs":
                assert "if (nv_2 <= 0.0)" in header and "discard_fragment()" in header
                if "highlight" in code:
                    assert "night_air_reflection(" in header and "float highlight =" in header
            else:
                assert "float alpha_5 =" in header and "metal::fwidth(" in header
            out = re.search(r"metal::float4\(metal::float3\(0.5\), (.*?)\) \};", code)[1]
            assert ".xyz, " + out + ") };" in old
            for line in code.splitlines():
                if line.strip().startswith(("float ", "bool ", "metal::float4 ")):
                    assert line.strip() in old
        else:
            assert "metal::float4(0.5, 0.5, 0.5, 1.0)" in code
        seen.append(name)
        positions.append(generated.count("\n", 0, m.start()) + 1)
    assert seen == EXPECTED[key], seen
    for name in ("mirror_land_fs", "mirror_ridge_fs", "facade_clip_fs", "covered_fs", "leaf_fs", "solar_depth", "mist_fs"):
        # leaf_fs is void. Some software libraries do not emit the RT solar entry.
        sig = " " + name + "(\n"
        if sig in src:
            start = src.index(sig)
            assert src[start:src.index("\n}", start)+2] in generated
    return positions


def masks(src):
    # Only parse the small numeric comparisons we inserted. No shader or Python
    # evaluation. Include fractional window flags, legacy material IDs and roads.
    operations = {ast.Eq: operator.eq, ast.Lt: operator.lt, ast.GtE: operator.ge, ast.LtE: operator.le}

    def parse(node):
        if isinstance(node, ast.Name):
            assert node.id in ("p", "k")
            return (lambda p, k: p) if node.id == "p" else (lambda p, k: k)
        if isinstance(node, ast.Constant):
            return lambda p, k: node.value
        if isinstance(node, ast.BoolOp):
            combine = {ast.And: all, ast.Or: any}[type(node.op)]
            children = [parse(c) for c in node.values]
            return lambda p, k: combine(c(p, k) for c in children)
        assert isinstance(node, ast.Compare) and len(node.ops) == 1
        compare = operations[type(node.ops[0])]
        lhs, rhs = parse(node.left), parse(node.comparators[0])
        return lambda p, k: compare(lhs(p, k), rhs(p, k))

    guards = {}
    for key in ("building", "terrain", "water"):
        block = BLOCK.search(apply(src, key))[2]
        cond = re.search(r"\n        if \((.*?)\) \{", block, re.S)[1]
        cond = " ".join(cond.replace("||", " or ").replace("&&", " and ").split())
        guards[key] = parse(ast.parse(cond, mode="eval").body)
    expected = {
        (0, 0): "terrain", (86, 31): "terrain", (3.5, 50): "terrain",
        (7, 1): "water", (3.5, 31): "water", (3.5, 51): "water", (3.5, 52): "water",
        (1, 0): "building", (8, 0): "building", (9, 0): "building",
        (3.5, 1.375): "building", (3.5, 32.25): "building", (3.5, 54): "building",
        (3.5, 59): "building", (3.5, 60): "building", (3.5, 64): "building",
        (3.5, 24): None, (3.5, 27): None, (3.5, 47): None, (3.5, 65): None,
        (4, 1): None, (90, 32): None, (89, 31): None, (3.5, 0): None,
    }
    for (p, v), target in expected.items():
        assert [k for k, test in guards.items() if test(p, round(v))] == ([] if target is None else [target])
    count = 0
    for p, k in itertools.product([0, 1, 3, 3.5, 4, 7, 8, 9, 85, 86, 89, 90], range(128)):
        assert sum(test(p, k) for test in guards.values()) <= 1
        count += 1
    return {"material_cases": len(expected), "disjoint_part_tag_pairs": count}


def main():
    if not __debug__:
        raise RuntimeError("Run without -O")
    rows = []
    for side, folder in [("B", "proof/M03stable"), ("A", "baseline")]:
        for lib in ("hardware", "clear_dusk", "daylight", "night", "nocturnal", "apple", "post"):
            src = (D / folder / (lib + ".metal")).read_text()
            if lib != "post":
                opaque(src)
            reject(src, "all")
            reject(src + " ", "building")
            for key in KEYS:
                out = apply(src, key)
                assert out == apply(src, key)
                if lib == "post":
                    assert out == src
                    lines = []
                else:
                    lines = check(src, out, key)
                    reject(out, "water")
                rows.append(dict(arm=side, library=lib, key=key, source_sha256=sha(src),
                                 output_sha256=sha(out), guard_lines=lines))
    print(json.dumps({"scope": "static only", "checked": len(rows), "variants": sum(bool(r["guard_lines"]) for r in rows),
                      "hardware_B_cases": masks((D / "proof/M03stable/hardware.metal").read_text()),
                      "rows": rows}, indent=2))


if __name__ == "__main__":
    main()
