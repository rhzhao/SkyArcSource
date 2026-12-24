"""F1 / 222. Read only explicitly named, finished raw tags. No launch or output files."""
import argparse
import csv
import hashlib
import io
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02")
F = D / "reviews/R2/F1/input/F1"
I = D / "jobs/01/R4dynB/I2"
C = D / "jobs/CORE/R4/C01/diagnostic"
EVIDENCE = D / "jobs/CORE/R4dyn/C01/dyn219_evidence.rs"
TAKE = "dbe8c1283fb5a0fe7755af22865f55947daa8d427682c311b833ec421e85b372"
FRAME = "94d1ed1b2eaddc2d8251db1664f8fb8ad500f0180f547c9aa30dda701ca55e11"
LOCK = "844f4640fe1f8c8aa91bfbfe6081225b98e3ccc662a2c36fd8e116057e1cd4b7"
FROZEN = "d5eb7ebd2b49170"
I2 = "bda9d5c10394d07e046e8b8426aeef736785cfb2582f1e9505bebc1064cb763a"
C01 = "881f1cf205fc3664645a0fd361554000cea706bfd47c461ecc67283371bbce7e"
CHANNELS = ("main", "mirror", "shadow", "blas", "material", "light")
MODES = ("base", "remove", "move", "rebuild", "paint", "undo", "redo", "reject")
RESTORE = {"undo":"base", "reject":"base", "redo":"move"}
BASE = ("b7223c8befd5f07a", "9000037dfb342b05")
LIMITS = dict(runtime_cache_reuse=False, image_approval=False, performance_approval=False,
              fallback="A", unobserved=["flame", "lightning", "BLAS internals", "mirror/shadow texels",
                                       "stale callbacks outside selected tags", "live undo/redo", "exposed pixels",
                                       "paint on reflection shells", "resident tile identities without PUB219 stream"])


def need(ok, why):
    if not ok:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(value):
    return sha(json.dumps(value, sort_keys=True, separators=(",",":"), allow_nan=False).encode())


def pinned(path, digest):
    need(path.resolve(strict=True)==path and path.is_file() and path.stat().st_size<=32<<20, path.name)
    raw = path.read_bytes()
    need(sha(raw)==digest, "pin mismatch " + path.name)
    return raw


def tool(path, digest):
    # Execute only the immutable, local, standard-library protocol readers.
    scope = {"__file__":str(path), "__name__":"frozen_protocol"}
    exec(compile(pinned(path, digest), str(path), "exec"), scope)
    return SimpleNamespace(**{k:v for k,v in scope.items() if not k.startswith("__")})


def csv_rows(raw):
    return list(csv.DictReader(io.StringIO(raw.decode()), strict=True))


