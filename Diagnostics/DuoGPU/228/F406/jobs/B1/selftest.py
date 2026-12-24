"""Run in jobs/B1 with TMPDIR=$PWD and PYTHONDONTWRITEBYTECODE=1."""
from pathlib import Path
import difflib
import hashlib
import json
import re
import subprocess

from candidate import transform

JOB = Path(__file__).resolve().parent
OLD = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown")
CHECK = "/Volumes/SkyArcStorage/Temp/DuoGPU/223/Solar01/mslcheck"
LIBS = ("daylight", "clear_dusk")
SOURCE = OLD / "R2"
STEMS = ("water_radiance", "city_reflection", "facade_glass", "district_paving", "kovik_surface")
PARAMS = {
    "water_radiance": ["metal::float3 p_21", "metal::float3 r_4", "float dist_4", "metal::float3 _e9"],
    "city_reflection": ["metal::float3 o_3", "metal::float3 ray_6", "float fp_2",
                        "float dist_15", "metal::float3 background"],
}


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(data):
    return hashlib.sha256(data.encode()).hexdigest()


def body(text, name):
    hits = re.findall(r"^[^\n]*\b" + re.escape(name) + r"\(\n[\s\S]*?^}\n", text, re.M)
    check(len(hits) == 1, "definition " + name)
    return hits[0]


def verify(old, new):
    # Independently reconstruct the original expressions, parameter types,
    # positional bindings and all call sites, including the resource order.
    forward = body(new, "f1_forward")
    start = new.index("__attribute__((noinline)) metal::float3 b1_hit_water_radiance(")
    declarations = []
    for name in STEMS:
        base = body(old, name)
        private = body(new, "b1_" + name)
        if name in PARAMS:
            hit = body(new, "b1_hit_" + name)
            declarations.append(hit)
            check(hit.startswith("__attribute__((noinline)) metal::float3 "), "noinline")
            head, trace = hit.split(") {\n", 1)
            arg_names = [p.split()[-1] for p in PARAMS[name]]
            resources = base[base.index("    constant Globals& g,"):base.index("\n) {")]
            arg_names.extend(re.findall(r" (\w+),?$", resources, re.M))
            check(len(arg_names) == 12 + len(PARAMS[name]), "resource count")
            check(head.split("(\n", 1)[1] == "    " + ", ".join(PARAMS[name]) + ",\n" + resources + "\n", "ABI")
            call = "    return b1_hit_" + name + "(" + ", ".join(arg_names) + ");\n}\n"
            check(private.endswith(call), "trace argument order")
            restored = private[:-len(call)] + trace
            check(trace.count("scene_ray(") == 1, "ray count")
        else:
            restored = private
        declarations.append(private)
        check(restored.replace("b1_", "") == base, "restored source " + name)
    check(new[start:new.index(forward)] == "\n".join(declarations) + "\n", "unexpected insertion")
    check(forward.count("b1_") == 3 and new.count("b1_facade_glass(") == 4, "scope")
    check(new.count("b1_") == 16, "scope count")
    restored_src = new[:start] + forward.replace("b1_", "") + new[new.index(forward) + len(forward):]
    check(restored_src == old, "shared or entrypoint drift")
    return {"reconstructed_source": sha(restored_src), "restored_helpers": list(STEMS)}


def trace_closure(src):
    symbols = {m[1]: m[0] for m in re.finditer(
        r"^(?:__attribute__\(\(noinline\)\) )?(?:inline )?[\w:]+ (\w+)\(\n[\s\S]*?^}\n", src, re.M)}
    pending, seen = ["scene_ray"], set()
    while pending:
        fn = pending.pop()
        if fn in seen:
            continue
        seen.add(fn)
        pending.extend(x for x in re.findall(r"\b(\w+)\(", symbols[fn]) if x in symbols)
    combined = "".join(symbols[x] for x in sorted(seen))
    check(not re.search(r"\b(fwidth|dfdx|dfdy)\b|\.sample_compare\(", combined), "derivative in trace closure")
    samples = [l.strip() for l in combined.splitlines() if ".sample(" in l]
    check(all("metal::level(0.0)" in line for line in samples), "implicit sample")
    return {"source_symbols": sorted(seen), "explicit_lod_calls": samples}


