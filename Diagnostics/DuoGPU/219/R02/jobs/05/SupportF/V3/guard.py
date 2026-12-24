"""F1 support only. No engine hooks, cache writes, live paths or capture commands."""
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
C = D / "jobs/CORE/R4dyn/C01"
LOCK = "844f4640fe1f8c8aa91bfbfe6081225b98e3ccc662a2c36fd8e116057e1cd4b7"
FROZEN = "d5eb7ebd2b49170"
I2 = "bda9d5c10394d07e046e8b8426aeef736785cfb2582f1e9505bebc1064cb763a"
C01 = "ef87b3ac5a556c6252215797557dd31dd0fb52915a5888bf149b197ed6ab8084"
CHANNELS = ("main", "mirror", "shadow", "blas", "material", "light")
MODES = ("base", "move", "undo", "redo", "reject", "remove", "rebuild", "paint")
RESTORE = {"undo":"base", "reject":"base", "redo":"move"}
BASE = ("b7223c8befd5f07a", "9000037dfb342b05")
LIMITS = dict(runtime_cache_reuse=False, image_approval=False, performance_approval=False,
              fallback="A", unobserved=["flame", "lightning", "BLAS internals", "mirror/shadow texels",
                                       "stale callbacks outside archive", "live undo/redo", "exposed pixels"])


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
    # Execute only the two immutable, local, standard-library protocol readers.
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
    pinned(C/"dyn219_evidence.rs", sources["graphics/src/apple/dyn219_evidence.rs"])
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
    frames, pictures = [], []
    shots = [x for x in rows if x["kind"]=="shot"]
    need(len(shots)==len(r["frames"])==6, "six shots required")
    for i,(s,f,a) in enumerate(zip(shots,r["frames"],active(rows)),1):
        need(s["image"]==i and s["serial"]==i-1 and f["file"]==f"DYN-{i:02}.png" and
             f["gpu_status"]==4 and f["publication"]==s["pub"]==rows[-1]["pub"] and
             f["crc32"]==s["crc32"] and f["states"]==s["obs"] and f["uniform_digest"]==s["uniforms"]
             and f["in_frustum"]==s["in_frustum"] and a["uploaded"]==[f["uploads"],f["uploaded_bytes"]],
             f"{mode} DYN-{i:02} stale or mixed shot")
        library = "hardware" if r["q"]==2 else ("daylight","clear_dusk")[r["period"]]
        need(f["library_sha256"]==parent_info["libs"][arm][library], "not frozen F1")
        frames.append(fingerprint([shared,scene,i,s["view"],f["pose_sha256"],f["input_size"],
                                   f["output_size"],f["uniform_digest"],f["states"],a["all"],f["in_frustum"]]))
        pictures.append(f["sha256"])
    return dict(run=r["run"],scene=scene, channels=channels, region_counts=region_counts(rows),
                execution=execution, frames=frames,
                images=pictures, receipt=fingerprint([r["run"],r["hashes"],rows[-1]["all"]]))


def compare_pair(x, y, cross_arm=False):
    need(x["receipt"]!=y["receipt"] and x["run"].casefold()!=y["run"].casefold(), "replayed evidence")
    need(x["scene"]==y["scene"], "scene drift: "+str([k for k in CHANNELS if x["channels"][k]!=y["channels"][k]]))
    need((x["execution"]!=y["execution"])==cross_arm, "execution mismatch")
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


def receipt(batch, root, spec, cert, i2, c01):
    label, seal = spec["run"], spec["complete"]
    batch.reserve(label,[seal])
    run = root/"runs"/label
    complete = run/"complete.json"
    cover = i2.obj(pinned(complete,seal))
    need(cover["run"]==label, "wrong receipt")
    result = i2.intake(run,cert)
    need(result["run"]==label and result["complete_checked"] is True and
         all(cover["hashes"].get(k)==v for k,v in result["hashes"].items()), "unsealed run")
    log = pinned(run/"launch.log",result["hashes"]["launch.log"]).decode()
    need(not re.search(r"(?im)^\s*(?:Duo save error|Duo219 stale|GPU error|MTLCommandBufferError|"
                       r"command buffer (?:failed|error)|thread .*panicked|fatal error|cancelled)",log),
         "failed launch "+label)
    for key in ("launch.log","data/dynamic219.json"):
        value = result["hashes"][key]
        need(value not in batch.seen, "replayed launch or photo metadata")
        batch.seen.add(value)
    rows = c01.load(log,label)
    pinned(complete,seal)
    return result,rows,run/"data"


