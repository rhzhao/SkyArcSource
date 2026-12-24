from edit import *
import json,hashlib,os
d=Path(os.environ["V"])/"input/M1/evidence"
rows={}
for n in [220,221]:
 rows[str(n)]={}
 for arm in ("F","FS","F2","G","GS"):
    f=d/f"adm{n}-{arm}.json"
    j=json.loads(f.read_bytes())
    assert j["frozen"]==j["cand_sha256"] and j["package"] and j["mode"]==("split" if arm in ("FS","GS") else "on")
    rows[str(n)][arm]=dict(source=f.name,sha256=hashlib.sha256(f.read_bytes()).hexdigest(),slots=j["cand_sha256"])
p=Path("archive_arms.json")
p.write_text(json.dumps(rows,indent=2)+'\n')
sub("verify.py",'"mirror", "as"','"mirror", "foliage", "as"')
sub("gi_negative.py",'" rt=[synthetic]"','" rt=["+lab["rt"]+"]"')
sub("launch.py","import re",'''import re
from pathlib import Path
import zlib

ARCHIVE_DIGEST="'''+hashlib.sha256(p.read_bytes()).hexdigest()+'''"''')
sub("launch.py",'    check(origin=="G","unknown production arm")','''    if origin in ("F","FS","F2","GS"):
        archive=Path(__file__).with_name("archive_arms.json")
        check(digest(archive)==ARCHIVE_DIGEST,"changed R4 archive reference")
        slots=read_json(archive)[str(build)][origin]["slots"]
        return origin,{str(i):slots[k] for i,k in enumerate(ALL_LIBS) if i}
    check(origin=="G","unknown production arm")''')
span("launch.py","def verify_launch","    arguments(meta)",'''def export_hashes(d,receipt,verify_data=True):
    root=d.parent
    check(not d.is_symlink() and not (root/"complete.json").is_symlink(),"aliased export")
    hashes=receipt["hashes"]
    mandatory={"run.json","before.json","after.json","launch.log"}
    check(mandatory<=set(hashes),"unsealed launch or root export")
    actual=set()
    for p in d.rglob("*"):
        check(not p.is_symlink(),"aliased data")
        if p.is_file():
            actual.add(str(p.relative_to(root)))
    check(actual=={k for k in hashes if k.startswith("data/")},"data outside seal or missing")
    for k,h in hashes.items():
        path=Path(k)
        check(not path.is_absolute() and ".." not in path.parts and str(path)==k and
              (len(path.parts)==1 or path.parts[0]=="data"),"unsafe export entry")
        file=root/path
        check(file.is_file() and not file.is_symlink() and re.fullmatch("[0-9a-f]{64}",h),
              "missing or aliased sealed file "+k)
        if verify_data or k in mandatory:
            check(digest(file)==h,"unsealed launch or stale export "+k)


def check_rt(text,gpu):
    check(isinstance(gpu,str) and gpu.strip() and '"' not in gpu and
          text.startswith('name="'+gpu+'" ') and text.count("name=")==1,"wrong GPU")
    words=text.split()
    for flag in ("apple9","rt","rt_render","requested","active"):
        check([s for s in words if s.startswith(flag+"=")]==[flag+"=true"],"RT disabled or ambiguous")


def check_app(d,meta,app):
    dev=read_json(d.parent/"before.json")
    check(type(app["schema"]) is int and app["schema"]==1 and app["lab"]["schema"]==1 and
          all(app[k]==meta[k] for k in ("run","mode","period","quality")) and
          str(app["build"])==str(meta["build"]) and app["recovery"] is False and
          app["interrupted"] is False and type(app["end_low_power"]) is int and app["end_low_power"]==0
          and type(app["selectors"]) is int and app["selectors"]==meta["args"].count("--experiment219")
          and app["model"]==dev["product"] and app["os"]==dev["os"]
          and bool(app["model"]) and bool(app["os"]),"app or device identity mismatch")
    check_rt(app["lab"]["rt"],app["gpu"])
    expected={"flight.csv","route218.csv"}
    if meta["mode"]=="photos":
        expected.update(k+".png" for k in meta["ids"])
    else:
        expected.add("nora.csv")
        if meta["mode"]=="nora-stages":
            expected.add("stages.csv")
        else:
            expected.update("Nora-"+k+".png" for k in meta["ids"])
    files=app["files_crc32"]
    check(set(files)==expected,"wrong app CRC inventory")
    for k in expected:
        check(files[k]==f"{zlib.crc32((d/k).read_bytes()):08x}","wrong app CRC "+k)


def check_logged_rt(path,lab=None):
    line=next(line for line in path.read_text(errors="strict").splitlines()
              if line.startswith("Duo219 requested="))
    text=line.split(" rt=[",1)[1][:-1]
    check(lab is None or lab["rt"]==text,"RT log/receipt mismatch")
    match=re.match(r'name="([^"]+)" ',text)
    check(match is not None,"missing launch GPU")
    check_rt(text,match[1])
    return text


def verify_launch(d,meta,route,receipt,lab=None):
''')
span("launch.py",'            check(all(app[k]==meta[k]', '            lab=app["lab"]','''            check_app(d,meta,app)
''')
sub("launch.py",'    return lab.get("content") if lab else None','''    check_logged_rt(path,lab)
    return lab.get("content") if lab else None''')
sub("prepare.py","    from launch import verify_launch","    from launch import verify_launch,export_hashes\n    export_hashes(d,receipt)")
sub("prepare.py","    nora_status(meta,app,history_only)","    nora_status(meta,app,history_only)\n    if not history_only:\n        from launch import check_app\n        check_app(d,meta,app)")
sub("prepare.py",'    check(meta.get("recovery",False) is False,"recovery run")','''    check(meta.get("recovery",False) is False,"recovery run")
    if int(meta["build"])>=220:
        check((d/"photos219.json").is_file(),"missing sealed photos219.json, archive only")''')
sub("gi220.py","    from launch import arguments","    from launch import arguments,export_hashes,check_logged_rt,check_app")
sub("gi220.py",'    dev=audit.devices(d.parent,meta,rec)','''    export_hashes(d,rec,verify_data=False)
    if app:
        check_app(d,meta,app)
    check_logged_rt(log,app["lab"] if app else None)
    dev=audit.devices(d.parent,meta,rec)''')
sub("gi220.py",'    meta=wire.validate(path,h,table,r["tables"],r["app"],r["summary"])','''    meta=wire.validate(path,h,table,r["tables"],r["app"],r["summary"])
    from launch import check_logged_rt
    check_logged_rt(Path(r["dir"]).parent/"launch.log",read_json(path.with_suffix(".gp219.json"))["lab"])''')
