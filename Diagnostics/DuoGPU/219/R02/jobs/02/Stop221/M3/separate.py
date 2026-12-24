"""02/M3 Stop221 · source-level causal separation of the glass hit/weight path.

python3 -B separate.py OUT.json      (offline, text only, no GPU, no timing)

Inputs (read-only): D/baseline/A1 (A), D/packages/dev221c/proof/src/.../bench219
{GS = GCS3, G = GC3}, and 219 GS regenerated from D/jobs/02/R1/G3/patch.py
transform(A, 'split'). For each of the five libraries it:
  1. verifies package SHAs against D/jobs/02/R3/G3/gc3_production.json;
  2. lists every top-level item that differs from A;
  3. extracts the glass path statement sequence of A scene_ray, 219 GS
     g3_glass_ray, GCS3 and GC3 local blocks, normalises only bindings/renames,
     and classifies each statement into init/sky, air, city, terrain, weight;
  4. aligns them and reports equal / missing / extra per class;
  5. counts scene_ray call sites (compilation-context change).
"""
import difflib
import importlib.util
import json
import os
import re
import sys
from hashlib import sha256
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
D = Path(os.environ["D"])
A1 = D / "baseline/A1"
PKG = D / "packages/dev221c/proof/src/graphics/src/apple/bench219"
NAMES = ("hardware", "daylight", "clear_dusk", "nocturnal", "night")
sys.path.insert(0, str(D / "jobs/02/R3msl/M3"))
import check_msl as C  # noqa: E402  (item splitter only)


def h(t):
    return sha256(t.encode()).hexdigest()


def function(src, head):
    anchor = "\n" + head + "(\n"
    assert src.count(anchor) == 1, head
    i = src.index(anchor) + 1
    return src[i:src.index("\n}\n", i) + 2]


def body(fn):
    return fn[fn.index(") {\n") + 4: fn.rindex("\n}")]


def local_block(src):
    fn = function(src, "metal::float3 city_reflection")
    a = fn.index("        // duo219 R02 GC3 glass local\n")
    b = fn.index("        _e41 = _e114;\n")
    return fn[a:b]


def statements(text):
    out = []
    for line in text.split("\n"):
        s = line.split("//", 1)[0].strip()
        if not s or s in ("{", "}", "} else {"):
            continue
        out.append(s)
    return out


BIND = re.compile(r"^const (metal::float3|float|bool) (p_20|r_3|fp_1|dist_3|water_1) = ")
RENAME = (("g3Aircraft", "_e25"), ("g3Limit", "_e41"))


def normalise(stmts):
    out, binds = [], []
    for s in stmts:
        if BIND.match(s):
            binds.append(s)
            continue
        for a, b in RENAME:
            s = re.sub(r"\b" + a + r"\b", b, s)
        out.append(s)
    return out, binds


def klass(s):
    if re.search(r"optics|hit_3 = Bounce \{12600\.0|return _e17|Bounce _e17", s):
        return "init/sky"
    if re.search(r"canopy_origin|flying\(|_e24|_e25", s):
        return "air"
    if re.search(r"reach_5|limit_6|city_ray|building_light|_e43|_e47|g3City|water_1\) \|\| \(metal::abs\(p_20\.z\)", s):
        return "city"
    if re.search(r"_e65|_e70|reliefHit|_e72|terrainReturn|_e89", s):
        return "terrain"
    if re.search(r"_e95|_e102|extinction_1|_e108|_e112|_e114", s):
        return "weight"
    return "other"


def align(a, b):
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    rows = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        rows.append({"op": op, "A": a[i1:i2], "B": b[j1:j2],
                     "class": sorted({klass(x) for x in a[i1:i2] + b[j1:j2]})})
    eq = sum(i2 - i1 for op, i1, i2, _, _ in sm.get_opcodes() if op == "equal")
    return eq, rows


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main(out_path):
    prod = json.loads((D / "jobs/02/R3/G3/gc3_production.json").read_text())["production"]
    g3r1 = load("g3r1", D / "jobs/02/R1/G3/patch.py")
    result = {"libraries": {}}
    for idx, name in enumerate(NAMES, 1):
        a = (A1 / f"{name}.metal").read_text()
        gcs3 = (PKG / "GS" / f"{name}.metal").read_text()
        gc3 = (PKG / "G" / f"{name}.metal").read_text()
        gs219 = g3r1.transform(a, "split")
        lib = {"sha": {"A": h(a), "GCS3": h(gcs3), "GC3": h(gc3), "GS219": h(gs219)},
               "sha_ok": h(a) == prod["A"][str(idx)] and h(gcs3) == prod["GCS3"][str(idx)]
               and h(gc3) == prod["GC3"][str(idx)]}
        items_a = dict(C.items(a))
        for tag, src in (("GS219", gs219), ("GCS3", gcs3), ("GC3", gc3)):
            it = dict(C.items(src))
            lib.setdefault("changed_items", {})[tag] = {
                "changed": sorted(k for k in items_a if k in it and it[k] != items_a[k]),
                "added": sorted(k for k in it if k not in items_a),
                "removed": sorted(k for k in items_a if k not in it)}
            lib.setdefault("scene_ray_call_sites", {})[tag] = src.count("= scene_ray(")
        lib["scene_ray_call_sites"]["A"] = a.count("= scene_ray(")
        lib["scene_ray_text_equal_A"] = {t: function(s, "Bounce scene_ray") == function(a, "Bounce scene_ray")
                                         for t, s in (("GS219", gs219), ("GCS3", gcs3), ("GC3", gc3))}
        seq_a, _ = normalise(statements(body(function(a, "Bounce scene_ray"))))
        seq_gs, _ = normalise(statements(body(function(gs219, "Bounce g3_glass_ray"))))
        seq_s3, binds = normalise(statements(local_block(gcs3)))
        seq_c3, _ = normalise(statements(local_block(gc3)))
        seq_a = [s for s in seq_a if s != "return _e114;"]
        seq_gs = [s for s in seq_gs if s != "return _e114;"]
        lib["gcs3_bindings"] = binds
        for tag, (x, y) in (("A_vs_GS219", (seq_a, seq_gs)), ("A_vs_GCS3", (seq_a, seq_s3)),
                            ("GS219_vs_GCS3", (seq_gs, seq_s3)), ("GCS3_vs_GC3", (seq_s3, seq_c3))):
            eq, rows = align(x, y)
            lib.setdefault("alignment", {})[tag] = {"equal_statements": eq, "len": [len(x), len(y)], "diff": rows}
        per = {}
        for s in seq_a:
            per.setdefault(klass(s), {"A": 0, "in_GCS3_verbatim": 0})
            per[klass(s)]["A"] += 1
            per[klass(s)]["in_GCS3_verbatim"] += int(s in seq_s3)
        lib["per_class_A_statements_found_verbatim_in_GCS3"] = per
        result["libraries"][name] = lib
    Path(out_path).write_text(json.dumps(result, indent=1, ensure_ascii=False))
    hw = result["libraries"]["hardware"]
    print("sha_ok:", all(l["sha_ok"] for l in result["libraries"].values()))
    for tag, al in hw["alignment"].items():
        print(tag, "equal", al["equal_statements"], "len", al["len"], "diffs", len(al["diff"]))
    print("scene_ray call sites:", hw["scene_ray_call_sites"], "scene_ray text equal A:", hw["scene_ray_text_equal_A"])
    print("changed items:", {k: v["changed"] + v["added"] for k, v in hw["changed_items"].items()})
    print("per-class (hardware):", hw["per_class_A_statements_found_verbatim_in_GCS3"])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(HERE / "evidence/separate.json"))
