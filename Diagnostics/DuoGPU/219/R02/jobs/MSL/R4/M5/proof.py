"""Bind R4 M1 reports to all five specific slots. Never grant deployment rights."""
from collections import Counter
import json
import re
from grade import LIBS, receipt_grade
from verify import check, read_json, digest, unique


def named(row):
    return {name:row[str(i)] for i,name in enumerate(LIBS,1)}


def classify(r,expected,formal=False):
    check(isinstance(r,dict) and r.get("tool")=="msl219 R4" and r.get("mode")=="on"
          and type(r.get("package")) is bool and r.get("night_policy") in ("chain","a1"),
          "need R4 on-mode independent checker receipt")
    check(set(expected)==set(LIBS) and r.get("cand_sha256")==expected and
          all(isinstance(h,str) and re.fullmatch("[0-9a-f]{64}",h) for h in expected.values()),
          "M1 five-slot SHA mismatch")
    check(all(r.get(k)==[] for k in ("waive","allow_missing","allow_bind")) and
          r.get("allow_ray_kernel") in ([],["reflectedHit"]) and
          (not r["package"] or r["allow_ray_kernel"]==[]),"M1 waiver or package mismatch")
    check(r.get("frozen")==expected,
          "missing or conflicting freeze")
    findings=r.get("findings")
    check(type(findings) is list and all(isinstance(v,dict) and
          all(type(v.get(k)) is str and v[k] for k in ("lib","cat","where","msg")) and
          v.get("level") in ("INFO","WARN") and "【已豁免】" not in v["msg"] for v in findings),
          "invalid or failed findings")
    for cat,slots in (("形状",LIBS),("链",LIBS[1:])):
        rows=[v for v in findings if v["cat"]==cat]
        check(Counter(v["lib"] for v in rows)==Counter(slots) and
              all(v["level"]=="INFO" and v["where"]==v["lib"] for v in rows),"incomplete "+cat)
        if cat=="形状":
            for row in rows:
                obj=json.loads(row["msg"],object_pairs_hook=unique)
                check(set(obj)=={"added","removed","changed"} and
                      all(type(v) is list and all(isinstance(k,str) for k in v) for v in obj.values()),
                      "malformed shape finding")
    level,why=receipt_grade(r)
    check(level in ("诊断","准入") and (not formal or level=="准入"),"M1 grade: "+str(why))
    if r["night_policy"]=="a1":
        from gi_protocol import family
        check(expected["night"]==family()[2]["A"]["5"],"unfrozen A1 night")
    return dict(static_grade=level,scope="FORMAL_STATIC_ONLY" if formal else "DIAGNOSTIC_ONLY",
                night_policy=r["night_policy"],night_manual_review="UNVERIFIED",
                warnings=sum(v["level"]=="WARN" for v in findings),
                ray_allow=r["allow_ray_kernel"],release_approved=False)


def receipt(path,expected,formal=False):
    check(path.is_file() and not path.is_symlink(),"missing independent M1 receipt")
    h=digest(path)
    result=classify(read_json(path),expected,formal)
    check(digest(path)==h,"M1 changed while reading")
    return dict(result,sha256=h,slots=expected)


def planes(folder,variant,table):
    return {key:receipt(folder/(variant+"-"+key+".json"),named(row)) for key,row in table.items()}
