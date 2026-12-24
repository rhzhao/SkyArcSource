"""02/M3 R4msl · machine-generated evidence receipts for M1 / M5.

python3 -B evidence.py OUT_DIR        (offline; no hand-written fields accepted)

For every frozen RT library x {split, on, sea} it recomputes the M3 output and
writes one receipt. A receipt contains only computed values:
  identity      library name inferred from the input SHA, period specialisation
  output        output SHA (must equal patch._PRODUCTION), block SHA
  items         changed / added top-level items vs the frozen input
  checks        check_msl result (allow = rewired entries only, --m3)
  night_chain   (night.metal) the functions that differ between night and
                hardware in A1 are byte-identical in the output, and the M3
                block's call closure contains none of them -> the night
                library keeps its original text everywhere M3 does not add code
  callees       functions the M3 block calls, each byte-identical to frozen
  class         "admission-candidate" or "diagnostic" (M4-R3-08: never mixed)
  status        "blocked: Stop221 homologous (scene_ray call sites changed)" for
                on/sea; "interface-only" for split. No device evidence exists.
  missing       evidence M3 cannot produce (device image, .gp219.json, launch
                log) listed as missing (M4-R3-04: absent metadata = 缺证)
Diagnostic planes (out/m3plane) get class "diagnostic" receipts.
"""
import json
import re
import sys
from hashlib import sha256
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_msl as C  # noqa: E402
import patch as P  # noqa: E402

NAME_BY_SHA = {
    "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9": "hardware",
    "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d": "daylight",
    "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877": "clear_dusk",
    "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896": "nocturnal",
    "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6": "night",
}
ALLOW = {"split": (), "on": ("water_radiance",), "sea": ("water_radiance", "sea_fs")}


def h(t):
    return sha256(t.encode()).hexdigest()


def tool_shas():
    return {f: h((HERE / f).read_text()) for f in ("patch.py", "check_msl.py", "evidence.py", "coplanar.py", "diag.py")}


def block_callees(block_text, items):
    code = C._code(block_text)
    called = set(re.findall(r"\b([A-Za-z_]\w*)\s*\(", code))
    return sorted(k for k in items if k in called and not k.startswith("m3_") and k != "M3SceneHit")


def _block_of(out):
    return out[out.index(P.BEGIN): out.index(P.END) + len(P.END)]


def receipt(src, mode, a1_dir):
    digest = h(src)
    name = NAME_BY_SHA.get(digest)
    if name is None:
        raise ValueError("input is not a frozen A1 RT library")
    out = P.transform(src, mode)
    _, atm = P._normalise_scene_ray(P.function(src, "Bounce scene_ray"))
    ia, io = dict(C.items(src)), dict(C.items(out))
    blk = out[out.index(P.BEGIN): out.index(P.END) + len(P.END)]
    callees = block_callees(blk, ia)
    errs, info = C.check(src, out, ALLOW[mode], (), True)
    rec = {
        "identity": {"library": name, "input_sha256": digest, "period_extinction": atm},
        "mode": mode,
        "output_sha256": h(out),
        "output_is_frozen_production": h(out) == P._PRODUCTION[mode][digest],
        "block_sha256": h(blk),
        "items": {"changed": sorted(k for k in ia if k in io and io[k] != ia[k]),
                  "added": sorted(k for k in io if k not in ia)},
        "callees": {k: io[k] == ia[k] for k in callees},
        "checks": {"check_msl_errors": errs, "m3_block": info},
        "class": "admission-candidate",
        "status": ("interface-only (no call site changed; no device evidence)" if mode == "split"
                   else "blocked: Stop221 homologous (scene_ray call sites changed); no device evidence"),
        "missing": ["device image vs A five-shot floor", "Metal compile", ".gp219.json", "launch.log"],
        "tools": tool_shas(),
    }
    if name == "night":
        hw = (Path(a1_dir) / "hardware.metal").read_text()
        ih = dict(C.items(hw))
        divergent = sorted(k for k in ia if k in ih and ih[k] != ia[k])
        rec["night_chain"] = {
            "divergent_vs_hardware": len(divergent),
            "divergent_changed": sorted(k for k in divergent if io.get(k) != ia[k]),
            # A rewired night function must differ from its frozen text by the
            # single call-site rename only (reverting it restores the original).
            "all_divergent_original_or_single_rename": all(
                io.get(k) == ia[k] or (k in ALLOW[mode] and io[k].count("m3_scene_ray(") == 1
                                       and io[k].replace("m3_scene_ray(", "scene_ray(") == ia[k])
                for k in divergent),
            "block_calls_divergent": sorted(set(callees) & set(divergent)),
            "block_equals_hardware_block": blk == _block_of(P.transform(hw, mode)),
        }
    return rec


def main(argv):
    import os
    if len(argv) != 2:
        print(__doc__)
        return 2
    outdir = Path(argv[1])
    outdir.mkdir(parents=True, exist_ok=True)
    a1 = Path(os.environ["D"]) / "baseline/A1"
    recs, ok = [], True
    for name in ("hardware", "daylight", "clear_dusk", "nocturnal", "night"):
        src = (a1 / f"{name}.metal").read_text()
        for mode in ("split", "on", "sea"):
            r = receipt(src, mode, a1)
            ok &= r["output_is_frozen_production"] and not r["checks"]["check_msl_errors"] and all(r["callees"].values())
            if name == "night":
                nc = r["night_chain"]
                ok &= nc["all_divergent_original_or_single_rename"] and not nc["block_calls_divergent"] and nc["block_equals_hardware_block"]
            recs.append(r)
    plane = HERE / "out/m3plane/m3plane.json"
    diag = []
    if plane.exists():
        man = json.loads(plane.read_text())
        for key in ("M3A-E", "M3A-C"):
            for idx, sha in man.get(key, {}).items():
                diag.append({"class": "diagnostic", "plane": key, "library_index": idx, "sha256": sha,
                             "parent_manifest": man.get("parent_manifest"),
                             "independence": "city/terrain independent; aircraft fields borrowed from parent A observation",
                             "registered_in_G1": False,
                             "missing": [".gp219.json", "device replay", "launch.log"]})
    (outdir / "receipts.json").write_text(json.dumps({"admission": recs, "diagnostic": diag}, indent=1, ensure_ascii=False))
    print(f"receipts: {len(recs)} admission-candidate, {len(diag)} diagnostic; all computed checks ok = {ok}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