def parent(i2):
    aid = D / "reviews/measure/assist-221.csv"
    entries = csv_rows(pinned(aid, "ce985fdb8cd705e00c6f9590fe94fd5436a81be8fd6fd870005acae5bbce0cb1"))
    pinned(F/"manifest.sha256", "6288a0eb15dc4c9a52bc1bebeb6b57ab9614986ddc75eaa48ac240cc11c43de6")
    expected = pinned(I/"expected222.sha256", "0f157964da07b59dafd2784d2f9bbfdb9bcf524edfaacd22b746bb41ec21bf23")
    sources = {path:h for h,path in (x.split() for x in expected.decode().splitlines())}
    need(set(sources)==set(i2.ENGINE)|set(i2.VERSIONS) and
         all(sources[k]==v for k,v in i2.ENGINE.items()) and i2.ATTEST221==LOCK, "protocol ancestry")
    pinned(EVIDENCE, sources["graphics/src/apple/dyn219_evidence.rs"])
    libs = {"A":{}, "FS":{}, "F":{}}
    for row in entries:
        arm, name = row["arm"], row["library"]
        path = F / row["mode"] / (name+".metal")
        need({"off":"A","split":"FS","on":"F"}[row["mode"]]==arm and str(path)==row["source"]
             and (row["owner"],row["edition"],row["build"],row["version"],row["package"])==
             ("F1","R2","221","0.10.32",LOCK), "assist row")
        pinned(path, row["sha256"])
        libs[arm][name] = row["sha256"]
    need(len(entries)==15 and all(set(x)==set(i2.LIBS[1:]) for x in libs.values()), "F1 set")
    screen, entry = D/"rolls/screen1", D/"rolls/entry1"
    sv = i2.obj(pinned(screen/"verify.json","c8d605d2996a7a58d8828edc3561a3a41d237591693c504605a6e611b266330a"))
    ev = i2.obj(pinned(entry/"verify.json","40a11bdd5dacb4d31cbfa050545871551a2a5b8613120e14b98df84abc66bdf8"))
    flights = csv_rows(pinned(screen/"runs.csv",sv["results"]["runs.csv"]))
    windows = csv_rows(pinned(entry/"windows.csv",ev["outputs"]["windows.csv"]))
    groups, ids = {}, {}
    for r in flights:
        if r["build"]!="221":
            continue
        arm, p = r["arm"], int(r["p"])
        name = ("daylight","clear_dusk")[p]
        need(p in (0,1) and arm in ("A","F") and arm==r["origin"] and r["lock"]==LOCK and
             r["q"]=="1" and r["resources"]==BASE[0] and r["library"]==str(p+2) and
             r["lib_sha"]==libs[arm][name] and r["dimensions"]=="1536|1081|2853|2007"
             and r["valid_flight"]=="True" and r["run"] not in ids, "221 identity")
        ids[r["run"]] = (str(p),arm,r["block"],r["slot"])
        key = str(p)+"/"+arm
        g = groups.setdefault(key,dict(library=name, seal=r["seal"], receipts=[]))
        need(g["seal"]==r["seal"], "221 within-group seal drift")
        g["receipts"].append(r["receipt"])
    need(set(groups)=={"1/A","0/A","1/F","0/F"} and len(ids)==24, "221 anchors")
    scopes = {}
    for w in windows:
        need(w["build"]=="221" and w["q"]=="1" and
             ids[w["run"]]==(w["period"],"A",w["group"],w["slot"]), "entry identity")
        scopes.setdefault(w["run"],set()).add(w["window"])
    need(len(scopes)==16 and all({"entry","settle","opening","worst","dome"}<=s
                                for s in scopes.values()), "entry coverage")
    return dict(frozen_id=FROZEN, parent_build=221, lock=LOCK, source=i2.PARENT, libs=libs,
                protocol222=sources, resources=BASE[0], restored_content_from_i2=BASE[1],
                screen1=groups, entry1_A_runs=len(scopes), entry_separate=True,
                primary="dusk dome 8.60-9.60", day="independent", i2=I2, c01=C01)


def counts(record):
    n = record["n"]
    need(type(n) is int and n>=0 and all(re.fullmatch("[0-9a-f]{16}",record[key])
                                        for key in ("h","m")), "invalid digest")
    return n


def region_counts(rows):
    """Independent counts at C01 face-centre scope, including all out-of-box faces."""
    result = {}
    for r in rows:
        if r["kind"]!="content" or r["what"]!="triangles":
            continue
        n = counts(r["all"])
        need(r["faces"]==n and r["bad_index"]==0 and set(r["regions"])=={"old","near","far","rest"}
             and sum(counts(d) for d in r["regions"].values())==n, "partial triangle stream "+r["name"])
        totals = result.setdefault(r["ch"],dict.fromkeys(("old","near","far","rest"),0))
        for area,digest in r["regions"].items():
            totals[area] += digest["n"]
    need({"main","mirror","shadow","blas"}<=result.keys(),"incomplete geometry streams")
    return result


def published(rows):
    """Keep order, repeated streams, class and regional digests. Exclude launch tags only."""
    content = [{k:v for k,v in x.items() if k not in ("seq","edit")}
               for x in rows if x["kind"]=="content"]
    channels = {}
    for key in CHANNELS:
        subset = [x for x in content if x["ch"]==key]
        need(subset, "missing "+key)
        for x in subset:
            counts(x["all"])
        channels[key] = fingerprint(subset)
    return fingerprint(content), channels


