"""R7 independent integer MRT source and offline negative controls. No host install."""
from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
import re
import struct
import zlib

import numpy as np

import binding
import mirror
import payload
import read_id
from hit_guard import require
from joint import context, fingerprint, scope

one = payload.one
POINT = dict(first=1,late=2,early=3,leader=4,divergent=5,forced_share=13)
VALUE_SHA = "9ae172654f66d140df30a5f586d557d8311d1c85d6daa94027bcfe2552408825"


def _city_guards(s,arm):
    """Preserve both actual source/city predicates. Each has one registered site."""
    if arm not in ("late_rgb","late_control","simd_coalesce"):
        require("gp.first != gp.city" not in s and "gp.last != gp.city" not in s,
                "unexpected private guard")
        return s
    for field,num,flag,phase in (("first",1,16,11),("last",2 if arm=="late_rgb" else 1,32,12)):
        mismatch = f"gp.{field} != gp.city"
        require(s.count(mismatch)==1,"missing or repeated city guard")
        test = f"if (gp.n != {num}u || {mismatch})"
        old = test + " { gp.code = 0x07000000u; }"
        # Persist the rejection for both positive and fault captures. Continue
        # observing terrain only for the isolated, in-range, registered swap.
        point = "2u" if num==2 else "gp.point"
        new = test + " {"+f"""
                if ({mismatch}) {{ gp.cityFlags |= {flag}u; }}
                if (gp.n != {num}u || gp.reason != 1u || gp.stage != {point} ||
                    gp.city != gp.raw || !f3_injected(gp.raw, gp.{field}, {point})) {{
                    f3_fail(gp, gp.n != {num}u ? 3u : 9u, {phase}u);
                }}
            }}"""
        s = one(s,old,new)
    return s


def source(src,arm,fault=None,seed=None):
    """Diagnostic-only variant. All four render targets must be RGBA32Uint."""
    require(seed is None or type(seed) is int and 0<=seed<1<<32,"wrong mirror seed")
    s = payload._instrument(payload.P["diagnostic"](src,arm),arm,fault)
    code = payload.P["checked"](Path(__file__).with_name("value.metal"),VALUE_SHA)
    code = one(code,"F3_SEED",str(seed or 0)+"u")
    code = one(code,"F3_FAULT",str(POINT.get(fault,0))+"u")
    require(code.count("F3_KEYED")==2,"keyed guard drift")
    code = code.replace("F3_KEYED","false" if seed is None else "true")
    shared = 13 if fault=="forced_share" else 4
    s = one(s,"uint bound; float reach; };","uint bound; float reach; uint reason; uint stage; uint point; uint cityFlags; metal::uint4 firstValue; metal::uint4 lastValue; };")
    s = one(s,payload._READER,"")
    s = one(s,payload.block(s,"inline metal::float4 gp219_pack("),code)
    require(s.count("device type_15 const& surfaceColors")==src.count("device type_15 const& surfaceColors") + (0 if arm=="off" else 1) + int(arm in ("simd_coalesce","late_control","late_rgb")) + int(arm=="late_rgb"),"surface argument drift")
    s = s.replace("device type_15 const& surfaceColors","device F3Rows const& surfaceColors")
    s = one(s,"metal::float4 _e4 = surfaceColors[static_cast<uint>(index_2)];",
            "metal::float4 _e4 = f3_restore(surfaceColors[static_cast<uint>(index_2)], static_cast<uint>(index_2));")
    if arm=="simd_coalesce":
        s = one(s,"        metal::float4 leader = {};","        metal::uint4 leader = {};")
        s = one(s,"            if (!(leader.w < 0.5)) {\n                decoded = f3_decode_oct(leader.w);",
                "            const float weight = leaderSource == 0xffffffffu ? 0.0f : f3_restore(leader, f3_decode_key(gp.raw, leaderSource, "+str(shared)+"u)).w;\n            if (!(weight < 0.5)) {\n                decoded = f3_decode_oct(weight);")
        s = one(s,"simd_broadcast_first(leader), source}, 0u)","simd_broadcast_first(leader), source}, "+str(shared)+"u)")
    for index,stage,inject,n in reversed((
        ("static_cast<uint>(_e39.y)",6,False,1),
        ("cityID",{"late_rgb":1,"late_control":3,"simd_coalesce":5}.get(arm),fault in ("first","early","divergent"),1),
        ("cityID",2,fault=="late",3 if arm=="late_rgb" else 0))):
        if stage is None or n==0:
            continue
        old = payload._load(index,inject,int(stage==2))
        require(s.count(old)==n,"unregistered observation")
        s = s.replace(old,payload._load(index,inject,stage))
    s = _city_guards(s,arm)
    # Preserve first-cause attribution even when a later hit or secondary
    # error would otherwise overwrite it. Multiple faults still invalidate.
    s = one(s, "inline void m5_begin(thread GP219& gp, bool water) {", """
inline void f3_fail(thread GP219& gp, uint why, uint phase) {
    if (gp.reason == 0u) { gp.reason = why; gp.stage = phase; }
    gp.code = 0x07000000u;
}
inline void m5_begin(thread GP219& gp, bool water) {
    if (gp.code != 0u) { f3_fail(gp, 4u, 7u); }""")
    lines = s.splitlines(keepends=True)
    for i,line in enumerate(lines):
        if "gp.code = 0x07000000u;" not in line:
            continue
        previous = lines[i-1]
        if "gp.reason = why" in previous or "} else {" in previous:
            continue
        if "gp.candidate >" in previous:
            why,phase = 5,8
        elif "gp.raw >" in previous:
            why,phase = 6,9
        elif "finalKind ==" in previous:
            why,phase = 7,10
        elif "localHit.color" in previous:
            why,phase = 8,shared
        elif "if (gp.n !=" in line:
            why,phase = 3,11 if "m5_keep(" in previous else 12
        else:
            raise ValueError("unknown fault path")
        lines[i] = line.replace("gp.code = 0x07000000u;",f"f3_fail(gp, {why}u, {phase}u);")
    s = "".join(lines)
    names = set(re.findall(r"return (\w+) \{ gp219_pack",s))
    require(len(names)==11,"unexpected replay outputs")
    for name in names:
        s = one(s,"fragment "+name+" ","fragment F3ValueOutput ")
    s,total = re.subn(r"return \w+ \{ gp219_pack\(gp, g.direction.w, g.origin.w, .*?\) \};",
                      "return f3_output(gp, g.direction.w, g.origin.w);",s)
    require(total==24 and "gp219_pack" not in s and "type_15 const& surfaceColors" not in s
            and s.count("page[j], j")==1 and s.count("page[")==1 and s.count("surfaceColors[")==1,
            "unregistered entry or load")
    return s


