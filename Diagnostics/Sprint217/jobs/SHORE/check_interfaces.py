"""Run with python3 -B, e.g. check_interfaces.py /path/to/generated_libraries.
Reports textual interface drift only. Review changes manually before testing.
No shader generation, GPU work, or file modification.
"""
from pathlib import Path
import csv, hashlib, re, sys

D = Path(__file__).resolve().parents[2]
B = D / "proof" / "M03stable"
A = D / "baseline"
variants = [Path(x).resolve() for x in sys.argv[1:]] or [A, B]
reader = csv.writer(sys.stdout, lineterminator="\n")
reader.writerow(["dir","library","sha256","check","lines","found","expected","status"])
problems = []
def record(root, lib, digest, check, lines, expected):
    bad = len(lines) != expected
    reader.writerow([root,lib,digest,check," ".join(map(str,lines)),len(lines),expected,"review" if bad else "match"])
    if bad: problems.append((lib,check))

checks = {
    "S07.sea_fs": ("fragment sea_fsOutput sea_fs(",1),
    "S07.mirror_source_sites": ("reflected.sample(repeat_samp,",4),
    "S07.plus_blur_tap": ("reflected.sample(repeat_samp, lookup + smudge,",1),
    "S07.minus_blur_tap": ("reflected.sample(repeat_samp, lookup - smudge,",1),
    "S07.rt_origin": ("metal::float3(0.0, 0.035, 0.0), rayRT",1),
    "S08.inland_origin": ("metal::float3(0.0, 0.04, 0.0),",1),
    "S08.water_radiance_sites_and_definition": (" water_radiance(",3),
    "S08.native_shade": (" ? 0.24 : 0.46, 1.0,",1),
    "S08.native_shore": ("0.14 + (0.6 * rapid)",1),
    "S09.tree_fs": ("fragment tree_fsOutput tree_fs(",1),
    "S09.leaf_fs": ("fragment void leaf_fs(",1),
    "S09.alpha_tests": (" < 0.415)",2),
    "S09.atlas_source_sites": ("grove_atlas.sample(repeat_samp,",3),
    "S09.period_shade": ("periodShade(v.p,",1),
}
libraries = ("apple","hardware","daylight","clear_dusk","night","nocturnal","post")
for root in variants:
    for name in libraries:
        lib = name+".metal"
        path = root / lib
        if not path.is_file():
            record(root, lib, "", "file", [], 1)
            continue
        blob = path.read_bytes()
        digest = hashlib.sha256(blob).hexdigest()
        lines = blob.decode().splitlines()
        for tag, (pattern, expected) in checks.items():
            found = [idx for idx, line in enumerate(lines,1) if pattern in line]
            record(root,lib,digest,tag,found,0 if name=="post" else expected)
        # Track sat() feeding shade_lake, not a similarly named temporary.
        shade = []
        for idx, line in enumerate(lines):
            if "float shade_lake =" not in line: continue
            var = re.search(r"1\.0, (\w+)\);",line)
            if var and any("float "+var[1]+" = sat(light" in prev for prev in lines[max(0,idx-6):idx]):
                shade.append(idx+1)
        record(root,lib,digest,"S08.native_saturation",shade,0 if name=="post" else 1)
if problems: print(f"{len(problems)} textual deviations require manual review", file=sys.stderr)
sys.exit(bool(problems))
