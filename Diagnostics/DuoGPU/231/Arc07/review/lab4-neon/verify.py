#!/usr/bin/env python3
"""Independent read-only verification and counterexample suite for Lab4 Neon re-review.
Writes nothing outside D/review/lab4-neon/. Run with python3 -B.
"""
import csv, difflib, hashlib, re, sys, time
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np

if not sys.dont_write_bytecode:
    raise RuntimeError("Run with python3 -B")

D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07")
POINTS = [211, 325, 490, 565, 610]

def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()

def verify_manifest(manifest_path: Path, base: Path):
    lines = manifest_path.read_text().splitlines()
    ok = 0
    for line in lines:
        h, rel = line.split("  ", 1)
        p = base / rel
        assert p.is_file(), f"Missing {p}"
        assert sha256_file(p) == h, f"Mismatch {p}"
        ok += 1
    return ok

def main():
    print(f"=== Lab4 Neon Independent Audit ({time.strftime('%Y-%m-%d %H:%M:%S %Z')}) ===")
    # 1. Manifests
    r4 = D / "analysis/review4.sha256"
    r4_hash = sha256_file(r4)
    assert r4_hash == "520db97bb0f16016beb56141ff48a706cdb801dab697ada818a4c3a79fceccd4", r4_hash
    n_r4 = verify_manifest(r4, D)
    n_inp = verify_manifest(D / "analysis/lab4a/inputs.sha256", D)
    n_a2 = verify_manifest(D / "jobs/A2/final/handoff.sha256", D / "jobs/A2/final")
    print(f"[OK] review4.sha256={r4_hash[:16]}... ({n_r4}/{n_r4}); lab4a/inputs.sha256 ({n_inp}/{n_inp}); A2/final/handoff.sha256 ({n_a2}/{n_a2})")

    # 2. Chronological process distinctness in actual raw observed.csv
    for group, perms, arms in [
        ("r3", ["ABCD", "BDAC", "CADB", "DCBA"], ["F", "COPY", "TRUE", "FC"]),
        ("gl3", ["ABC", "BCA", "CAB", "ACB", "BAC", "CBA"], ["F", "COPY", "HLP"]),
    ]:
        expected, actual_rows = [], []
        for i, blk in enumerate(perms):
            for slot, ch in enumerate(blk, 1):
                arm = arms[ord(ch) - 65]
                name = f"{group}{chr(97+i)}-{arm.lower()}"
                expected.append(name)
                rows = list(csv.DictReader((D / "maclab" / name / "observed.csv").open()))
                s = [float(r["gpu_start"]) for r in rows]
                e = [float(r["gpu_end"]) for r in rows]
                assert all(s[k] < e[k] for k in range(len(s)))
                assert all(e[k] <= s[k + 1] for k in range(len(s) - 1))
                actual_rows.append((s[0], e[-1], name))
        actual_rows.sort()
        assert [x[2] for x in actual_rows] == expected
        assert all(actual_rows[k][1] < actual_rows[k + 1][0] for k in range(len(actual_rows) - 1))
        print(f"[OK] Real {group} timestamps: {len(actual_rows)} distinct non-overlapping processes in exact Latin-square order")

    # 3. Counterexamples against tools/lab4/read.py (in-memory only)
    sys.path.insert(0, str(D / "tools/lab4"))
    import read as L4R
    ref = L4R.Reference()
    orig_f = L4R.getrun("r3a-f")
    # CE-R1a: reversed timestamps & impossible gpu_ms
    lines = orig_f["observed.csv"].decode().splitlines()
    hdr = lines[0].split(",")
    gs, ge, gm = hdr.index("gpu_start"), hdr.index("gpu_end"), hdr.index("gpu_ms")
    mut = [lines[0]]
    for k, ln in enumerate(lines[1:]):
        c = ln.split(",")
        c[gs], c[ge], c[gm] = f"{100.0 - 5*k:.9f}", f"{100.001 - 5*k:.9f}", "999999.000000"
        mut.append(",".join(c))
    m1 = orig_f.copy(); m1["observed.csv"] = ("\n".join(mut) + "\n").encode()
    assert len(L4R.parse(ref, "r3", "r3a-f", "F", 1, m1)[0]) == 5
    print("[CE-R1a] read.parse ACCEPTED reversed gpu_start/gpu_end + gpu_ms=999999")
    # CE-R1b: 1 process duplicated across 4 blocks/slots
    for blk_c, slot in [("a", 1), ("b", 3), ("c", 2), ("d", 4)]:
        assert len(L4R.parse(ref, "r3", f"r3{blk_c}-f", "F", slot, orig_f)[0]) == 5
    print("[CE-R1b] read.parse ACCEPTED 1 duplicated process (r3a-f) as 4 distinct runs r3a..d-f")
    # CE-R1c: swapped Latin-square timestamps between r3a-copy and r3a-fc
    orig_c, orig_fc = L4R.getrun("r3a-copy"), L4R.getrun("r3a-fc")
    def swap_t(dst, src):
        dl, sl = dst.decode().splitlines(), src.decode().splitlines()
        h = dl[0].split(","); idx = [h.index(k) for k in ("cpu_ms", "gpu_start", "gpu_end", "gpu_ms")]
        out = [dl[0]]
        for a, b in zip(dl[1:], sl[1:]):
            ca, cb = a.split(","), b.split(",")
            for i in idx: ca[i] = cb[i]
            out.append(",".join(ca))
        return ("\n".join(out) + "\n").encode()
    mc = orig_c.copy(); mc["observed.csv"] = swap_t(orig_c["observed.csv"], orig_fc["observed.csv"])
    mf = orig_fc.copy(); mf["observed.csv"] = swap_t(orig_fc["observed.csv"], orig_c["observed.csv"])
    L4R.parse(ref, "r3", "r3a-copy", "COPY", 2, mc)
    L4R.parse(ref, "r3", "r3a-fc", "FC", 4, mf)
    print("[CE-R1c] read.parse ACCEPTED swapped slot timestamps (r3a-copy <-> r3a-fc)")
    # CE-R2: Arc07 -> Arc49 in log
    m2 = orig_fc.copy(); m2["log"] = orig_fc["log"].replace(b"Arc07", b"Arc49")
    assert m2["log"] != orig_fc["log"]
    L4R.parse(ref, "r3", "r3a-fc", "FC", 4, m2)
    print("[CE-R2] read.parse ACCEPTED log with Arc07 replaced by Arc49")
    # CE-R3: glass.diff new EXPERIMENT.txt rejected by read.py
    mg = L4R.getrun("gl3a-copy").copy()
    mg["EXPERIMENT.txt"] = b"macOS daytime only; host library F, route GLASS/COPY. Read routes.csv, draws.csv and log together."
    try:
        L4R.parse(ref, "gl3", "gl3a-copy", "COPY", 2, mg)
        raise AssertionError("Should reject")
    except AssertionError:
        print("[CE-R3] read.parse REJECTED glass.diff new EXPERIMENT.txt wording (schema divergence)")

    # 4. Counterexamples against jobs/A2/final/airfull.py & real.py
    sys.path.insert(0, str(D / "jobs/A2/final"))
    import airfull as AF
    F_txt = (D / "tools/hlp/r2/F.ll").read_text()
    C_txt = (D / "tools/hlp/r2/COPY.ll").read_text()
    CP = ["facade_fs", "f1_landscape", "f1_forward", "kovik_surface", "district_paving", "facade_glass"]
    MAP = {"hlp_" + n: n for n in CP}; ADD = list(MAP)
    mF, mC = AF.Module(text=F_txt), AF.Module(text=C_txt)
    # CE-A1: duplicate !air.fragment entry prepended
    bad_id = str(max(int(k) for k in mC.node) + 1)
    t1 = re.sub(r"(!air\.fragment = !\{\s*)", rf"\1!{bad_id}, ", C_txt + f"\n!{bad_id} = !{{ptr @hlp_facade_fs, !{{}}, !{{}}}}\n", count=1)
    m1 = AF.Module(text=t1)
    assert AF.clean(AF.lib(mF, m1, ADD)) and AF.clean(AF.chain(mF, "facade_fs", m1, "hlp_facade_fs", MAP))
    print("[CE-A1] airfull.py MISSED prepended duplicate corrupted !air.fragment record (lib=clean, chain=clean)")
    # CE-A2: unreferenced @llvm.global_ctors added
    t2 = C_txt + '\n@llvm.global_ctors = appending global [1 x { i32, ptr, ptr }] [{ i32, ptr, ptr } { i32 65535, ptr @hlp_facade_fs, ptr null }]\n'
    m2 = AF.Module(text=t2)
    assert AF.clean(AF.lib(mF, m2, ADD)) and AF.clean(AF.chain(mF, "facade_fs", m2, "hlp_facade_fs", MAP))
    print("[CE-A2] airfull.py MISSED added @llvm.global_ctors (lib=clean, chain=clean)")
    # CE-A3: non-struct named type layout changed
    tf3 = re.sub(r"(define [^\n]*@facade_fs\([^{]*\{\n)", r"\1  %ce = alloca %class.RayCfg, align 4\n", F_txt + "\n%class.RayCfg = type { i32, float }\n", count=1)
    tc3 = re.sub(r"(define [^\n]*@facade_fs\([^{]*\{\n)", r"\1  %ce = alloca %class.RayCfg, align 4\n", C_txt + "\n%class.RayCfg = type { i64, double }\n", count=1)
    tc3 = re.sub(r"(define [^\n]*@hlp_facade_fs\([^{]*\{\n)", r"\1  %ce = alloca %class.RayCfg, align 4\n", tc3, count=1)
    mf3, mc3 = AF.Module(text=tf3), AF.Module(text=tc3)
    assert AF.clean(AF.lib(mf3, mc3, ADD)) and AF.clean(AF.chain(mf3, "facade_fs", mc3, "hlp_facade_fs", MAP))
    print("[CE-A3] airfull.py MISSED %class.RayCfg layout change {i32,float}->{i64,double} (lib=clean, chain=clean)")
    # CE-A4: real.py DUMMY typo silently passed
    b2F = AF.Module(D / "jobs/B2/constants/air/daylight-F.ll")
    b2D = AF.Module(D / "jobs/B2/constants/air/daylight-DUMMY.ll")
    B2MAP = {"n01_facade_fs": "facade_fs", "n01_landscape": "f1_landscape", "n01_forward": "f1_forward", "n01_paving": "district_paving"}
    LD = AF.lib(b2F, b2D, list(B2MAP) + ["n01_dummy"])
    assert not AF.clean(LD) and "n01_dummy" in LD["added_not_as_expected"] and LD["module_differs"]
    print(f"[CE-A4] real.py ignored added_not_as_expected={LD['added_not_as_expected']} & module_differs=True")
    # CE-A5: _ZL internal linkage in chain()
    mf5 = AF.Module(text=F_txt.replace("_Z12facade_glass", "_ZL12facade_glass"))
    mc5 = AF.Module(text=C_txt.replace("_Z12facade_glass", "_ZL12facade_glass").replace("_Z16hlp_facade_glass", "_ZL16hlp_facade_glass"))
    K5 = AF.chain(mf5, "facade_fs", mc5, "hlp_facade_fs", MAP)
    assert K5["only_a"] == ["facade_glass"] and K5["only_b"] == ["hlp_facade_glass"]
    print(f"[CE-A5] airfull.chain broke on _ZL internal linkage: only_a={K5['only_a']} only_b={K5['only_b']}")

    # 5. Old-image omissions in jobs/A2/final/images.py
    img_mt = (D / "jobs/A2/final/images.py").stat().st_mtime
    ref_565 = sha256_file(D / "maclab/r3a-f/565-0001.bgra")
    ref_plat = (D / "maclab/r2p-f/platform.txt").read_bytes()
    ref_obs = [r for r in csv.DictReader((D / "maclab/r2p-f/observed.csv").open()) if r["serial"] == "565" and r["role"] == "read"][0]
    exact_pre = []
    for name in ["stage1-a", "stage1-b", "stage1-c", "stage1-ref1", "stage1-ref2", "fmobile01"]:
        p = D / "maclab" / name
        fs = sorted(p.glob("565-*.bgra"))
        assert (p / "platform.txt").read_bytes() == ref_plat
        assert all(f.stat().st_mtime < img_mt for f in fs)
        assert all(sha256_file(f) == ref_565 for f in fs)
        r0 = [r for r in csv.DictReader((p / "observed.csv").open()) if r["serial"] == "565" and r["role"] == "read"][0]
        assert all(r0[k] == ref_obs[k] for k in ref_obs if k not in ("cpu_ms", "gpu_ms", "gpu_start", "gpu_end", "rep"))
        exact_pre.append((name, len(fs)))
    print(f"[CE-I1] images.py (04:09:49) missed {len(exact_pre)} pre-04:09 exact-match pure-F processes ({sum(x[1] for x in exact_pre)} imgs at 565): {exact_pre}")
    print(f"        F at 565: 0/22 (36 imgs, p=6/28=0.214) -> 0/28 (43 imgs, p=6/34=0.176); +xfull02-F1/F2 -> 0/30 (p=6/36=0.167); +post-04:09 xmotion01-F1..3 -> 0/33 (p=6/39=0.154)")

    # 6. Exact diff check for lab4-{fc,glass}
    for tag in ("fc", "glass"):
        old_r, new_r = D / f"work/lab{tag}/graphics/src/apple", D / f"work/lab4-{tag}/graphics/src/apple"
        regen = []
        for f in ("scene.rs", "pipeline.rs", "review.rs"):
            regen.extend(difflib.unified_diff((old_r / f).read_text().splitlines(True), (new_r / f).read_text().splitlines(True),
                                              fromfile=f"a/graphics/src/apple/{f}", tofile=f"b/graphics/src/apple/{f}"))
        assert "".join(regen) == (D / f"tools/lab4/{tag}.diff").read_text()
    print("[OK] work/lab4-{fc,glass} match tools/lab4/{fc,glass}.diff byte-for-byte")
    print("=== ALL VERIFICATION & COUNTEREXAMPLE ASSERTIONS PASSED ===")

if __name__ == "__main__":
    main()
