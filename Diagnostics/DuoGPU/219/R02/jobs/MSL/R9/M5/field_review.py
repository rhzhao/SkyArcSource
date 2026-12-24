"""Audit R5 document fields from raw bytes. No imports of production graders or M5 modules.
This is a consistency control, never a source of runtime or package authorization.
"""
import hashlib
import json
from pathlib import Path
import re

SLOTS = {"hardware","daylight","clear_dusk","nocturnal","night"}
A1 = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/A1")


def unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("duplicate field")
    return obj


def text_list(value):
    return type(value) is list and all(type(v) is str for v in value)


def fingerprint(value):
    return type(value) is str and re.fullmatch("[a-f0-9]{64}", value) is not None


def assess(raw):
    try:
        r = json.loads(raw, object_pairs_hook=unique)
        if (type(r["schema"]) is not int or r["schema"] != 5
                or r["tool"] not in ("apply219 R5","msl219 R5")
                or type(r["package"]) is not bool or r["mode"] not in ("on","split")
                or r["night_policy"] not in ("chain","a1") or not text_list(r["blind"])):
            return "无效"
        slots,source = r["cand_sha256"],r["frozen_from"]
        if (type(slots) is not dict or set(slots)!=SLOTS or slots!=r["frozen"]
                or not all(map(fingerprint, slots.values())) or not fingerprint(source["sha256"])
                or source["kind"] not in ("apply","readback")
                or (source["kind"]=="apply" and source["tool"]!="apply219 R5")):
            return "无效"
        if any(r[k]!=[] for k in ("waive","allow_missing","allow_bind")):
            return "无效"
        if r["allow_ray_kernel"] and (r["package"] or r["allow_ray_kernel"]!=["reflectedHit"]):
            return "无效"
        if type(r["allow_ray_kernel"]) is not list or type(r["findings"]) is not list:
            return "无效"
        required = {"形状":set(SLOTS), "链":SLOTS-{"hardware"}}
        for f in r["findings"]:
            if (not all(type(f[k]) is str and f[k] for k in ("level","cat","lib","where","msg"))
                    or f["level"] not in ("WARN","INFO") or "【已豁免】" in f["msg"]):
                return "无效"
            if f["cat"] not in required or f["lib"]=="*":
                continue
            required[f["cat"]].remove(f["lib"])
            if f["level"]!="INFO" or f["where"]!=f["lib"]:
                return "无效"
            if f["cat"]=="形状":
                shape=json.loads(f["msg"],object_pairs_hook=unique)
                if (type(shape) is not dict or set(shape)!={"added","changed","removed"}
                        or not all(map(text_list,shape.values()))):
                    return "无效"
        if any(required.values()):
            return "无效"
        mixed=False
        if r["night_policy"]=="a1":
            def matches(k):
                return hashlib.sha256((A1/(k+".metal")).read_bytes()).hexdigest()==slots[k]
            if not matches("night"):
                return "无效"
            mixed=True  # No whole-chain admission with a per-slot override, even on unchanged hardware.
        if not r["package"]:
            return "诊断"
        if r["mode"]=="split" or mixed or source["kind"]=="readback":
            return "受限准入"
        return "准入"
    except (ValueError,KeyError,TypeError):
        return "无效"


def document_audit():
    """Walk manifest members by document content. No grade, peer file or M5 inventory."""
    root=A1.parent.parent/"reviews"
    rows=[]
    for revision, pin in (("R4","99def3efaea9e160dc2c31e55b4c4417ce0e74cd1938bd23a7ed95b49f189cfa"),
                          ("R5","83483c01c7e1b1f8dd4409d85599f10f1ddf064cca118b5366a3d240713dc5f4")):
        base=root/revision/"MSL"
        manifest=(base/"input.sha256").read_bytes()
        if hashlib.sha256(manifest).hexdigest()!=pin:
            raise ValueError("manifest changed")
        for line in manifest.decode().splitlines():
            digest,name=line.split("  ",1)
            if not name.startswith(("M1/evidence/","M5/evidence/receipts/")) or not name.endswith(".json"):
                continue
            path=base/"input"/name
            data=path.read_bytes()
            if path.resolve()!=path or hashlib.sha256(data).hexdigest()!=digest:
                raise ValueError("input changed "+name)
            record=json.loads(data,object_pairs_hook=unique)
            if isinstance(record,dict) and "tool" in record and "findings" in record:
                rows.append(dict(revision=revision,path=name,sha256=digest,assessment=assess(data)))
    if len(rows)!=180:
        raise ValueError("document set drift")
    return rows


if __name__=="__main__":
    import argparse
    from collections import Counter
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    args=p.parse_args()
    rows=document_audit()
    with args.out.open("x") as f:
        json.dump(rows,f,ensure_ascii=False,indent=1)
        f.write("\n")
    print(Counter(r["assessment"] for r in rows))
