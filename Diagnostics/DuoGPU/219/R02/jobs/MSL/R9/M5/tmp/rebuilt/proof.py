"""Scope a static M1 check to five known slots. Historical evidence cannot be issued here."""
import json
from grade_pin import LIBS, receipt_grade
from frozen_inputs import Archive, parse, sha
from verify import check

APPLY_ONLY = {"patch", "patch_sha256", "out_sha256", "written"}


def named(row):
    return {name:row[str(i)] for i,name in enumerate(LIBS,1)}


def slot_digest(expected):
    # R5 static_receipts.py wrote this exact five-slot JSON using verify.save.
    ordered = {name:expected[name] for name in LIBS}
    return sha((json.dumps(ordered, indent=2) + "\n").encode())


def entry(r):
    ff = r["frozen_from"]
    check(set(ff) == {"kind", "sha256", "tool"}, "unexpected freeze metadata")
    check(r["blind"] and all(s.strip() for s in r["blind"]), "empty blind disclosure")
    if r["tool"] == "apply219 R5":
        check(APPLY_ONLY <= r.keys() and "cand_dir" not in r, "mixed apply/check fields")
        check(type(r["patch"]) is str and r["patch"].strip() and r["written"] is True
              and r["out_sha256"] == r["cand_sha256"] and ff["kind"] == "apply"
              and r["patch_sha256"] == ff["sha256"], "incomplete apply output")
        return "apply"
    check(not APPLY_ONLY.intersection(r) and type(r.get("cand_dir")) is str
          and r["cand_dir"].strip(), "mixed check/apply fields or missing cand_dir")
    return "check"


def readback(r, expected, source):
    ff = r["frozen_from"]
    check(ff["kind"] == "readback", "no pre-package record for historical use")
    if ff["tool"] is None:
        check(ff["sha256"] == slot_digest(expected), "wrong readback map digest")
        if source is not None:
            check(sha(source) == ff["sha256"], "wrong readback map bytes")
        return "reconstructed_map"
    check(ff["tool"] == "msl219 R5", "unexpected readback producer")
    check(source is not None and sha(source) == ff["sha256"], "missing or wrong readback source")
    original = parse(source)
    # This is a first pass without a freeze, not another admissible receipt.
    first = dict(r, frozen_from=None, frozen=None, package=False)
    if r.get("tool_build") in ("R7","R8"):
        # The original digest above still binds at. Two check invocations have different clocks.
        check(type(first.pop("at",None)) is str and type(original) is dict
              and type(original.pop("at",None)) is str, "malformed check metadata")
    check(json.dumps(original, sort_keys=True) == json.dumps(first, sort_keys=True),
          "readback is not the same first-pass check")
    return "first_pass_bytes"


def classify(r, expected, formal=False, arm=None, source=None):
    level,why=receipt_grade(r)
    check(level!="无效","M1 grade: "+str(why))
    check(entry(r) == "check", "apply output cannot stand in for check")
    check(expected is not None and expected==r["cand_sha256"],"M1 five-slot SHA mismatch")
    check((r["mode"]=="split")== (arm in ("GS","FS")),"arm and split mode mismatch")
    if formal:
        check(level in ("准入","受限准入"),"diagnostic cannot supply production source")
    provenance = readback(r, expected, source)
    fallback=r["night_policy"]=="a1"
    if fallback:
        from gi_protocol import family
        check(expected["night"]==family()[2]["A"]["5"],"night fallback is not A1")
    scope="FORMAL_STATIC_ONLY" if formal else "DIAGNOSTIC_ONLY"
    return dict(static_grade=level,reasons=why,scope="PER_SLOT_FALLBACK" if fallback else scope,
                evidence_class="诊断观测" if level=="诊断" else "同版资料",
                night_policy=r["night_policy"],night_manual_review="UNVERIFIED",
                fallback_slots=["night"] if fallback else [],source_check=provenance,
                frozen_from=r["frozen_from"],external_seal_verified=False,
                warnings=sum(v["level"]=="WARN" for v in r["findings"]),
                ray_allow=r["allow_ray_kernel"],release_approved=False,package_approved=False)


def receipt(path, expected, formal=False, arm=None, source=None, pinned=None):
    check(path.is_file() and not path.is_symlink(),"missing M1 receipt")
    raw = path.read_bytes()
    if pinned is not None:
        check(sha(raw) == pinned, "historical receipt substitution")
    result=classify(parse(raw), expected, formal, arm, source)
    check(path.read_bytes()==raw,"M1 changed while reading")
    return dict(result,sha256=sha(raw),slots=expected)


def archived(folder, key, expected, formal=False):
    name = key + ".json"
    pin = Archive("R5").files["M5/evidence/receipts/" + name]
    return receipt(folder / name, expected, formal, pinned=pin)


def planes(folder,variant,table):
    return {key:archived(folder,variant+"-"+key,named(row)) for key,row in table.items()}
