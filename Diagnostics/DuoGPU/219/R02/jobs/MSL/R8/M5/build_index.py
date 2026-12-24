"""Read-only historical source inventory. Never accept a candidate's root or issue a seal."""
import argparse
from collections import Counter
from pathlib import Path
import re

from frozen_inputs import D, Archive, parse, sha
from grade_pin import LIBS
from gi_protocol import family, PLANES
from proof import named
from verify import check, save

# Pins are observations of the pre-existing host archives, not pre-build registrations.
BUILDS = {
    219: ("lab01", None, "eb7ca12f2f92777557850ebf1d1ceff8f0cf73fd9e79385490c09482c7964ad6", None),
    220: ("dev220a", "GI", "32f02e8e6588f4ec15bffaa8c22e6fd4d52a9e8947c167d2bca74ef351449863",
          "2ad5ead8b68ff1ecebcfbba6e7a13244f2ebf5b8e57fe63d60f364ee4f67e656"),
    221: ("dev221c", "GC3", "844f4640fe1f8c8aa91bfbfe6081225b98e3ccc662a2c36fd8e116057e1cd4b7",
          "a407bff39431db8d8397ab532c2c6a202f78459bf92104d998d40825f54489e6"),
}
ARMS=("F","FS","F2","G","GS","GP")


def read(path,pin):
    check(path.is_file() and path.resolve()==path,"missing or linked proof")
    raw=path.read_bytes()
    check(sha(raw)==pin,"source digest mismatch "+path.name)
    return raw


def directory_slots(folder):
    check(folder.resolve()==folder and {p.name for p in folder.iterdir()}=={k+".metal" for k in LIBS},
          "wrong library directory inventory")
    result={}
    for k in LIBS:
        p=folder/(k+".metal")
        check(p.is_file() and not p.is_symlink(),"missing or linked library")
        result[k]=sha(p.read_bytes())
    return result


def package(build):
    tag,variant,manifest,gp_pin=BUILDS[build]
    root=D/"packages"/tag/"proof"
    v=parse(read(root/"valid.json",manifest))
    e=parse(read(root/"embedded.json",v["embedded"]))
    exe=v["ios"]["exe"]
    check(v["tag"]==tag and v["build"]==build and v["ios"]["plist"][2]==str(build)
          and exe==v["ios"]["files"]["SkyArcApple"]==e["exe_sha256"]
          and e["ok"] is True and e["errors"]==[] and v["libs"]["ok"] is True
          and v["libs"]["errors"]==[],"wrong build identity")
    base=named(family()[2]["A"])
    check(all(v["libs"]["A1"][k]==base[k] and e["A"]["A/"+k] is True for k in LIBS),
          "wrong A1 lineage")
    bench=v["libs"]["bench219"]
    keys={arm+"/"+k for arm in ARMS for k in LIBS}
    check(set(bench)==set(e["variants"])==keys,"wrong declared variant set")
    src=root/"src/graphics/src/apple"
    result={}
    for arm in ARMS:
        row=directory_slots(src/"bench219"/arm)
        for name,h in row.items():
            key=arm+"/"+name
            check(bench[key]["sha256"]==h and bench[key]["state"]=="accept"
                  and e["variants"][key]==dict(state="accept",embedded=True,sha_const=True),
                  "build manifest/embedded mismatch "+key)
        result[arm]=row
    # GP's four experimental planes live in the assembly source, not bench219/GP.
    planes={}
    if gp_pin is not None:
        text=read(src/"gp219.rs",gp_pin)
        planes={p:{} for p in PLANES}
        for m in re.finditer(rb'\("([AG]-[EC])",([1-5]),"([a-f0-9]{64})",r###"',text):
            p,i,h=m[1].decode(),int(m[2]),m[3].decode()
            end=text.index(b'"###),',m.end())
            k=LIBS[i-1]
            check(k not in planes[p] and sha(text[m.end():end])==h,"bad plane literal")
            planes[p][k]=h
        check(planes=={p:named(t) for p,t in family(variant=variant)[0].items()},"plane source mismatch")
    return dict(build=build,package=tag,manifest=manifest,embedded=v["embedded"],exe_manifest_sha256=exe,
                gp_rs=gp_pin,arms=result,planes=planes,external_seal_verified=False,
                missing=["preassembly_registration","receipt_in_build_seal","runtime_binding"])


def identity(path):
    key=Path(path).stem
    if key.startswith(("GI-","GC3-")):
        variant,part=key.split("-",1)
        b={"GI":220,"GC3":221}[variant]
        return (b,"G",None) if part=="formal" else (b,"GP",part)
    m=re.fullmatch(r"(adm|diag|pkg|read|plane|read-plane)(219|220|221)-(.+)",key)
    check(m is not None,"unknown archived receipt")
    return (int(m[2]),"GP",m[3]) if "plane" in m[1] else (int(m[2]),m[3],None)


def association(index,revision,path,digest,record):
    build,arm,plane=identity(path)
    info=index[build]
    check(arm in ARMS and (plane is None or plane in PLANES),"invalid build role")
    expected=info["arms"][arm] if plane is None else info["planes"][plane]
    check(sha(record)==digest,"receipt bytes differ")
    check(parse(record)["cand_sha256"]==expected,"external five-slot mismatch")
    role="plane" if plane else "probe" if arm=="GP" else "split" if arm in ("FS","GS") else "candidate"
    return dict(build=build,package=info["package"],manifest=info["manifest"],arm=arm,
                purpose=role,plane=plane,revision=revision,source=path,receipt_sha256=digest,
                five_slots=expected,scope="ARCHIVE_TEXT_ONLY")


def lookup(rows, request):
    required={"build","package","manifest","arm","purpose","plane","receipt_sha256","five_slots"}
    check(set(request)==required and type(request["build"]) is int,"incomplete association key")
    hits=[r for r in rows if all(r[k]==request[k] for k in required-{"five_slots"})]
    if not hits:
        return "MISSING"
    check(all(r["five_slots"]==request["five_slots"] for r in hits),"source conflict")
    return "ARCHIVE_TEXT_ONLY" if len(hits)==1 else "AMBIGUOUS"


def inventory():
    from crossread import names
    idx={b:package(b) for b in BUILDS}
    rows=[]
    for rev in ("R4","R5"):
        a=Archive(rev)
        for path in names(a):
            if Path(path).stem.startswith("demo-"):
                continue
            rows.append(association(idx,rev,path,a.files[path],a.raw(path)))
    check(len(rows)==176,"incomplete archive coverage")
    return dict(builds=idx,records=rows,purposes=dict(Counter(r["purpose"] for r in rows)),
                package_approved=False,release_approved=False,external_seals_verified=0)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    args=p.parse_args()
    result=inventory()
    save(args.out,result)
    print(result["purposes"])
