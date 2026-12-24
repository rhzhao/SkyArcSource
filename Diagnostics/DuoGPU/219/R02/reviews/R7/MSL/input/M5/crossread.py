"""Compare two reads of one implementation and a separate field audit. No package authority."""
import argparse
from collections import Counter
from pathlib import Path
import re

import grade_pin as grade
import proof
import field_review
from frozen_inputs import Archive, PINS, parse, sha
from gi_protocol import family
from verify import check, save, unique

OLD = "7786c394da29c247a41b5b38ef890d5e214bdcce3f0fce4205e00c1a9b17c648"
PEER_SHA = "48feee734c0d62f1d613c07c750f12c4463cc334388b36ed87efb7b95edfa435"
PEER = Path(__file__).resolve().parent / "evidence/peer/reread.json"


def names(archive):
    return sorted(n for n in archive.files if
                  re.fullmatch(r"M1/evidence/(?:regrade-\d+/)?[^/]+\.json", n)
                  or re.fullmatch(r"M5/evidence/receipts/(?:GI|GC3)-[^/]+\.json", n))


def observe(name, r, archives, level):
    """Any undiagnosed mismatch is a hard error. Never recover an old grade from new material."""
    if level == "无效":
        return "不可达", "unusable"
    a = archives["R5"]
    p = Path(name)
    if proof.entry(r) == "apply":
        check(name == "M1/evidence/demo-split.json" and not r["package"]
              and r["patch_sha256"] == sha(a.raw("M1/template_patch.py")), "unexpected apply receipt")
        return "诊断观测", "example_only"
    source = None
    if name.startswith("M5/"):
        variant, arm = p.stem.split("-", 1)
        raw, _, prod = family(variant=variant)
        formal = arm == "formal"
        slots = proof.named(prod[variant] if formal else raw[arm])
    else:
        prefix, build, arm = re.fullmatch(r"(adm|diag|plane)(220|221)-(.+)", p.stem).groups()
        formal = prefix == "adm"
        stem = "read" + ("-plane" if prefix == "plane" else "")
        source = a.raw(str(p.with_name(stem + build + "-" + arm + ".json")))
        if prefix == "plane":
            variant = {"220":"GI","221":"GC3"}[build]
            slots = proof.named(family(variant=variant)[0][arm])
        else:
            # R4 inventory provides slot identities only. Never import its grade.
            slots = archives["R4"].read("M1/evidence/pkg" + build + "-" + arm + ".json")["cand_sha256"]
    view = proof.classify(r, slots, formal, arm, source)
    check(r["package"] is formal and level == ("受限准入" if formal else "诊断"), "unexpected role")
    return view["evidence_class"], view["source_check"]


def compare(rows, peer):
    check(peer["final"] == grade.FINAL and peer["old"] == OLD, "peer grade identity mismatch")
    other = unique(((r["root"], r["file"]), r) for r in peer["rows"])
    for row in rows:
        key = (row["root"], row["file"])
        check(key in other, "missing peer row " + str(key))
        m1 = other.pop(key)
        check(all(m1[k] == row[k] for k in ("sha256", "tool", "class"))
              and row["m5"] == m1["final"] and "；".join(row["why"])[:160] == m1["final_why"],
              "peer disagreement " + str(key))
        row.update(m1=m1["final"], old_m1_record=m1["old"], changed=m1["old"] != row["m5"])
    check(not other, "unexpected peer row")


def read_both(peer_file, peer_grade=None):
    archives = {k:Archive(k) for k in PINS}
    a = archives["R5"]
    check(a.raw("M1/grade.py") == grade.verified(grade.LOCAL), "M1 final mismatch")
    check(a.files["M5/grade.py"] == OLD, "historical grade identity mismatch")
    if peer_grade is not None:
        grade.verified(peer_grade)
    reference = grade.load(a.root / "M1/grade.py")
    docs=unique(((r["revision"],r["path"],r["sha256"]),r["assessment"])
                for r in field_review.document_audit())
    rows = []
    for rev, archive in archives.items():
        for name in names(archive):
            raw = archive.raw(name)
            r = parse(raw)
            result = grade.receipt_grade(r)
            check(result == reference.receipt_grade(archive.read(name)), "different reference result")
            level, why = result
            audited = docs.pop((rev,name,sha(raw)))
            check(audited == level, "field review differs " + name)
            check(rev != "R4" or level == "无效", "stale R4 receipt")
            cls, binding = observe(name, r, archives, level)
            folder = archive.root / name.split("/")[0] / "evidence"
            rows.append(dict(revision=rev, root=str(folder), file=name.split("/",2)[2],
                             sha256=sha(raw), tool=r["tool"], m5=level, why=why, field_review=audited,
                             source_check=binding, **{"class":cls}))
    check(not docs, "unmatched field review")
    check(Counter(r["revision"] for r in rows) == {"R4":48,"R5":132}, "receipt count mismatch")
    # The peer file is comparison data only, never an executable or a list of paths to open.
    peer = peer_file.read_bytes()
    check(sha(peer) == PEER_SHA, "unrecognized M1 readout")
    compare(rows, parse(peer))
    old = a.read("M5/evidence/crossread.json")
    check(old["checker_sha256"] == OLD and len(old["records"]) == 78, "wrong prior record")
    # Join the previously published subset separately. Never follow old live/relative paths.
    prior = {}
    for item in old["records"]:
        path = item["path"]
        if item["old"]:
            key = ("R4", str(Path(path).relative_to(archives["R4"].root)))
        elif path.startswith("../M1/"):
            key = ("R5", path[3:])
        else:
            key = ("R5", "M5/" + path)
        check(key not in prior and item["m1"] == item["m5"], "ambiguous prior grade")
        prior[key] = item
    for row in rows:
        key = row["revision"], Path(row["root"]).parent.name + "/evidence/" + row["file"]
        if key in prior:
            item = prior.pop(key)
            check(item["sha256"] == row["sha256"] and item["m5"][0] == row["old_m1_record"],
                  "prior M5 claim not traceable")
            row["old_m5_record"] = item["m5"][0]
    check(not prior, "missing prior rows")
    for row in rows:
        row["old_source"]="M5_R5_and_M1" if "old_m5_record" in row else "M1_only"
    sources=Counter(row["old_source"] for row in rows)
    check(sources=={"M5_R5_and_M1":78,"M1_only":102}, "old provenance mismatch")
    grade.verified(grade.LOCAL)
    return dict(scope="同版资料·双端读一致", old_sources=dict(sources),
                field_totals=dict(Counter(r["field_review"] for r in rows)), final=grade.FINAL, prior=OLD, peer_sha256=PEER_SHA, manifests=PINS,
                totals=dict(Counter(r["m5"] for r in rows)),
                classes=dict(Counter(r["class"] for r in rows)), external_seals_verified=0,
                distinct_bytes=len({r["sha256"] for r in rows}),
                provenance=dict(Counter(r["source_check"] for r in rows)),
                previous_subset=dict(Counter(r["old_m5_record"] for r in rows if "old_m5_record" in r)),
                changes_by_source={s:sum(r["changed"] for r in rows if r["old_source"]==s) for s in sources}, rows=rows,
                package_approved=False, release_approved=False)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--peer", type=Path, default=PEER)
    p.add_argument("--peer-grade", type=Path, help="also verify installed peer bytes, never execute them")
    args = p.parse_args()
    report = read_both(args.peer, args.peer_grade)
    save(args.out, report)
    print({k:v for k,v in report.items() if k != "rows"})
