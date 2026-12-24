"""Immutable export checks shared by formal capture preparation and replay."""
import re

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
    check(origin=="G","unknown production arm")
    return origin,family(variant=v)[2][v]


def library_summary(meta,entry,lab=None):
    origin,expected=library_set(meta)
    arm=meta["arm"]
    check(set(expected)==set("12345") and expected[entry["library"]]==entry["library_sha256"] and
          meta.get("library_sha256") in (None,entry["library_sha256"]) and
          meta.get("resources") in (None,entry["resources"]) and re.fullmatch("[a-f0-9]{16}",entry["resources"]),
          "wrong launch arm, library or resources")
    if lab is None:
        # Older fixed photos lack a lab object. Require a canonical, non-fallback log.
        check(int(meta["build"])<221,"missing fixed 221 C03 v2 receipt")
        libs={k:dict(origin=origin,sha256=expected[str(i)],note="") for i,k in enumerate(ALL_LIBS) if i}
        libs["night"]=dict(origin="-",sha256="",note="")
        return summary(dict(requested=arm,actual=arm,libs=libs,resources=entry["resources"]))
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


def verify_launch(d,meta,route,receipt,lab=None):
    arguments(meta)
    path=d.parent/"launch.log"
    check(receipt["hashes"].get("launch.log")==digest(path),"unsealed launch log")
    if meta["mode"]=="photos":
        tag=d/"photos219.json"
        if tag.exists() or int(meta["build"])>=221:
            check(tag.is_file() and not tag.is_symlink() and
                  receipt["hashes"].get("data/photos219.json")==digest(tag),"missing sealed photos219.json")
            app=read_json(tag)
            check(all(app[k]==meta[k] for k in ("run","mode","period","quality"))
                  and str(app["build"])==str(meta["build"]) and app.get("recovery",False) is False
                  and app.get("interrupted",False) is False and app.get("end_low_power",0)==0,
                  "fixed photo metadata mismatch")
            lab=app["lab"]
    check(launch_summary(path)==library_summary(meta,route,lab),"launch log and frozen libraries disagree")
    return lab.get("content") if lab else None
