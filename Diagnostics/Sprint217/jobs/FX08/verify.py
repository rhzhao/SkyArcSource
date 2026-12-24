"""FX08 static checks, or a read-only check of one completed stock/run.py job."""
import csv
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import sys
import tempfile

import patch

HERE = Path(__file__).resolve().parent
STOCK = patch.SPRINT / "stock"
LAB = STOCK / "lab"
FX02 = patch.SPRINT / "jobs/FX02/patch.py"
NAMES = (patch.TRACE, patch.INPUTS, patch.SCENE, patch.REPLAY)
META = "id ms weather vis lib quality rep slot arm".split()
TABLE = {
    "00": ["0000", "0000"],
    "01": ["0110", "1001"],
    "10": ["1001", "0110"],
    "11": ["1111", "1111"],
}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_slots(slots, raw, mode, mask):
    require(mask in TABLE and slots, "missing or invalid mask/slots")
    count = {"time": 8, "stages": 4}.get(mode, 1)
    groups = {"stream": 1, "time": 16}.get(mode, 4)
    require(len(slots) % groups == 0 and len(raw) == count * len(slots), "incomplete slots")
    for i, slot in enumerate(slots):
        rep = (i % groups) // 4
        pos = (i % groups) % 4
        arm = slot["arm"]
        if mode != "stream":
            require(arm == ("ABBA" if rep % 2 == 0 else "BAAB")[pos], "arm order")
        require(arm in ("A","B") and (int(slot["rep"]),int(slot["slot"])) == (rep,pos), "slot index")
        require(slot["mask"] == mask and slot["selected"] == mask[int(arm == "B")], "stale binding")
        lo, hi = i * count + 1, (i + 1) * count
        require((int(slot["first_serial"]),int(slot["last_serial"])) == (lo,hi), "serial coverage")
        for serial in range(lo,hi+1):
            frame = raw[serial-1]
            require(int(frame["serial"]) == serial and all(slot[k] == frame[k] for k in META), "raw mapping")
            require(slot["sea"] == frame["sea"] and slot["skip"] == frame["skip"], "SEA mapping")
            if mode != "stream":
                require(frame["pending"] == "false", "unsettled geometry")
            require(float(frame["gpu_ms"]) > 0, "invalid GPU duration")
        first = slots[i - i % groups]
        require(all(first[k] == slot[k] for k in META[:6] + ["sea","skip"]), "pose or SEA differs within block")


def check_diff(diff, slots, mode):
    photos = mode in ("photo", "motion", "weather", "landing")
    require(len(diff) == (len(slots) if photos else 0), "incomplete diff evidence")
    for i, row in enumerate(diff):
        require(row["pair"] == ("AA","BB","AB","AB2")[i%4], "diff ordering")
        require(all(row[k] == slots[i][k] for k in META[:6]), "diff metadata")
        require(all(int(row[k]) == 0 for k in ("n","gt8","gt32","peak","alpha")), "RGBA alarm or unstable control")