def active(rows):
    events = [x for x in rows if x["kind"] in ("shot","stream")]
    # The frozen R4dynB C03 calls Collector::shot but does not call Collector::stream.
    # Absent telemetry stays unknown. Never infer a resident set from upload counters.
    if [x["kind"] for x in events]==["shot"]*6:
        return [None]*6
    need(len(events)==12 and [x["kind"] for x in events] in
         (["shot","stream"]*6,["stream","shot"]*6), "ambiguous stream association")
    streams = [r for r in events if r["kind"]=="stream"]
    for r in streams:
        need(r["ch"]=="stream" and r["name"]=="active" and r["pending"] is False and
             counts(r["all"])>=0, "unsettled stream")
    return streams


def snapshot(r, rows, parent_info):
    # Only called after I2 intake. Never equate normalized scene keys with raw PUB219 seals.
    mode, arm, lab = r["mode"], r["arm"], r["lab"]
    pub, channels = published(rows)
    need(pub==r["publication_sha256"] and rows[0]["edit"]==mode and rows[0]["build"]==222,
         "I2/C01 publication mismatch")
    restored = mode in ("base","undo","reject")
    need((lab["resources"],lab["content"])==BASE if restored else lab["content"]!=BASE[1],
         "restored mesh mismatch")
    stream = r["stream"]
    world = dict(parent=r["parent"], source=r["source"], lock=r["lock"], regions=rows[0]["regions"],
                 input=stream["digest_in"], output=stream["digest_out"], resources=lab["resources"],
                 content=lab["content"], publication=pub, channels=channels,
                 gpu=[{k:v for k,v in x.items() if k not in ("seq","edit")} for x in rows if x["kind"]=="gpu"])
    scene = fingerprint(world)
    shared = {k:r[k] for k in ("build","devicePin","product","os","osBuild","gpu","period","q",
                                "lock","source","exe","signed_exe")}
    shared.update(rt=lab["rt"],post=lab["post"],weather=0)
    execution = fingerprint([shared,arm,lab["seal"],lab["libs"]])
    frames, pictures, uploads = [], [], []
    shots = [x for x in rows if x["kind"]=="shot"]
    need(len(shots)==len(r["frames"])==6, "six shots required")
    residency = active(rows)
    for i,(s,f,a) in enumerate(zip(shots,r["frames"],residency),1):
        uploads.append([f["uploads"],f["uploaded_bytes"]])
        need(s["image"]==i and s["serial"]==i-1 and f["file"]==f"DYN-{i:02}.png" and
             f["gpu_status"]==4 and f["publication"]==s["pub"]==rows[-1]["pub"] and
             f["crc32"]==s["crc32"] and f["states"]==s["obs"] and f["uniform_digest"]==s["uniforms"]
             and f["in_frustum"]==s["in_frustum"] and (a is None or a["uploaded"]==uploads[-1]),
             f"{mode} DYN-{i:02} stale or mixed shot")
        library = "hardware" if r["q"]==2 else ("daylight","clear_dusk")[r["period"]]
        need(f["library_sha256"]==parent_info["libs"][arm][library], "not frozen F1")
        frames.append(fingerprint([shared,scene,i,s["view"],f["pose_sha256"],f["input_size"],
                                   f["output_size"],f["uniform_digest"],f["states"],a and a["all"],f["in_frustum"]]))
        pictures.append(f["sha256"])
    return dict(run=r["run"],scene=scene,publication=pub,raw_pub=rows[-1]["pub"],uploads=uploads,
                views=[dict(id=f["file"][:-4],label=f["label"],pose_sha256=f["pose_sha256"],
                            file=f["file"],sha256=f["sha256"],crc32=f["crc32"]) for f in r["frames"]],
                resources=lab["resources"],content=lab["content"],seal=lab["seal"],
                resident="UNOBSERVED" if residency[0] is None else "RECORDED", channels=channels, region_counts=region_counts(rows),
                execution=execution, frames=frames,
                images=pictures, receipt=fingerprint([r["run"],r["hashes"],rows[-1]["all"]]))


def compare_pair(x, y, cross_arm=False):
    need(x["receipt"]!=y["receipt"] and x["run"].casefold()!=y["run"].casefold(), "replayed evidence")
    need(x["scene"]==y["scene"], "scene drift: "+str([k for k in CHANNELS if x["channels"][k]!=y["channels"][k]]))
    need((x["execution"]!=y["execution"])==cross_arm, "execution mismatch")
    need(x["uploads"]==y["uploads"], "upload counters differ")
    need(x["frames"]==y["frames"], "frame inputs differ "+str(differences(x,y,"frames")))
    return differences(x,y,"images")