def verify_source(src,arm,text,fault=None,seed=None):
    require(text==source(src,arm,fault,seed),"unregistered integer replay")
    return sha256(text.encode()).hexdigest()


@dataclass(frozen=True)
class Plan:
    # Flat storage indices in active-lane order, first element is the elected leader.
    groups: tuple
    expected: np.ndarray
    digest: str


def plan_digest(t,arm,run,fault,groups,expected):
    return fingerprint(["F3-plan-v2",scope(t),arm,run,fault,groups,expected.shape,
                        sha256(expected.tobytes()).hexdigest()])


def targets(t,city,arm,fault,groups):
    """Compute the complete domain, including material rejection and hidden cities."""
    require(fault is None or fault in payload.FAULTS.get(arm,()),"unknown fault")
    site = (city[...,0]>>24)&7
    raw = t.raw&0xffffff
    glass = ((site==1)|(site==2)) & (t.raw!=0)
    pair = glass & ((raw==37)|(raw==63))
    stage = np.where(t.raw!=0,6,0).astype("<u4")
    dest = raw.copy()
    mask = np.zeros_like(glass)
    require(type(groups) is tuple,"missing active lane register")
    if arm=="simd_coalesce":
        covered = set()
        for group in groups:
            require(type(group) is tuple and group and all(type(i) is int and 0<=i<glass.size
                    and glass.flat[i] for i in group) and len(set(group))==len(group)
                    and covered.isdisjoint(group),"invalid or repeated active lane")
            covered.update(group)
            leader = raw.flat[group[0]]
            shared = all(raw.flat[i]==leader for i in group)
            for i in group:
                stage.flat[i] = 13 if fault=="forced_share" else (4 if shared else 5)
                if fault=="forced_share" and raw.flat[i]!=leader:
                    require(pair.flat[i] and leader in (37,63),"forced share outside twin fixture")
                    mask.flat[i] = True
                    dest.flat[i] = leader
                elif pair.flat[i] and ((shared and fault=="leader") or
                                       (not shared and fault=="divergent")):
                    mask.flat[i] = True
        require(covered==set(np.flatnonzero(glass)),"incomplete active groups")
    else:
        require(not groups,"unexpected SIMD schedule")
        if arm in ("late_rgb","late_control"):
            stage[glass] = 1 if arm=="late_rgb" else 3
            if fault:
                mask = pair & ((city[...,1]!=0) if fault=="late" else True)
    if fault and fault!="forced_share":
        dest[mask] ^= 26
    require(not fault or mask.any(),"fault has no target")
    return mask,dest,stage