def check_run(dst, mask):
    def rows(name):
        with (dst / name).open(newline="") as source:
            return list(csv.DictReader(source))
    manifest = json.loads((dst/"inputs.json").read_text())
    name, mode, quality, ids, *_ = manifest["spec"].split(":")
    require((dst/"ok").is_file() and manifest["aircraft"] == "Arc07", "need accepted Arc07 run")
    require(manifest["sources"] == manifest["control"], "mixed shaders")
    require(manifest["left_sea"] == manifest["right_sea"], "mixed SEA")
    log = (dst/"log").read_text()
    require("1 passed" in log and "IMAGE ALARM" not in log, "incomplete or alarmed run")
    require(f"FX08 M217_BOUND={mask} " in log, "wrong mask")
    require("build0_ms=" in log and "build1_ms=" in log and "upload0_ms=" in log and "upload1_ms=" in log, "missing construction telemetry")
    for period in ("Day","Dusk"):
        require(re.search(rf"FX08 period={period} [^\n]* lower=[1-9]\d* ", log), f"no {period} delta")
    grids = re.findall(r"FX08 unchanged_xyw_guard_tail=true grid0=([0-9a-f]{16}) grid1=([0-9a-f]{16})", log)
    require(len(grids)==1 and grids[0][0] != grids[0][1], "missing or identical grid IDs")
    slots = rows("bound217.csv")
    check_slots(slots, rows("raw.csv"), mode, mask)
    check_diff(rows("diff.csv"), slots, mode)
    require({int(r["id"]) for r in slots} == {int(i) for i in ids.split(",")}, "missing pose")
    require(all(r["quality"] == quality and int(r["sea"]) == manifest["left_sea"] for r in slots), "quality or SEA mismatch")
    require(quality != "2" or all(r["lib"] == "hardware" for r in slots), "q2 not hardware")
    return {"candidate": name, "mode": mode, "mask": mask, "slots": len(slots), "grids": grids[0],
            "binary": manifest["binary"], "scope":"slot and image metadata only, no ray or timing acceptance"}