def differences(x, y, field):
    return [f"DYN-{i:02}" for i,(a,b) in enumerate(zip(x[field],y[field]),1) if a!=b]


def check_links(group):
    need(set(MODES)==set(group), "incomplete eight-mode evidence")
    need(len({group[k]["scene"] for k in MODES if k not in RESTORE})==5,"edit reused prior scene")
    return {k:compare_pair(group[k],group[v]) for k,v in RESTORE.items()}


class Batch:
    """One-shot collector. Any error consumes the batch. No previous result survives."""
    def __init__(self):
        self.used = False
        self.seen = set()
        self.sources = {}

    def reserve(self, label, hashes):
        need(re.fullmatch("[a-zA-Z0-9-]{1,48}",label), "bad run")
        keys = [label.casefold()]
        for h in hashes:
            need(re.fullmatch("[0-9a-f]{64}",h), "bad receipt")
            keys.append(h)
        need(len(keys)==len(set(keys)) and self.seen.isdisjoint(keys),"failed or duplicate attempt")
        self.seen.update(keys)

    def consume(self, read_batch, *args):
        need(not self.used,"batch already closed")
        self.used = True
        return read_batch(self,*args)


def tagdir(tag):
    need(isinstance(tag,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,56}',tag), "invalid tag")
    return D/"frames/b222/dynamic"/tag


def manifest(root, i2, cert, p):
    # Check completion before opening any child log. No glob over the campaign.
    ended = i2.read(root/"finished.json")
    signatures = {"finished.json":sha(ended)}
    def read(name):
        raw = i2.read(root/name)
        signatures[name] = sha(raw)
        return i2.obj(raw)
    plan = read("plan.json")
    i2.matches(plan, build=222, period=p, mode="photos", lock=cert["lock"],
               script=TAKE, order=list(i2.LABELS))
    i2.matches(read("park.json"), build=222, arguments=[], same_usb=True)
    before = read("before.json")
    i2.matches(before, matched=True, transport="wired", devicePin=cert["pin"],
               product="iPhone19,4", app=i2.APP)
    arm, q, modes = plan["arm"], plan["quality"], plan["modes"]
    need(arm in ("F","A") and type(q) is int and q in (1,2), "bad arm or quality")
    need(type(modes) is list and 1<=len(modes)<=len(MODES) and
         set(modes)<=set(MODES) and len(set(modes))==len(modes), "wrong or repeated mode")
    folders = [f"{i:02}-{m}" for i,m in enumerate(modes,1)]
    need({child.name for child in root.iterdir()}==set(folders)|set(signatures), "unexpected tag contents")
    seals = i2.obj(ended)["runs"]
    need(isinstance(seals,list) and len(seals)==len(modes), "missing completed runs")
    entries = {}
    for name,m,digest in zip(folders,modes,seals):
        need(i2.hexd(digest), "invalid complete hash")
        part = root/name
        filename = name+"/complete.json"
        complete = read(filename)
        need(signatures[filename]==digest, "finished/run hash mismatch "+name)
        label = complete["run"]
        need(re.fullmatch(f"D222-{p}-{q}-{arm}-{m}-[0-9a-f]{{14}}",label), "wrong capture label")
        entries[m] = (part,label,digest,before)
    return arm,q,entries,signatures


def receipt(batch, entry, cert, i2, c01, frame):
    run,label,seal,before = entry
    batch.reserve(label,[seal])
    complete = run/"complete.json"
    cover = i2.obj(pinned(complete,seal))
    expected = {"before.json","after.json","launch.log","run.json"}
    datafiles = {*i2.FILES,"flight.csv","route218.csv","dynamic219.json"}
    need({p.name for p in run.iterdir()}==expected|{"complete.json","data"} and
         cover["run"]==label and set(cover["hashes"])==expected|{"data/"+n for n in datafiles},
         "unexpected run or receipt set")
    need(not (run/"data").is_symlink() and {p.name for p in (run/"data").iterdir()}==datafiles, "incomplete raw set")
    paths = {key:run/key for key in cover["hashes"]}
    initial = identities(paths)
    result = i2.intake(run,cert)
    need(result["run"]==label and result["complete_checked"] is True and
         cover["hashes"]==result["hashes"], "unsealed run")
    need((before["os"],before["osBuild"])==(result["os"],result["osBuild"]), "tag OS mismatch")
    log = pinned(run/"launch.log",result["hashes"]["launch.log"]).decode()
    need(not re.search(r"(?im)^\s*(?:Duo save error|Duo photo error|Duo219 stale|GPU error|"
                       r"Metal submission error|MTLCommandBufferError|command buffer (?:failed|error)|"
                       r"thread .*panicked|fatal error|cancelled)",log), "failed launch "+label)
    for key in ("launch.log","data/dynamic219.json"):
        value = result["hashes"][key]
        need(value not in batch.seen, "replayed launch or photo metadata")
        batch.seen.add(value)
    rows = c01.load(log,label)
    raw = i2.obj(pinned(paths["data/dynamic219.json"],result["hashes"]["data/dynamic219.json"]))
    projection = [r for r in frame.check(raw,log,i2.SIZE) if r[0]!="INFO"]
    need(len(projection)==6 and all(x[0]=="VERIFIED" for x in projection),
         "C01 framing "+label+" "+str([x[1] for x in projection if x[0]!="VERIFIED"]))
    pinned(complete,seal)
    need(initial==identities(paths), "run changed while reading "+label)
    return result,rows,run/"data",initial,projection


def identities(paths):
    result={}
    for path in paths.values():
        need(path.resolve(strict=True)==path and path.is_file(), "unsafe evidence "+path.name)
        stat=path.stat()
        result[path]=(stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns)
    return result


def compare_scene(c01,logs,images,arm,mode):
    report=c01.compare(logs["base"],logs[mode],logs["move"] if mode=="redo" else None,
                       images["base"],images[mode])
    bad=[k for status,k,_,required in report.rows if status=="FAIL" or
         status=="UNOBSERVED" and (required or k.startswith("file/"))]
    need(report.verdict()=="PASS" and not bad, f"C01 {arm}/{mode} {report.verdict()} {bad[:5]}")
    checked=[k for status,k,_,_ in report.rows if status=="VERIFIED"]
    need(all(checked.count("file/"+v)==2 and checked.count("pose/"+v)==1 for v in c01.VIEWS),
         "incomplete file/pose check")
    return dict(verdict=report.verdict(),verified=len(checked),files=12,
                unobserved=[k for status,k,_,_ in report.rows if status=="UNOBSERVED"])


def collect(batch, tags, p, cert, i2):
    groups, pins = {}, {}
    for tag in tags:
        root=tagdir(tag)
        need(tag.casefold() not in batch.seen, "duplicate tag")
        batch.seen.add(tag.casefold())
        arm,q,entries,pin=manifest(root,i2,cert,p)
        target=groups.setdefault((q,arm),{})
        need(target.keys().isdisjoint(entries), "ambiguous duplicate modes "+tag)
        target.update(entries)
        pins[tag]=pin
    need(groups and all(set(arm)==set(MODES) for arm in groups.values()), "need each of eight modes exactly once")
    need(all((q,"F") in groups for q,_ in groups), "missing F for requested quality")
    return groups,pins


def inspect_period(batch,tags,p,proof,cert,i2,c01,frame):
    pending,pins=collect(batch,tags,p,cert,i2)
    comparisons = {}
    for q in sorted({q for q,_ in pending}):
        groups, links, notes = {}, {}, {}
        for arm in ("A","F"):
            if (q,arm) not in pending:
                continue
            logs,images,runs,checks={},{},[],{}
            for mode in MODES:
                part = pending[q,arm][mode]
                r,records,folder,identity,checks[mode]=receipt(batch,part,cert,i2,c01,frame)
                need((r["arm"],r["period"],r["q"],r["mode"])==(arm,p,q,mode),
                     "wrong arm, period, quality or mode")
                batch.sources.update(identity)
                logs[mode],images[mode]=records,folder
                runs.append(r)
            need(i2.cohort(runs)["intake"]=="accepted","I2 cohort")
            for mode in MODES[1:]:
                notes[arm+"/"+mode]=compare_scene(c01,logs,images,arm,mode)
            group = {}
            for r in runs:
                mode=r["mode"]
                sample=group[mode]=snapshot(r,logs[mode],proof)
                part,_,digest,_=pending[q,arm][mode]
                sample.update(tag=part.parent.name,folder=part.name,complete=digest,projection=checks[mode])
            for sample in group.values():
                sample["changes_from_base"]=[ch for ch in CHANNELS if sample["channels"][ch]!=group["base"]["channels"][ch]]
            groups[arm] = group
            links[arm] = check_links(group)
        if "A" in groups:
            links["A/F"]={m:compare_pair(groups["A"][m],groups["F"][m],True) for m in MODES}
        different=any(ids for g in links.values() for ids in g.values())
        comparisons[str(q)]=dict(status="HOLD_PNG_BYTES" if different else
                                "PAIRED_INPUTS_ONLY" if "A" in groups else "F_RESTORATION_ONLY",
                                groups=groups,png_byte_differences=links,c01=notes)
    return dict(period=p,quality=comparisons,tags=pins,signature=fingerprint(pins))


def protocols():
    i2=tool(I/"duo-dynamic.py",I2)
    c01=tool(C/"compare222.py",C01)
    frame=tool(C/"frame222.py",FRAME)
    need(i2.MODES==c01.EDITS==MODES and i2.LABELS==c01.VIEWS, "reader order drift")
    return i2,c01,frame


def inspect_batch(batch, requests, proof, i2, c01, frame, deny=()):
    need(all(type(p) is int and p in (0,1) and tags for p,tags in requests.items()),"invalid period")
    for token in deny:
        need(re.fullmatch(r"[0-9a-f]{64}|[a-zA-Z0-9-]{1,48}",token),"invalid blocked token")
        batch.seen.add(token.casefold())
    selected=[tagdir(t).name.casefold() for tags in requests.values() for t in tags]
    need(selected and len(selected)==len(set(selected)),"duplicate or absent tags")
    cert=i2.release(D)
    periods={}
    for p,tags in requests.items():
        key=("day","dusk")[p]
        periods[key]=inspect_period(batch,tags,p,proof,cert,i2,c01,frame)
    need(cert==i2.release(D),"222 release changed during intake")
    for key,period in periods.items():
        for tag,pin in period["tags"].items():
            need(manifest(tagdir(tag),i2,cert,period["period"])[3]==pin,"changed tag "+tag)
    need(batch.sources==identities({k:k for k in batch.sources}), "evidence changed during comparison")
    hold=any(q["status"]=="HOLD_PNG_BYTES" for item in periods.values() for q in item["quality"].values())
    return dict(status="HOLD_PNG_BYTES" if hold else "INPUT_CHECKS_ONLY",
                scope="222 independent full rebuilds",parent=fingerprint(proof),
                readers=dict(i2=I2,c01=C01,frame=FRAME,dyn_take=TAKE),periods=periods,
                release={k:cert[k] for k in ("tag","lock","source","exe","signed")},**LIMITS)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--day",action="extend",nargs="+",metavar="TAG")
    parser.add_argument("--dusk",action="extend",nargs="+",metavar="TAG")
    parser.add_argument("--deny",action="append",default=[],metavar="FAILED_RUN_OR_SHA256")
    parser.add_argument("--parent",action="store_true")
    args=parser.parse_args()
    requests={p:tags for p,tags in enumerate((args.day,args.dusk)) if tags}
    if not requests and not args.parent:
        print(json.dumps(dict(status="OFF",**LIMITS)))
        return 2
    try:
        need(not args.parent or (not requests and not args.deny), "parent takes no tags or deny list")
        i2,c01,frame=protocols()
        proof=parent(i2)
        if args.parent:
            result=dict(status="PARENT_ONLY",parent=fingerprint(proof),proof=proof,
                        readers=dict(i2=I2,c01=C01,frame=FRAME,dyn_take=TAKE),**LIMITS)
        else:
            result=Batch().consume(inspect_batch,requests,proof,i2,c01,frame,args.deny)
        print(json.dumps(result,sort_keys=True,ensure_ascii=False,indent=2,allow_nan=False))
        return int(result["status"]=="HOLD_PNG_BYTES")
    except Exception as exc:
        print(json.dumps(dict(status="BLOCKED",error=str(exc),**LIMITS)),file=sys.stderr)
        return 1


if __name__=="__main__":
    sys.exit(main())
