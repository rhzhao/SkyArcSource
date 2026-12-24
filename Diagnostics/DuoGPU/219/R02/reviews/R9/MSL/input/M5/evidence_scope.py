"""Index only frozen offline evidence. No device export, picture replay or old scoring tools."""
import argparse
from collections import Counter
import csv
import text_index
from pathlib import Path

from frozen_inputs import Archive, D, parse, sha
from grade_pin import FINAL, LIBS, A1_HARDWARE, A1_NIGHT
from verify import check, save, unique

F1_MANIFEST = "1e8a3cf9519290909d8979f5a62c510ba5c2a1ff54f20d80b7914b117ba691ad"
HERE = Path(__file__).resolve().parent


def frozen_f1():
    root = D / "reviews/R4/F1"
    raw = (root / "input.sha256").read_bytes()
    check(sha(raw) == F1_MANIFEST, "F1 manifest mismatch")
    pins = unique((n,h) for h,n in (s.split("  ",1) for s in raw.decode().splitlines()))
    def read(name):
        p = root / "input" / name
        raw = p.read_bytes()
        check(p.resolve() == p and sha(raw) == pins[name], "F1 frozen bytes mismatch")
        return raw
    gates = list(csv.DictReader(read("F1/evidence/m1/gates.csv").decode().splitlines()))
    check(len(gates)==24 and sum(int(x["failures"]) for x in gates)==13, "F1 prior gates changed")
    hardware, night = [(D/"baseline/A1"/(n+".metal")).read_bytes() for n in ("hardware","night")]
    check(sha(hardware)==A1_HARDWARE and sha(night)==A1_NIGHT, "A1 mismatch")
    def definition(src):
        marker = b"\nbool at_night(\n"
        check(src.count(marker)==1, "ambiguous at_night")
        i = src.index(marker)
        return src[i:src.index(b"\n}\n",i)+2]
    def relation(h,n):
        # Exact byte relation for these frozen texts only. No generated library and no semantic inference.
        a,b = definition(hardware), definition(night)
        check(h.count(a) == n.count(b) == 1, "not the A1 definitions")
        before = h.split(a)
        after = n.split(b)
        check(all(x.split(b"at_night(g)") == y.split(b"at_night()") for x,y in zip(before,after)),
              "unexplained night bytes")
        return h.count(b"at_night(g)")
    batch=text_index.incoming()
    r6=Archive("R6")
    rows=[]
    for g in gates:
        name, mode = g["family"], g["mode"]
        if mode == "off":
            continue
        folder = {"F":"F1", "page":"F1/page"}.get(name, "F1/jf1/"+name)
        patch = "F1/page_patch.py" if name=="page" else folder+"/patch.py"
        sources = {k:read(folder+"/"+mode+"/"+k+".metal") for k in LIBS}
        slots = {k:sha(v) for k,v in sources.items()}
        calls = relation(sources["hardware"],sources["night"])
        row = dict(family=name, mode=mode, old_failures=int(g["failures"]), slots=slots,
                   exact_A1_definition_and_call_delta=True, at_night_calls=calls,
                   patch_sha256=sha(read(patch)), external_seal_verified=False,
                   peer_entry="not_in_snapshot")
        if name != "page":
            prefix = "" if name == "F" else "jf1-" + name + "-"
            path = HERE/"evidence/peer"/("f1-entry-"+prefix+mode+".json")
            text_index.entries(row,path,root/"input"/folder/mode,root/"input"/patch,batch,r6)
        rows.append(row)
    check(not batch,"extra peer records")
    return dict(tools=text_index.TOOLS,manifest=F1_MANIFEST, original_gates=24, A1_calls=relation(hardware,night), rows=rows)


RUNS={"0":"02-GP-d0q1","1":"01-GP-d1q1"}


def report_path(key):
    check(key in {b+"-"+p for b in ("220","221") for p in RUNS}, "unknown build/period")
    build,period=key.split("-")
    return "M5/evidence/real/"+build+"-"+RUNS[period]+"/report.json"


def summarize():
    a = Archive("R5")
    root = "M5/evidence/"
    base = a.read(root+"regrade.json")
    coverage = a.read(root+"coverage.json")
    check(base["package_approved"] is False and base["release_approved"] is False, "unexpected signature")
    diagnostics, profiles = {}, []
    check(set(base["diagnostic"])=={"220-0","220-1","221-0","221-1"},"bad period coverage")
    for key,d in base["diagnostic"].items():
        path = report_path(key)
        raw = a.raw(path)
        report = parse(raw)
        check(sha(raw)==d["report_sha256"] and report["status"]==d["status"]
              and report["release_approved"] is False and report["package_approved"] is False,
              "incorrect report binding")
        frames=[]
        for serial,row in enumerate(report["timeline"],1):
            missing, proved = row["missing"], row["proved"]
            check(row["serial"]==serial and not set(missing).intersection(proved)
                  and {"independent_package_identity","committed_snapshot","primary_draw_hit",
                       "production_equivalence","all_lights_versions"} <= set(missing),
                  "unexpected archived frame claim")
            profile = dict(archived_proved=proved, archived_missing=missing,
                           R8_unverified=["visibility","actual_PSO_binding","external_consumption"],
                           R8_use="ARCHIVE_ONLY")
            if profile not in profiles:
                profiles.append(profile)
            frame = {k:row[k] for k in ("serial","shot","status","conflicts") if k in row}
            frames.append(dict(frame, profile=profiles.index(profile)))
        check(len(frames)==690 and Counter(x["status"] for x in frames)==d["states"],"timeline changed")
        check(sum("shot" in x for x in frames)==34,"capture denominator drift")
        diagnostics[key] = dict(path=path, frames=frames, frozen_summary=d,planned=34,
                                uncompared=34-d["compared"],whole_group_approved=False)
    rows = list(csv.DictReader(a.raw(root+"colors.csv").decode().splitlines()))
    check(len(rows)==400 and len({(r["build"],r["run"],r["shot"]) for r in rows})==400, "Nora keys")
    by_arm={}
    for r in rows:
        key = "/".join(r[k] for k in ("build","quality","period","arm"))
        item = by_arm.setdefault(key, dict(counts=Counter(),different_pixels=0,peak=0))
        item["counts"][r["status"]]+=1
        item["different_pixels"]+=int(r["pixels"] or 0)
        item["peak"]=max(item["peak"],int(r["peak"] or 0))
    return dict(source="R5 M5 frozen reports only", raw_replayed=False, profiles=profiles,
                diagnostics=diagnostics, colors_sha256=a.files[root+"colors.csv"], by_arm=by_arm,
                candidate_G={k:v["candidate_G"] for k,v in coverage.items()},
                strata={k:v["totals"] for k,v in base["archive_by_series"].items()},
                external_seals_verified=0, release_approved=False, package_approved=False,
                NF1_R4_04=frozen_f1())


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    args=p.parse_args()
    obj=summarize()
    save(args.out,obj)
    print(len(obj["profiles"]), "frame profiles", obj["candidate_G"],obj["strata"])
    print(Counter(r["peer_entry"] for r in obj["NF1_R4_04"]["rows"]))