def fails(action, context):
    try:
        action()
    except ValueError:
        return
    raise RuntimeError("unexpectedly accepted " + context)


def test(lib, src):
    new = transform(src, lib)
    check(new == transform(src, lib), "nondeterministic transform")
    record = verify(src, new)
    record.update(trace_closure(new))
    controls = {
        "empty": "",
        "truncated": src[:-1],
        "ambiguous": src + body(src, "city_reflection"),
        "clip": src.replace("facade_clip_fs(", "altered_clip_fs("),
        "gate": src.replace("dist_15 >= 3200.0", "dist_15 > 3200.0"),
        "binding": src.replace("nativeScene [[buffer(2)]]", "nativeScene [[buffer(5)]]"),
        "wrong_time": (SOURCE / (LIBS[lib == LIBS[0]] + ".metal")).read_text(),
        "prior_R3": (OLD / "R3" / (lib + ".metal")).read_text(),
        "applied_twice": new,
    }
    for case, bad in controls.items():
        check(src != bad, "missing negative " + case)
        fails(lambda: transform(bad, lib), case)
    mutations = {
        "water_flag": ("b1_hit_water_radiance", "dist_4, true,", "dist_4, false,"),
        "binding_swap": ("b1_city_reflection", "nativeVehicle, nativeScene,", "nativeScene, nativeVehicle,"),
        "threshold": ("b1_city_reflection", "dist_15 >= 3200.0", "dist_15 > 3200.0"),
        "inactive_clip": ("facade_clip_fs", " = landscape(", " = f1_landscape("),
        "noinline": ("b1_hit_city_reflection", "__attribute__((noinline)) ", ""),
        "fp_distance_swap": ("b1_city_reflection", "ray_6, fp_2, dist_15,", "ray_6, dist_15, fp_2,"),
    }
    for case, (fn, old, bad) in mutations.items():
        part = body(new, fn)
        check(part.count(old) == 1, case + " mutation missing")
        edited = new.replace(part, part.replace(old, bad))
        fails(lambda: verify(src, edited), case)
    out = JOB / (lib + ".metal")
    out.write_text(new)
    diff = "".join(difflib.unified_diff(src.splitlines(True), new.splitlines(True),
                   "R2/" + out.name, "B1/" + out.name))
    (JOB / (out.name + ".diff")).write_text(diff)
    record.update(source_F=sha(src), output=sha(new), added_bytes=len(new.encode())-len(src.encode()),
                  added_lines=new.count("\n")-src.count("\n"),
                  input_controls=list(controls), output_mutation_controls=list(mutations))
    return record


if __name__ == "__main__":
    pins = json.loads((SOURCE / "pins.json").read_text())
    check(pins["arm"] == "F", "not R2 F")
    evidence = {"candidate_sha256": sha((JOB / "candidate.py").read_text()), "identity": [], "libraries": {}}
    for lib, meta in pins["libs"].items():
        src = (SOURCE / (lib + ".metal")).read_bytes().decode()
        check(sha(src) == meta["F"], "wrong F source")
        if lib in LIBS:
            evidence["libraries"][lib] = test(lib, src)
        else:
            check(transform(src, lib) is src, "changed " + lib)
            evidence["identity"].append(lib)
    check(tuple(evidence["libraries"]) == LIBS, "missing library")
    for name in ["unknown", "daylight.metal", "CLEAR_DUSK"]:
        check(transform("opaque", name) == "opaque", name)
        evidence["identity"].append(name)
    with (JOB / "runtime.log").open("w") as log:
        for lib in LIBS:
            result = subprocess.run([CHECK, lib + ".metal"], cwd=JOB, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True)
            log.write(result.stdout)
            check(result.returncode == 0 and "compile ok 53 entry points" in result.stdout, "compile " + lib)
            evidence["libraries"][lib]["mslcheck"] = result.stdout.strip()
    (JOB / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
    print("PASS", list(evidence["libraries"]), evidence["identity"])