def check_words(words,t,planes,arm,run,fault,plan,table,image=None):
    gp,city,loads,reads = planes
    rows = table.rows(t)
    if fault:
        table.verify(t)
    require(type(plan) is Plan and isinstance(plan.expected,np.ndarray)
            and plan.expected.dtype==np.dtype(bool) and plan.expected.shape==t.raw.shape
            and plan.digest==plan_digest(t,arm,run,fault,plan.groups,plan.expected),"unregistered mask")
    expected,dest,point = targets(t,city,arm,fault,plan.groups)
    require(np.array_equal(expected,plan.expected),"incomplete or extra target mask")
    require(words.dtype==np.dtype("<u4") and words.shape==t.raw.shape+(16,),"wrong value layout")
    count = (loads[...,0]>>24)&15
    raw = t.raw&0xffffff
    first = raw if fault=="late" else dest
    last = np.where((count==2)&(fault!="late"),raw,dest)
    site = (city[...,0]>>24)&7
    valid = count>0
    tag = (np.uint32(0xd7000000) | (site<<20) | (count<<16) | (point<<12) |
           np.where(expected, (POINT.get(fault,0)<<8)|1,0).astype("<u4"))
    accepted = city[...,1] != 0
    tag |= np.where(accepted & (first!=raw),16,0).astype("<u4")
    tag |= np.where(accepted & (last!=raw),32,0).astype("<u4")
    def check(actual,reference,reason):
        bad = actual!=reference
        if bad.any():
            y,x = np.argwhere(bad)[:,:2][0]
            raise ValueError(f"{reason} at {x},{y}")
    # Check both loads before interpreting any negative-control event. Integer
    # witness values retain all four words including signed zero and payload bits.
    observations = {}
    changed = np.zeros_like(expected)
    for col,ids,name in ((8,first,"first"),(12,last,"last")):
        value = words[...,col:col+4]
        if image is not None:
            # Lookup by data, independent of both reported source fields.
            # Include every read, not just the planned injection pixels.
            found = mirror.reverse(image,value[valid],ids[valid])
            delta = np.zeros_like(expected)
            delta[valid] = found != raw[valid]
            # One observation is also the last. A first-only swap on a
            # double-read pixel must leave the second observation unchanged.
            if name=="first":
                wanted = expected & (fault!="late")
            else:
                wanted = expected & ((count==1) | (fault=="late"))
            check(delta,wanted,name+" unexpected keyed change set")
            changed |= delta
            observations[name] = int(delta.sum())
        reference = image if image is not None else rows
        check(value,np.where(valid[...,None],reference[ids],0),name+" payload")
    check(words[...,0],tag,"wrong first error, stage, count or other fault")
    check(words[...,1],raw,"wrong latched raw")
    check(words[...,2],first,"wrong first source")
    check(words[...,3],last,"wrong last source")
    check(words[...,4],np.where(valid,16*t.triangles,0),"wrong effective bound")
    check(words[...,5],city[...,1],"wrong accepted distance")
    check(words[...,6:8],gp,"wrong winner or final distance")
    if image is not None:
        check(changed,expected,"wrong union of keyed changes")
    return dict(address_proven=False,release_approved=False,diagnostic_only=True,
                read_point=fault,logical_pixels=int(expected.sum()),
                mirror_checked=image is not None,mirror_changed_pixels=int(changed.sum()),
                mirror_column_changes=observations,paired=False,control_verified=False,
                credited_pixels=0)


@dataclass(frozen=True)
class Capture:
    # Complete host bytes for one single-sample MRT invocation, never assembled
    # from separate draws. Four consecutive little-endian uint4s per pixel.
    record: dict
    data: bytes
    plan: Plan
    stamp: object = None


def header(t,arm,rec,serial,fault,plan,stamp):
    h,w = t.raw.shape
    key = fingerprint(asdict(stamp)) if stamp else "-"
    return (f"F3VALv2 {w} {h} {serial} {t.shot} {t.snapshot} {scope(t)} {arm} "
            f"{fault or '-'} {rec['run']} {rec['library_sha256']} {rec['common']['package']} "
            f"{plan.digest} {key}\n").encode("ascii")


def unpack(t,arm,cap,serial,fault):
    rec = cap.record
    data = cap.data
    prefix = header(t,arm,rec,serial,fault,cap.plan,cap.stamp)
    require(type(data) is bytes and len(data)==len(prefix)+64*t.raw.size+4
            and data.startswith(prefix) and sha256(data).hexdigest()==rec["files"][t.shot+".f3val"],
            "wrong value header, bytes or digest")
    body = memoryview(data)[len(prefix):-4]
    require(struct.pack("<I",zlib.crc32(body))==data[-4:],"wrong value CRC")
    return np.frombuffer(body,"<u4").reshape(t.raw.shape+(16,))


