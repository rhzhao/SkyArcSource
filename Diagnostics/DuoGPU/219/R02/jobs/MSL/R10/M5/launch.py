"""Immutable export checks shared by formal capture preparation and replay."""
import re
from pathlib import Path
import zlib

ARCHIVE_DIGEST="63d2a13c185c2bd19227d82684edb397b27b77cbb5be6bf06036ce4c7a8664ab"

from verify import check, digest, read_json
from gi_protocol import family, summary, seal, ALL_LIBS, RASTER, POST
from audit import launch_summary


def arguments(meta):
    args=meta["args"]
    check(type(args) is list and all(type(a) is str for a in args)
          and "--meter-recover" not in args,"invalid launch arguments")
    arm=meta["arm"]
    fields={"--quality":meta["quality"],"--run":meta["run"],"--duo":meta["mode"],
            "--only-period":meta["period"]}
    if arm!="A" or "--experiment219" in args:
        fields["--experiment219"]=arm
    if "--only-shot" in args:
        check(len(meta["ids"])==1 and meta["mode"]=="photos","invalid shot selector")
        fields["--only-shot"]=int(meta["ids"][0])
    for k,value in fields.items():
        check(args.count(k)==1 and args[args.index(k)+1:args.index(k)+2]==[str(value)],"wrong "+k)
    check(not any("=" in a and a.startswith("--") for a in args),"ambiguous launch flag")
    if arm!="GP":
        check(not any(a.startswith("--gp219") for a in args) and meta.get("plane") is None and
              meta.get("plane_sha") is None,"diagnostic selector on color run")


def library_set(meta):
    from patch import frozen
    origin="A" if meta["arm"] in ("A","VS","VO","V") else meta["arm"]
    build=int(meta["build"])
    if origin=="A":
        return origin,family()[2]["A"]
    if build==219:
        if origin=="GP":
            return origin,{i:v["G1"] for i,v in frozen("fingerprints.json").items()}
        return origin,{str(v["library"]):h for h,v in frozen("sources.json")["variants"].items() if v["arm"]==origin}
    v={220:"GI",221:"GC3"}[build]
    if origin=="GP":
        return origin,family(variant=v)[0][meta["plane"]]
    if origin in ("F","FS","F2","GS"):
        archive=Path(__file__).with_name("archive_arms.json")
        check(digest(archive)==ARCHIVE_DIGEST,"changed R4 archive reference")
        slots=read_json(archive)[str(build)][origin]["slots"]
        return origin,{str(i):slots[k] for i,k in enumerate(ALL_LIBS) if i}
    check(origin=="G","unknown production arm")
    return origin,family(variant=v)[2][v]


def library_summary(meta,entry,lab=None):
    origin,expected=library_set(meta)
    arm=meta["arm"]
    check(entry["library"] in ("1","2","3","4"),"invalid formal main library")
    check(set(expected)==set("12345") and expected[entry["library"]]==entry["library_sha256"] and
          meta.get("library_sha256") in (None,entry["library_sha256"]) and
          meta.get("resources") in (None,entry["resources"]) and re.fullmatch("[a-f0-9]{16}",entry["resources"]),
          "wrong launch arm, library or resources")
    check(type(lab) is dict,"missing app lab, archive only")
    check(lab["requested"]==lab["actual"]==arm and lab["resources"]==entry["resources"] and
          lab["post"]==POST and lab["table"]=="on" and set(lab["libs"])==set(ALL_LIBS),
          "unexpected launch identity or fallback")
    if int(meta["build"])>=220:
        check(lab["partial"]=="" and lab["seal"]==seal(lab),"bad C03 seal")
    if int(meta["build"])==221:
        check(lab.get("seal_version")==2,"missing C03 v2")
    for i,name in enumerate(ALL_LIBS):
        row=lab["libs"][name]
        check(type(row["id"]) is int and row["id"]==i and row["note"]=="" and not row.get("error"),
              "library note, error or slot mismatch")
        if i==5:
            check(row["loaded"] is False and row["origin"]=="-" and row["sha256"]=="",
                  "unsupported mixed-night fallback in formal comparison")
        else:
            check(row["loaded"] is True and row["origin"]==(origin if i else "A") and
                  row["sha256"]==(expected[str(i)] if i else RASTER),"wrong library set "+name)
    return summary(lab)


def export_hashes(d,receipt,known=None):
    root=d.parent
    check(not d.is_symlink() and not (root/"complete.json").is_symlink(),"aliased export")
    check(all(not p.exists() and not p.is_symlink() for p in (root/"m5.json",d/"m5.json")),
          "manual export overlay")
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
        observed=(known or {}).get(k)
        check((observed if observed is not None else digest(file))==h,"unsealed launch or stale export "+k)


def check_rt(text,gpu):
    check(isinstance(gpu,str) and gpu.strip() and '"' not in gpu and
          text.startswith('name="'+gpu+'" ') and text.count("name=")==1,"wrong GPU")
    words=text.split()
    for flag in ("apple9","rt","rt_render","requested","active"):
        check([s for s in words if s.startswith(flag+"=")]==[flag+"=true"],"RT disabled or ambiguous")


def check_app(d,meta,app):
    from selection import climate
    dev=read_json(d.parent/"before.json")
    check(type(app) is dict and type(app.get("lab")) is dict and type(app["schema"]) is int and app["schema"]==1 and type(app["lab"]["schema"]) is int and
          app["lab"]["schema"]==1 and type(app["quality"]) is int and type(app["period"]) is int and
          all(app[k]==meta[k] for k in ("run","mode","period","quality")) and
          str(app["build"])==str(meta["build"]) and app["recovery"] is False and
          app["interrupted"] is False and type(app["end_low_power"]) is int and app["end_low_power"]==0
          and type(app["selectors"]) is int and app["selectors"]==meta["args"].count("--experiment219")
          and app["model"]==dev["product"] and app["os"]==dev["os"]
          and bool(app["model"]) and bool(app["os"]),"app or device identity mismatch")
    check_rt(app["lab"]["rt"],app["gpu"])
    check(app["lab"]["actual"]==app["lab"]["requested"]==meta["arm"],"wrong app arm")
    if int(meta["build"])>=220:
        check(app["lab"]["partial"]=="" and app["lab"]["seal"]==seal(app["lab"]),"bad app seal")
    if meta["mode"]=="photos":
        check("rows" not in app or (type(app["rows"]) is int and app["rows"]==len(meta["ids"])),
              "wrong app row count")
        for k in ("ids","arm","plane","plane_sha","library_sha256","resources","lock","args"):
            check(k not in app or app[k]==meta.get(k),"app mismatch "+k)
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
    check(type(files) is dict and set(files)==expected,"wrong app CRC inventory")
    for k in expected:
        check(files[k]==f"{zlib.crc32((d/k).read_bytes()):08x}","wrong app CRC "+k)
    return climate(meta,app)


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
    arguments(meta)
    path=d.parent/"launch.log"
    check(receipt["hashes"].get("launch.log")==digest(path),"unsealed launch log")
    if meta["mode"]=="photos":
        tag=d/"photos219.json"
        if not tag.is_file():
            from selection import Missing
            raise Missing("missing sealed photos219.json")
        check(not tag.is_symlink() and receipt["hashes"].get("data/photos219.json")==digest(tag),
              "unsealed photos219.json")
        app=read_json(tag)
        check_app(d,meta,app)
        check(lab is None or lab==app["lab"],"changed photo lab")
        lab=app["lab"]
    check(launch_summary(path)==library_summary(meta,route,lab),"launch log and frozen libraries disagree")
    check_logged_rt(path,lab)
    return lab.get("content") if lab else None
