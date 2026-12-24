"""R6 offline controls. Use one real check, its source, an apply demo and a GP plane."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import mkdtemp

from crossread import compare
from frozen_inputs import Archive, D, parse, sha
import grade_pin as grade
from gi_protocol import family
import proof
from verify import check, digest


def blocked(label, reason, fn):
    try:
        fn()
    except ValueError as e:
        check(reason in str(e), label + " missed target: " + str(e))
        print("BLOCK", label, reason)
        return
    raise AssertionError("accepted " + label)


def run(tmp):
    a = Archive("R5")
    check(grade.verified(grade.LOCAL) == a.raw("M1/grade.py"), "bad local grade")
    blocked("superseded copy", "not the frozen", lambda:grade.load(a.root / "M5/grade.py"))
    for name in ("local", "peer"):
        path = tmp / name
        path.write_bytes(grade.LOCAL.read_bytes() + b"\n")
        blocked("equal drift " + name, "not the frozen", lambda:grade.load(path))
    check((tmp/"local").read_bytes() == (tmp/"peer").read_bytes(), "wrong drift fixture")
    base = "M1/evidence/regrade-082913/"
    r = a.read(base + "adm220-F.json")
    slots = Archive("R4").read("M1/evidence/pkg220-F.json")["cand_sha256"]
    raw = a.raw(base + "read220-F.json")
    def admission(obj, source=raw):
        return proof.classify(obj, slots, True, "F", source)
    check(admission(r)["source_check"] == "first_pass_bytes", "positive first pass failed")
    for name, value in (("float",5.0),("bool",True),("digits","5"),("other",4)):
        blocked("schema " + name, "不是 R5", lambda:admission(dict(r, schema=value)))
    for name, value in (("null",None),("number",[7]),("object",{}),("string","one")):
        blocked("blind " + name, "blind 不是字符串列表", lambda:admission(dict(r, blind=value)))
    absent = dict(r)
    del absent["blind"]
    blocked("blind absent", "blind 不是字符串列表", lambda:admission(absent))
    blocked("blind empty", "empty blind", lambda:admission(dict(r,blind=[])))
    for value in ('{"schema":5.0,"schema":5}', '{"frozen":{"night":1,"night":1}}'):
        blocked("duplicate key", "duplicate JSON key", lambda:parse(value))
    for msg in ('null','[]','{"added":[],"added":[],"changed":[],"removed":[]}'):
        obj = deepcopy(r)
        next(f for f in obj["findings"] if f["cat"]=="形状")["msg"] = msg
        blocked("shape " + msg, "不是合格 JSON", lambda:admission(obj))
    for cat in ("形状","链"):
        row = dict(next(f for f in r["findings"] if f["cat"]==cat),lib="unknown",where="unknown")
        blocked("extra " + cat, cat+" 记录不是", lambda:admission(dict(r,findings=r["findings"]+[row])))
    ff = r["frozen_from"]
    def freeze(**kw):
        return dict(r, frozen_from=dict(ff, **kw))
    blocked("unknown freeze", "frozen_from 缺失", lambda:admission(freeze(kind="retro")))
    blocked("wrong producer", "不是 apply219 R5", lambda:admission(freeze(kind="apply")))
    blocked("mixed producer", "unexpected readback", lambda:admission(freeze(tool="apply219 R5")))
    blocked("absent freeze", "wrong readback source", lambda:admission(r,None))
    blocked("wrong frozen bytes", "wrong readback source", lambda:admission(r,raw+b" "))
    swapped = a.raw(base+"read221-F2.json")
    blocked("rehash wrong arm", "not the same first-pass", lambda:admission(freeze(sha256=sha(swapped)),swapped))
    late = freeze(tool="apply219 R5", kind="apply")
    check(grade.load(grade.LOCAL).receipt_grade(late)[0]=="准入" and grade.receipt_grade(late)[0]=="受限准入", "late claim must reach outer guard")
    blocked("self-declared prior signature", "no pre-package", lambda:admission(late))
    demo = a.read("M1/evidence/demo-split.json")
    check(proof.entry(demo) == "apply", "valid example")
    blocked("apply in check slot", "cannot stand in", lambda:proof.classify(demo,demo["cand_sha256"],arm="FS"))
    blocked("apply plus cand_dir", "mixed apply/check", lambda:proof.entry(dict(demo,cand_dir="x")))
    blocked("apply no write", "incomplete apply", lambda:proof.entry(dict(demo,written=False)))
    blocked("check missing directory", "mixed check/apply", lambda:admission(dict(r,cand_dir="")))
    for k in sorted(proof.APPLY_ONLY):
        blocked("check plus " + k, "mixed check/apply", lambda:admission(dict(r,**{k:demo[k]})))
    a1 = D / "baseline/A1"
    actual = {k:digest(a1/(k+".metal")) for k in grade.LIBS}
    check(actual == proof.named(family()[2]["A"]) and actual["night"] == grade.A1_NIGHT
          and actual["hardware"] == grade.A1_HARDWARE, "A1 byte mismatch")
    print("A1", actual)
    plane = a.read("M5/evidence/receipts/GI-A-E.json")
    expected = proof.named(family()[0]["A-E"])
    view = proof.classify(plane, expected)
    check(view["source_check"] == "reconstructed_map" and not view["external_seal_verified"],
          "map promoted")
    blocked("map hash", "wrong readback map digest", lambda:proof.classify(
        dict(plane,frozen_from=dict(plane["frozen_from"],sha256="0"*64)),expected))
    blocked("unsupported night policy","不在 chain",lambda:admission(dict(r,night_policy="auto")))
    for package in (False,True):
        blocked("fake A1 night package=" + str(package),"night 指纹不是 A1",lambda:proof.classify(
            dict(plane,night_policy="a1",package=package),expected,package))
    mixed = dict(expected, night=actual["night"])
    obj = dict(plane,night_policy="a1",package=True,cand_sha256=mixed,frozen=mixed,
               frozen_from=dict(plane["frozen_from"],sha256=proof.slot_digest(mixed)))
    v = proof.classify(obj,mixed,True)
    check(v["static_grade"]=="受限准入" and v["scope"]=="PER_SLOT_FALLBACK"
          and not v["release_approved"] and any("混源" in x for x in v["reasons"]), "mixed A1 elevated")
    # No actual historical byte may be replaced, even by a passing check with identical slots.
    (tmp/"GI-A-E.json").write_text(json.dumps(dict(plane,cand_dir="late")))
    blocked("late check", "historical receipt substitution", lambda:proof.archived(tmp,"GI-A-E",expected))
    from crossread import OLD
    peer = dict(final=grade.FINAL, old=OLD, rows=[])
    row = dict(root="a", file="b", sha256="c", tool="d", m5="诊断", why=[], **{"class":"诊断观测"})
    blocked("missing peer", "missing peer", lambda:compare([row],peer))
    peer["rows"] = [dict(row, final="准入", final_why="")]
    blocked("peer promotion", "peer disagreement", lambda:compare([row],peer))
    peer["rows"] *= 2
    blocked("peer duplicate", "duplicate JSON key", lambda:compare([row],peer))
    print("OK R6 pinned grade, real A1, provenance, entry and historical scope")


if __name__ == "__main__":
    tmp = Path(__file__).resolve().parent / "tmp"
    tmp.mkdir(exist_ok=True)
    run(Path(mkdtemp(dir=tmp, prefix="r6-")))