def check_capture(t,arm,cap,pages,ref,planes,table,fault,used):
    require(type(cap) is Capture and type(cap.plan) is Plan,"missing independent integer replay")
    rec,stamp = cap.record,cap.stamp
    run = rec["run"]
    package = rec["common"]["package"]
    require(type(run) is str and re.fullmatch("[A-Za-z0-9-]{1,48}",run)
            and re.fullmatch("[0-9a-f]{64}",package) and run not in used[0] and package not in used[1]
            and rec["arm"]==rec["requested"]=="GP" and rec["target_arm"]==arm
            and rec["payload"]=="F3-VAL" and rec.get("fault")==fault
            and type(rec["lib"]) is int and rec["lib"]==ref["lib"]
            and context(rec)==context(ref),"wrong value run, package or context")
    used[0].add(run)
    used[1].add(package)
    frame = rec["frames"][t.shot]
    t.verify(t.shot,t.snapshot,frame)
    require(all(type(frame["published"][k]) is int and frame["published"][k]==t.snapshot
                for k in read_id.EFFECTS),"mixed value publication")
    page = pages.get((run,t.shot))
    serial = pages[ref["run"],t.shot].serial
    require(type(page) is binding.Page,"missing value page")
    identity = page.verify(rec,t.shot,serial,t.snapshot)
    require(page.plan==cap.plan.digest and page.mirror==(fingerprint(asdict(stamp)) if stamp else ""),
            "unregistered active group plan or mirror")
    seed,image = None,None
    if stamp is not None:
        require(type(stamp) is mirror.Stamp and frame["mirror"]==asdict(stamp)
                and frame["original_sha256"]==t.table,"unattested mirror")
        actual,image = mirror.build(t,table,page,stamp.nonce,stamp.update)
        require(actual==stamp and identity==(t.triangles,t.order,stamp.digest,t.mapping),
                "stale or wrong mirror publication")
        seed = stamp.seed
    else:
        require(identity==t.identity and "mirror" not in frame,"wrong value page")
    original = (payload.P["D"]/"baseline/A1"/(read_id.LIBS[rec["lib"]-1]+".metal")).read_text()
    require(sha256(source(original,arm,fault,seed).encode()).hexdigest()==rec["library_sha256"],
            "wrong value shader")
    words = unpack(t,arm,cap,serial,fault)
    return check_words(words,t,planes,arm,run,fault,cap.plan,table,image)


def verify_fault(shot,snapshot,arm,runs,pages,truth,positive,control,fault,twins,*,
                 keyed_positive=None,keyed_control=None):
    """Credit only exact plain + keyed controls. No physical address claim."""
    require(fault in payload.FAULTS.get(arm,()) and type(positive) is Capture and type(control) is Capture
            and positive.stamp is control.stamp is None,"expected separate plain positive and fault")
    planes = {}
    binding.verify(shot,snapshot,arm,runs,pages,truth,_retain=planes)
    used = run_sets(runs,arm)
    ref = runs[arm][1][1]
    def inspect(cap,what):
        return check_capture(truth,arm,cap,pages,ref,planes[arm],twins,what,used)
    inspect(positive,None)
    plain = inspect(control,fault)
    require(positive.plan.groups==control.plan.groups,"plain active groups changed")
    if keyed_control is None and keyed_positive is None:
        return dict(plain,scope="plain guard only, identical material cannot distinguish rows")
    require(all(type(cap) is Capture and type(cap.stamp) is mirror.Stamp
                for cap in (keyed_positive,keyed_control)), "both keyed runs required")
    require(keyed_positive.stamp.nonce!=keyed_control.stamp.nonce and
            keyed_positive.stamp.seed!=keyed_control.stamp.seed and
            keyed_positive.stamp.digest!=keyed_control.stamp.digest,"reused mirror")
    inspect(keyed_positive,None)
    result = inspect(keyed_control,fault)
    require(positive.plan.groups==keyed_positive.plan.groups==keyed_control.plan.groups and
            np.array_equal(control.plan.expected,keyed_control.plan.expected) and
            result["mirror_changed_pixels"]==plain["logical_pixels"]>0,
            "different paired schedule or mask")
    return dict(result,paired=True,control_verified=True,
                credited_pixels=result["mirror_changed_pixels"],
                scope="registered keyed diagnostic payload only, ordinary address unobserved")


def run_sets(runs,arm):
    records = [r for k in ("off","split",arm) for _,r in runs[k]]
    return {r["run"] for r in records},{r["common"]["package"] for r in records}


def verify_mirror(shot,snapshot,arm,runs,pages,truth,cap,table):
    """A matched injection returns normally. Any error invalidates this replay."""
    require(type(cap) is Capture and type(cap.stamp) is mirror.Stamp,"missing keyed replay")
    fault = cap.record.get("fault")
    planes = {}
    binding.verify(shot,snapshot,arm,runs,pages,truth,_retain=planes)
    result = check_capture(truth,arm,cap,pages,runs[arm][1][1],planes[arm],table,fault,run_sets(runs,arm))
    return dict(result,scope="standalone integer mirror, no paired control credit")