def static():
    here = Path(tempfile.mkdtemp(prefix="checks-", dir=HERE))
    os.environ["TMPDIR"] = str(here)
    result = {"evidence": str(here), "inputs": {}, "negative": [], "masks": {}}
    def reject(name, fn):
        try:
            fn()
        except ValueError as exc:
            result["negative"].append([name,str(exc)])
        else:
            raise AssertionError("unexpected acceptance: " + name)
    fx = runpy.run_path(str(FX02))
    for protected in (LAB, STOCK/"frozen", STOCK/"proof", patch.ROOT/"Workspace"):
        reject(str(protected),lambda:patch.private_root(protected))
    work = here / "private"
    for name in NAMES:
        out = work / name
        out.parent.mkdir(parents=True,exist_ok=True)
        out.write_bytes((LAB/name).read_bytes())
        result["inputs"][name] = digest(out)
    reject("FX02 missing", lambda:patch.apply(work))
    result["fx02"] = fx["apply"](work)
    before = {name:(work/name).read_text() for name in NAMES}
    replay = work / patch.REPLAY
    replay.write_text(before[patch.REPLAY]+"// late drift\n")
    reject("last file mismatch",lambda:patch.apply(work))
    require(all((work/name).read_text()==before[name] for name in NAMES[:-1]),"premature write")
    replay.rename(here/"drift.rs")
    backup = here / "replay-input.rs"
    backup.write_text(before[patch.REPLAY])
    replay.symlink_to(backup)
    reject("linked file",lambda:patch.apply(work))
    replay.rename(here/"symlink.rs")
    os.link(backup,replay)
    reject("shared inode",lambda:patch.apply(work))
    replay.rename(here/"hardlink.rs")
    replay.write_text(before[patch.REPLAY])
    result["fx08"] = patch.apply(work)
    after = {name:(work/name).read_text() for name in NAMES}
    reject("second application",lambda:patch.apply(work))
    require(all((work/name).read_text()==after[name] for name in NAMES),"second pass mutation")
    (here/"fx08.diff").write_text("".join("".join(difflib.unified_diff(
        before[name].splitlines(True),after[name].splitlines(True),"fx02/"+name,"fx08/"+name)) for name in NAMES))
    def between(text, start, end):
        return text.split(start,1)[1].split(end,1)[0]
    t0, t1 = before[patch.TRACE],after[patch.TRACE]
    opts = "        let opt_in" + between(t0,"        let opt_in","        if enabled || audit")
    a = between(t0,"    pub fn sun_bounds(&self, blocks: &mut [[f32; 4]]) {","    fn add_terrain(")
    b = between(t1,"    fn sun_bounds217(&self, blocks: &mut [[f32; 4]], enabled: bool, audit: bool) {","    fn add_terrain(")
    require(a.replace(opts,"")==b, "FX02 projector changed")
    require(before[patch.INPUTS].split("    pub fn bind(")[1] == after[patch.INPUTS].split("    pub fn bind(")[1], "binding changed")
    sc = after[patch.SCENE]
    require(sc.index("b.add(&terrain, true)") < sc.index("b.bounds_pair217") < sc.index(".finish_fleet(") < sc.index("Inputs::new("),"construction order")
    require('assert!(!map && !quad && !arc49 && !s.arc49 && u.seat[2] >= -5.0, "expected Arc07")' in sc, "Arc07")
    old, new = before[patch.REPLAY],after[patch.REPLAY]
    loop = between(old,"let warm=if photos","                            if arm=='B'")
    require(loop in new and "cmd.wait_until_completed()" in loop, "measurement loop changed")
    require(new.index("let selected217=scene.select_bound217") < new.index("let begin=Instant::now()"), "switch in timing")
    require('Err(env::VarError::NotPresent) => "00".to_owned()' in new, "default")
    require('if compare217 && images.windows(2)' in new and 'panic!("FX08 IMAGE ALARM' in new, "image gate")
    for variant, index in (("AA", STOCK/"A1.sha256"), ("M03stable", STOCK/"proof/M03stable/SHA256SUMS")):
        result[variant] = {}
        for line in index.read_text().splitlines():
            wanted,name = line.split()
            source = STOCK/"proof"/variant/name
            require(digest(source)==wanted, str(source))
            if name.split(".")[0] in ("hardware","clear_dusk","daylight","nocturnal"):
                fn = between(source.read_text(),"float town_sun(","\n}")
                require(all(k in fn for k in ("].z;", "limits & 4095u", "limits >> 12u", "city_query(", "1150.0", "0.12")), "shader layout")
            result[variant][name] = wanted
    for mask in TABLE:
        slots, raw = [], []
        live, spare = 0, 1
        for rep, order in enumerate(("ABBA","BAAB","ABBA","BAAB")):
            for pos, arm in enumerate(order):
                requested = int(mask[int(arm=="B")])
                if live != requested:
                    live, spare = spare, live
                require(live == int(TABLE[mask][rep%2][pos]) and spare==1-live,"swap")
                slot = dict(id="27",ms="0",weather="0",vis="0",lib="hardware",quality="2",rep=rep,slot=pos,
                            arm=arm,mask=mask,selected=str(live),first_serial=len(raw)+1,last_serial=len(raw)+8,
                            sea="1",skip="0")
                slots.append(slot)
                for i in range(8):
                    raw.append(dict(slot,serial=len(raw)+1,pending="false",gpu_ms="1"))
        check_slots(slots,raw,"time",mask)
        result["masks"][mask] = "".join(s["selected"] for s in slots)
        slots[-1]["selected"] = str(1-live)
        reject("stale selection "+mask,lambda:check_slots(slots,raw,"time",mask))
    diff = [dict(slots[i],pair=k,n=0,gt8=0,gt32=0,peak=0,alpha=0) for i,k in enumerate(("AA","BB","AB","AB2"))]
    check_diff(diff,slots[:4],"photo")
    diff[-1]["alpha"]=1
    reject("alpha-only alarm",lambda:check_diff(diff,slots[:4],"photo"))
    require(all(digest(LAB/name)==result["inputs"][name] for name in NAMES),"stock/lab changed")
    result.update(scope="Python/static only, no compilation, GPU or image capture",fx02_sha=digest(FX02),patch_sha=digest(HERE/"patch.py"),verify_sha=digest(HERE/"verify.py"))
    (here/"checks.json").write_text(json.dumps(result,indent=2)+"\n")
    return result


if __name__ == "__main__":
    if len(sys.argv) == 1:
        print(json.dumps(static(), indent=2))
    elif len(sys.argv) == 3:
        print(json.dumps(check_run(Path(sys.argv[1]),sys.argv[2]), indent=2))
    else:
        raise SystemExit("python3 -B verify.py [RUN_DIR MASK]")