def inspect_batch(batch, index, pin, proof, i2, c01):
    # Future offline export, never discover or follow paths from the campaign.
    index = Path(index).absolute()
    root = index.parent
    need(root!=D and root.resolve(strict=True)==root and index.name=="sealed.json", "export root")
    spec = i2.obj(pinned(index,pin))
    need(spec["schema"]=="F1-V3/1" and spec["parent"]==fingerprint(proof) and
         spec["sealed"] is True and type(spec["period"]) is int and spec["period"] in (0,1) and
         type(spec["q"]) is int and spec["q"] in (1,2), "wrong parent, period or quality")
    need(isinstance(spec["blocked"],list), "missing quarantine record")
    for block in spec["blocked"]:
        need(isinstance(block["hashes"],list), "bad quarantine record")
        batch.reserve(block["run"],block["hashes"])
    arms = spec["arms"]
    need(set(arms) in ({"A"},{"F"},{"A","F"}) and all(set(a)==set(MODES) for a in arms.values()),
         "incomplete arm or unexpected mode")
    cert = i2.release(root/"archive")
    need(cert["lock"]==spec["lock"] and cert["source"]==spec["source"] and
         cert["tag"]==spec["package"], "unbound diagnostic build")
    groups, links, notes = {}, {}, {}
    for arm in sorted(arms):
        group, runs, logs, images = {}, [], {}, {}
        for mode in MODES:
            r,records,folder = receipt(batch,root,arms[arm][mode],cert,i2,c01)
            need((r["arm"],r["period"],r["q"],r["mode"])==(arm,spec["period"],spec["q"],mode),
                 "wrong arm, period, quality or mode")
            logs[mode], images[mode] = records, folder
            runs.append(r)
        need(i2.cohort(runs)["intake"]=="accepted","I2 cohort")
        for mode in MODES[1:]:
            comparison = c01.compare(logs["base"],logs[mode],logs["move"] if mode=="redo" else None,
                                     images["base"],images[mode])
            bad = [k for status,k,_,required in comparison.rows
                   if status=="FAIL" or (status=="UNOBSERVED" and required)]
            need(comparison.verdict()=="PASS", f"C01 {arm}/{mode} {comparison.verdict()} {bad[:5]}")
            notes[arm+"/"+mode] = [k for status,k,_,_ in comparison.rows if status=="UNOBSERVED"]
        for r in runs:
            group[r["mode"]] = snapshot(r,logs[r["mode"]],proof)
        for sample in group.values():
            sample["changes_from_base"] = [ch for ch in CHANNELS
                if sample["channels"][ch]!=group["base"]["channels"][ch]]
        groups[arm] = group
        links[arm] = check_links(group)
    if len(groups)==2:
        links["A/F"] = {m:compare_pair(groups["A"][m],groups["F"][m],True) for m in MODES}
    pinned(index,pin)
    different = any(ids for g in links.values() for ids in g.values())
    return dict(status="HOLD_PNG_BYTES" if different else "PAIRED_INPUTS_ONLY" if len(groups)==2
                else "SINGLE_ARM_ONLY", scope="dynamic photos only", package=cert["tag"],
                period=spec["period"],q=spec["q"], parent=spec["parent"], index=pin,
                groups=groups, png_byte_differences=links, c01_unobserved=notes, **LIMITS)


def main():
    parser = argparse.ArgumentParser()
    option = parser.add_mutually_exclusive_group()
    option.add_argument("--parent",action="store_true")
    option.add_argument("--sealed",nargs=2,metavar=("INDEX","SHA256"))
    args = parser.parse_args()
    if not args.parent and not args.sealed:
        print(json.dumps(dict(status="OFF",**LIMITS)))
        return 2
    try:
        i2 = tool(I/"duo-dynamic.py",I2)
        c01 = tool(C/"compare219.py",C01)
        proof = parent(i2)
        if args.parent:
            result = dict(status="PARENT_ONLY",parent=fingerprint(proof),proof=proof,**LIMITS)
        else:
            result = Batch().consume(inspect_batch,*args.sealed,proof,i2,c01)
        print(json.dumps(result,sort_keys=True,indent=2,allow_nan=False))
        return int(result["status"]=="HOLD_PNG_BYTES")
    except Exception as exc:
        print(json.dumps(dict(status="BLOCKED",error=str(exc),**LIMITS)),file=sys.stderr)
        return 1


if __name__=="__main__":
    sys.exit(main())
