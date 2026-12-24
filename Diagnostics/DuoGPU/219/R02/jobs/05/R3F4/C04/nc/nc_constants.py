"""NC1 · F4 frozen-world shore/lake/beach constants must not drift.

C04 owns the data side of F4-16 (lake levels, beach box, city ellipse). Until
those become versioned metadata, every MSL that ships (A1 and any F4/G3
candidate) must carry the same literals at the same multiplicity as A1.
Exit 0 = PASS, 1 = drift. A built-in negative control proves detection.
Usage: python3 -I -B nc_constants.py A1_DIR [CANDIDATE_DIR ...]
"""
import pathlib, re, sys

LIBS = ["hardware", "daylight", "clear_dusk", "nocturnal", "night"]
# (name, regex) — literal forms exactly as naga/MSL prints them in A1.
CONSTS = [
    ("west_lake_r2", r"8317440\.0"), ("east_lake_r2", r"7182400\.0"),
    ("west_lake_x", r"p_\d+\.x \+ 6800\.0"), ("west_lake_z", r"p_\d+\.z - 4340\.0"),
    ("east_lake_x", r"p_\d+\.x - 8920\.0"), ("east_lake_z", r"p_\d+\.z \+ 7930\.0"),
    ("lake_levels", r"west_?\d* \? 738\.0 : 1264\.0"),
    ("alpine_window", r"> 690\.0\) && \(p_\d+\.y < 1292\.0"),
    ("resort_box", r"< -805\.0\) \|\| \(p_\d+\.x > 429\.0\)\) \|\| \(p_\d+\.z < -2410\.0\)\) \|\| \(p_\d+\.z > -1210\.0\)\) \|\| \(p_\d+\.y > 6\.8"),
    ("tide_band", r"smoothstep\(1\.0, 2\.48, wetline\)\) \* metal::smoothstep\(-2\.5, 0\.0, p_\d+\.y\)"),
]


def census(text):
    return {n: len(re.findall(rx, text)) for n, rx in CONSTS}


def check(ref, cand, label):
    bad = [f"{label}:{n} A1={ref[n]} cand={cand[n]}" for n in ref if ref[n] != cand[n]]
    return bad


def main():
    a1 = pathlib.Path(sys.argv[1])
    ref = {lib: census((a1 / f"{lib}.metal").read_text()) for lib in LIBS}
    for lib, c in ref.items():
        missing = [n for n, v in c.items() if v == 0]
        assert not missing, f"A1 {lib}: pattern not found {missing} (regex rot)"
    print("A1 reference", {k: v for k, v in ref["hardware"].items()})
    # Negative control: perturb one literal in memory; must be caught.
    t = (a1 / "hardware.metal").read_text().replace("738.0 : 1264.0", "738.5 : 1264.0", 1)
    assert check(ref["hardware"], census(t), "neg"), "NEGATIVE CONTROL FAILED: drift not detected"
    print("negative control: drift detected (ok)")
    bad = []
    for d in map(pathlib.Path, sys.argv[2:]):
        for lib in LIBS:
            f = d / f"{lib}.metal"
            if f.exists():
                text = f.read_text()
                if "fragment " not in text:
                    print(f"  skip {d.name}/{lib}: insertion block, not a full library")
                    continue
                bad += check(ref[lib], census(text), f"{d.parent.name}/{d.name}/{lib}")
        print("checked", d)
    print("DRIFT" if bad else "PASS", *bad, sep="\n  ")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
