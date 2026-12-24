"""220 GI and 221 GC3. Frozen G3 inplace adapter and GP219-R2 command receipts."""
from pathlib import Path
import hashlib
import json
import math
import re
import struct
import zlib
import numpy as np
from verify import check, digest, read_json
from gp import TICKS as SHOTS, SIZES

PLANES=("A-E","G-E","A-C","G-C")
LIBS=("hardware","daylight","clear_dusk","nocturnal","night")
HERE=Path(__file__).resolve().parent
PINS={
    "gi.json":"67406e9268279472ba5ea6cf12cab04763502311b99ccee8fc6ed6b19a28bab0",
    "gi_deltas.json":"f0472bd6157693b39eb949937644ddc38b2815c0392da0ef6d6a64806af1647e",
    "gi_production.json":"3779453026c4a6e35b387f5ee7e89f0759f7e298ddd748d44941ea87c701de37",
    "inplace.py":"256146fcd1f1c0ecaa676e264117d6fd8bcd593cf69e31b5eb44a3e4620be216",
    "patch.py":"512588b4aed75e7462d78adf339f1eb8fa837fb55f8fd3dd43a3f7e14014eee2"
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


GC3_PINS={'gc3.json': '0d60f2a8e4e3d47e698d778be1fe552c133e5c49c116b7b3168454dbd926679a', 'gc3_deltas.json': 'c02e8899795e97b255f583152d7596518fd1f6bf71960be585e17cbdc837c234', 'gc3_production.json': '6051415c853f9450020ff33f1b0b50eeff86a43e77433033720fccdd48c1f9b6', 'patch.py': 'a8d0bdc563be49d842976eba214eb89d2ebdbc89d834718cb3a935012917f9c2', 'probe.py': '8cceaeb3cdcbb1e464d8523fc5ff75eb90eee4103bbdcb37ea2d7528789d1a2b'}
BUILDS={"GI":220,"GC3":221}
SOURCES={"GI":PINS,"GC3":GC3_PINS}


def pinned(path,name,pins):
    check(not path.is_symlink() and path.is_file(), "missing frozen GI input "+name)
    data=path.read_bytes()
    check(sha(data)==pins[name], "source family mismatch "+name)
    return data


def family(registry=None,deltas=None,g3=None,variant="GI"):
    pins=SOURCES[variant]
    name=variant.lower()
    if g3:
        for key in pins:
            pinned(g3/key,key,pins)
    table=json.loads(pinned(registry or HERE/(name+".json"),name+".json",pins))
    spec=json.loads(pinned(deltas or HERE/(name+"_deltas.json"),name+"_deltas.json",pins))
    prod=json.loads(pinned(HERE/(name+"_production.json"),name+"_production.json",pins))
    adapter="probe.py" if variant=="GC3" else "inplace.py"
    check(spec["adapter_sha256"]==pins[adapter] and (variant=="GC3" or prod["inplace"]==pins[adapter]) and
          prod["patch"]==pins["patch.py"] and set(spec["edits"])==set(table)==set(PLANES) and
          len({h for row in table.values() for h in row.values()})==20,"incomplete source family")
    check(all(sha(text.encode())==h for h,text in spec["lines"].items()),"delta line hash")
    return table,spec,prod["production"]


def variant_of(table):
    for key,pins in SOURCES.items():
        file=key.lower()+".json"
        if table==json.loads(pinned(HERE/file,file,pins)):
            return key
    raise ValueError("unknown diagnostic table")


def assemble(src, lib, plane, family_data):
    table,spec,prod=family_data
    key=str(lib)
    check(plane in PLANES and key in table[plane] and sha(src)==prod["A"][key],"wrong A1 / GI plane")
    lines=src.decode().splitlines(True)
    for i,j,token in reversed(spec["edits"][plane][key]):
        check(0<=i<=j<=len(lines),"bad GI span")
        lines[i:j]=[spec["lines"][token]]
    result="".join(lines).encode()
    check(sha(result)==table[plane][key] and result.count(b"Bounce scene_ray(")==1 and
          b"struct G3Observation {" in result and b"g3_glass_ray(" not in result,"GI output drift")
    return result


def prove(a1, family_data):
    for lib,name in enumerate(LIBS,1):
        src=(a1/(name+".metal")).read_bytes()
        for plane in PLANES:
            assemble(src,lib,plane,family_data)
    return family_data[0]


def words(path,plane,table):
    with path.open("rb") as stream:
        line=stream.readline(512)
    tag,w,h,serial,sid,p,t,lib,hsh,res,nora,cold,run=line.decode("ascii").split()
    w,h,serial,sid,p=map(int,(w,h,serial,sid,p))
    check(tag=="GP219v1" and line.endswith(b"\n") and (w,h) in SIZES.values() and
          lib in ("1","2","3","4") and hsh==table[plane][lib] and
          serial>0 and 0<=p<4 and math.isfinite(float(t)) and nora in ("0","1") and
          cold=="0" and re.fullmatch("[0-9a-f]{16}",res) and re.fullmatch("[A-Za-z0-9-]{1,48}",run)
          and path.stat().st_size==len(line)+w*h*8+4,f"wrong GI plane, library or wire size {path}")
    a=np.memmap(path,mode="r",offset=len(line),dtype="<u4",shape=(h,w,2))
    crc=zlib.crc32(a)
    with path.open("rb") as stream:
        stream.seek(len(line)+w*h*8)
        check(stream.read()==struct.pack("<I",crc),f"GI CRC {path}")
    meta=dict(variant=variant_of(table),run=run,plane=plane,w=w,h=h,serial=serial,shot=sid,period=p,t=t,
              library=lib,library_sha256=hsh,resources=res,nora=int(nora),cold=0)
    return a,meta,crc


# Frozen G1 R2 command-stamp checks, adapted to local per-run tables and pinned GI only.
def fingerprint(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def numbers(values, length):
    return (type(values) is list and len(values)==length and
            all(type(x) is int and 0<=x<2**32 for x in values))


def pass_evidence(state,g):
    """G1 220 shadow, foliage cache inputs and mirror. No fabricated producer tokens."""
    keys={"shadow","mirror","foliage"}
    check(keys<=set(state),"incomplete per-pass evidence")
    direct=state["period"] in (0,1)
    for key,required in (("shadow",direct),("mirror",state["planar"])):
        tap=state[key]
        check((tap is not None)==required,"missing or unexpected "+key)
        if not required:
            continue
        check(tap["generation"]==state["trace"]["generation"] and
              numbers(tap["globals"],192),"wrong trace or uniforms for "+key)
        bit=tap["globals"]
        if key=="shadow":
            check(bit==state["globals"],"shadow globals differ")
        else:
            m=struct.unpack("<192f",struct.pack("<192I",*bit))
            vp=np.array(g[:16],dtype="<f4")
            vp[12:16]+=np.float32(-2*g[85])*vp[4:8]
            vp[4:8]*=-1
            check(np.array_equal(vp,m[:16]),"wrong mirror VP")
            check(all(math.isfinite(x) for x in m) and m[87]==1 and
                  all(bit[j]==state["globals"][j] for j in range(32,192) if j not in (81,87)) and
                  m[81]==struct.unpack("<f",struct.pack("<f",-2*g[85]-g[81]))[0],
                  "mirror origin, eye or shared globals mismatch")
    leaf=state["foliage"]
    check((leaf is not None)==direct,"missing or unexpected foliage state")
    if direct:
        pages=dict(state["active"])
        casters=leaf["casters"]
        check(leaf["center"]==state["globals"][188:192] and leaf["trees"]==state["world"][1]
              and leaf["specialized"] is state["selection"][0] and leaf["clear"] is state["selection"][1]
              and len({k for k,v in casters})==len(casters) and
              all(k in pages and pages[k]==v for k,v in casters),"stale foliage key or caster")
    return True


RASTER="37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd"
POST="799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9"
ALL_LIBS=("apple",)+LIBS


def seal(lab):
    """Recompute the C03 selector including unloaded libraries in actual enum order."""
    check(not {"period_mask","revoked_mask","policy","slot_owners"}.intersection(lab),
          "unsupported policy extension on historical C03 seal")
    check(type(lab.get("libs")) is dict and all(type(lab["libs"].get(k)) is dict for k in ALL_LIBS),
          "malformed C03 library rows")
    fields=[lab["requested"],lab["actual"]]
    for key in ALL_LIBS:
        fields.extend(lab["libs"][key][k] for k in ("origin","sha256","note"))
    fields.append(lab["resources"])
    if "seal_version" in lab or "content" in lab:
        check(type(lab.get("seal_version")) is int and lab["seal_version"]==2 and
              re.fullmatch("[0-9a-f]{16}",lab.get("content","")),"invalid C03 v2 content")
        fields.append(lab["content"])
    result=0xcbf29ce484222325
    for field in fields:
        for byte in field.encode()+b"\xff":
            result=((result^byte)*0x100000001b3)&0xffffffffffffffff
    return f"{result:016x}"


def check_lab(receipt,meta,lib,town,table):
    lab=receipt["lab"]
    check(lab["actual"]==lab["requested"]=="GP" and lab["partial"]=="" and
          lab["resources"]==meta["resources"] and lab["post"]==POST and set(lab["libs"])==set(ALL_LIBS)
          and receipt["seal"]==lab["seal"]==seal(lab),"wrong C03 seal or selection")
    libs=lab["libs"]
    mixed=town==5
    check(libs["nocturnal"]["loaded"] != libs["night"]["loaded"],"night PSO exclusivity")
    for pos,name in enumerate(ALL_LIBS):
        row=libs[name]
        check(type(row["id"]) is int and row["id"]==pos and type(row["loaded"]) is bool
              and isinstance(row["note"],str),"bad C03 row")
        if row["loaded"]:
            h=table[meta["plane"]][str(pos)] if pos else RASTER
            check(row["origin"]==("GP" if pos else "A") and row["sha256"]==h
                  and row["note"]=="","non-family library")
        else:
            check(pos not in (0,1,2,3,lib,town) and row["origin"]=="-" and not row["sha256"]
                  and (not row["note"] or (pos==4 and libs["night"]["loaded"])),
                  "missing or silently substituted library")
    if mixed:
        check(lib==1 and not libs["nocturnal"]["loaded"] and libs["night"]["loaded"],
              "mixed night with nocturnal loaded")


# world/lighting/period.rs unit sun via binary32 normalize, including zero-power night.
SUN_BITS=((1057446787,1061530166,1052015108,1065353216),
          (3201544180,1041570300,3211139148,1047904911),
          (3196861662,3172341686,3212183547,0),
          (3201544180,1041570300,3211139148,0))


def observed_visibility(bits):
    from selection import METRES
    allowed=[struct.unpack("<I",struct.pack("<f",x))[0] for x in METRES]
    check(bits[176] in allowed,"invalid Globals visibility")
    return allowed.index(bits[176])


def select(state,lab,row):
    p,q=state["period"],state["quality"]
    bits=state["globals"]
    check(type(p) is int and p in range(4) and type(q) is int and q in (1,2)
          and row["weather"]=="0" and numbers(bits,192),"unsupported selection")
    check(tuple(bits[88:92])==SUN_BITS[p] and bits[168]==bits[87]==0 and
          bits[183]==(0x41b80000 if p==2 else 0) and bits[177]==(0x3f800000 if p==2 else 0) and
          bits[172]==bits[173]==0x3f800000,"sun, climate, atmosphere, optics or canopy drift")
    day=q==1 and p<2
    vis=observed_visibility(bits)
    clear=day and p==1 and vis==0
    night=q==1 and p==3
    from selection import library_for, loaded
    full=loaded(lab)
    if night:
        check(full is not None and lab["libs"].get("night",{}).get("loaded") is (not full),
              "night PSO missing or both loaded")
    mixed=night and not full
    expected=[day,clear,night and full,mixed]
    lib=library_for(p,q,int(row["weather"]),full,vis)
    town=5 if mixed else lib
    check(type(state["selection"]) is list and all(type(v) is bool for v in state["selection"]) and
          state["selection"]==expected and state["library"]==lib and state["town"]==town,
          "wrong period, mixed town or specialization")
    return lib,town


def installed_content(state,lab):
    inst=state["sources"]["installed"]
    check(type(lab.get("seal_version")) is int and lab["seal_version"]==2 and
          isinstance(lab.get("content"),str) and re.fullmatch("[0-9a-f]{16}",lab["content"]) and
          inst["resources"]==lab["resources"] and inst["content"]==lab["content"],
          "wrong installed resource or content digest")


def epoch(*records):
    """Check declared epoch observations only. Absence is never proof of a normal path."""
    declared=[]
    for obj in records:
        if not {"epoch_id","cb_epoch","fallback_reason"}.intersection(obj):
            continue
        value=obj.get("epoch_id")
        reason=obj.get("fallback_reason")
        callback=obj.get("cb_epoch")
        check(type(value) is int and 0<value<2**64 and reason in ("None","none","Normal")
              and (type(callback) is int and callback==value),
              "fault, fallback, partial or stale callback epoch")
        declared.append((value,reason,callback))
    check(len(set(declared))<=1,"conflicting recorded epochs")
    return declared[0] if declared else None


def globals_check(state,w,h):
    check(numbers(state["globals"],192) and numbers([state["camera"]],1),"missing camera or Globals")
    g=struct.unpack("<192f",struct.pack("<192I",*state["globals"]))
    check(all(math.isfinite(v) for v in g) and g[112:114]==(w,h) and state["camera"]==0
          and g[103]<=.5 and g[150]>=-5. and g[119]==0 and g[172]==1 and g[87]==0 and g[182]==0,
          "wrong camera, quality, RT or replay marker")
    return g


def check_receipt(path, meta, row, arm, table):
    receipt=read_json(path.with_suffix('.gp219.json'))
    check(receipt['schema']=='GP219-R2' and receipt['same_command'] is True
          and receipt['cold'] is bool(meta['cold']) and numbers([receipt['payload_crc32']],1)
          and re.fullmatch('[0-9a-f]{16}',receipt['seal'])
          and all(receipt[k]==meta[k] for k in ('run','plane','variant','resources','library_sha256','serial','shot')),
          'missing or mismatched GP receipt')
    state=receipt['inputs']
    epoch(receipt,state)
    lib=int(meta['library'])
    town=state['town']
    check_lab(receipt,meta,lib,town,table)
    if meta['variant']=='GC3':
        installed_content(state,receipt['lab'])
    period=meta["period"]
    check(state["period"]==period and state["quality"]==int(row["quality"]) and
          (lib,town)==select(state,receipt["lab"],row) and
          receipt["town_sha256"]==table[meta["plane"]][str(town)],"wrong selected library")
    mixed=town==5
    check(type(state['planar']) is bool and str(int(state['planar']))==arm['planar'] and
          state['uploads']==[int(arm['uploads']),int(arm['charged'])], 'mismatched planar/stream submissions')
    g=globals_check(state,meta["w"],meta["h"])
    check(all(abs(g[84+i]-float(row[k]))<=.00051 for i,k in enumerate(("x","y","z"))),
          "wrong camera origin")
    trace=state['trace']
    check(type(trace['generation']) is int and trace['generation']>0
          and len(trace['city'])==5 and all(numbers(c,3) for c in trace['city'])
          and sum(c[0] for c in trace['city'])>0 and numbers(trace['vehicle'],2)
          and numbers(trace['terrain'],3) and trace['terrain'][0]>0
          and numbers(state['world'],5) and numbers(state['land'],3)
          and state['city'] and len(state['aircraft'])==5
          and all(numbers(c,3) for c in state['city']+state['aircraft'])
          and numbers(state['traffic'],2), 'missing Trace, AS, material, world or page identity')
    ids=[key for key,_ in state['active']]
    check(ids==sorted(set(ids)) and numbers(ids,len(ids))
          and all(numbers(c,3) for _,c in state['active']), 'duplicate/invalid streamed page')
    check((not mixed or (lib==1 and state['town']==5)) and
          (period!=2 or (lib==1 and town==1)), "invalid GI town override")
    check(type(state['camera']) is int and type(state['library']) is int and
          type(state['town']) is int and numbers(state['uploads'],2),"invalid selectors")
    return receipt,state,g


def summary(lab):
    parts=[f"Duo219 requested={lab['requested']} actual={lab['actual']}"]
    for name in LIBS:
        item=lab["libs"][name]
        suffix="/"+item["note"] if item["note"] else ""
        parts.append(f"{name}={item['origin']}:{item['sha256'] or '-'}{suffix}")
    parts.extend(["apple="+RASTER,"post="+POST,"res="+lab["resources"],"table=on"])
    return " ".join(parts)


def validate(path, meta, table, tables, app, log=None):
    serial, shot, period, clock = (meta[k] for k in ('serial','shot','period','t'))
    extra = path.parent.name == 'GP-East'
    cold = bool(meta['cold'])
    check((path.parent.name == 'warmup') == cold, 'warmup directory mismatch')
    flight, route, trace = tables
    check(0 < serial <= min(len(flight),len(route)), 'missing frame')
    check(all(x['interrupted']=='0' and x['status']=='4' and x['rt']=='1' for x in flight),
          'invalid command or interrupted run')
    row, arm = flight[serial-1], route[serial-1]
    check(len(flight)==len(route) and (not cold or serial==len(route)==1),'partial flight or wrong cold serial')
    check(int(row['id']) == shot and int(row['period']) == period and row['t'] == clock,
          'frame stamp mismatch')
    check(row['status']=='4' and row['rt']=='1' and all(row[k]=='0' for k in
          ('interrupted','low_power','mist_test','full_mirror','weather')), 'failed frame or override')
    q = int(row['quality'])
    check((meta['w'],meta['h']) == SIZES[q] == (int(row['w']),int(row['h'])) and
          (row['out_w'],row['out_h'],row['fx']) == (str(SIZES[2][0]),str(SIZES[2][1]),str(int(q==1))), 'wrong quality or size')
    receipt, state, globals_f32 = check_receipt(path, meta, row, arm, table)
    if log is not None:
        lab=receipt["lab"]
        check(lab["table"]=="on" and log==summary(lab),"C03 launch log differs from receipt")
        check(meta["variant"]!="GC3" or lab.get("seal_version")==2,"221 requires C03 v2")
    check(int(arm['serial']) == serial and all(arm[k] == 'GP' for k in ('requested','actual','arm','library_origin'))
          and all(arm[k] == meta[k] for k in ('library','library_sha256','resources')), 'stale route, arm or resource')
    if app is not None:
        check(fingerprint(app["lab"])==fingerprint(receipt["lab"]),"app and command lab mismatch")
    if meta['nora']:
        check(period in (0,1) and row['weather']=='0','Nora period/weather')
        check(len(trace) == len(flight) == 690 and 1 <= shot <= 5, 'incomplete Nora run')
        trace = trace[serial-1]
        check(int(trace['serial']) == serial and trace['t'] == clock and int(trace['id']) == shot
              and trace['aircraft'] == 'Arc07' and int(trace['shot']) == int(not extra)
              and abs(float(clock)-(serial-61)/30.) < .00001, 'wrong Nora snapshot')
        check(trace['planar']==arm['planar'] and trace['uploads']==arm['uploads']
              and trace['charged_bytes']==arm['charged'], 'telemetry/route mismatch')
        for j, field in enumerate(('cx','cy','cz')):
            expected = struct.unpack('<f',struct.pack('<f',globals_f32[84+j]+globals_f32[80+j]))[0]
            check(abs(float(trace[field])-expected)<=.00051, 'Nora camera does not match Globals')
        if extra:
            check(550 <= serial < 580 and serial != 565 and shot == 4, 'not an east window pose')
            stem = f'frame-{serial:04}'
        else:
            check(serial == 61 + SHOTS[shot-1], 'wrong Nora capture')
            stem = f'Nora-{shot:02}'
        check(str(app['build'])==str(BUILDS[meta['variant']]) and app['run'] == meta['run'] and app['mode'] == 'nora-photos'
              and app['lab']==receipt['lab'] and app['lab']['resources'] == meta['resources']
              and app['lab']['actual']=='GP' and app['lab']['partial']==''
              and app['lab']['seal']==receipt['seal'] and app['quality']==q and app['period']==period,
              'wrong Nora run')
        active = [v for v in app['lab']['libs'].values() if v['id']==int(meta['library'])]
        check(len(active)==1 and active[0]['loaded'] is True and active[0]['origin']=='GP'
              and active[0]['sha256']==meta['library_sha256'] and not active[0]['note'],
              'wrong active Nora library')
    else:
        check(not extra and 1 <= shot <= 56 and (shot-1)//14 == period and row['streaming']=='0',
              'wrong survey or unsettled scene')
        stem = f'{shot:02}'
    check(stem == path.stem, 'filename mismatch')
    if not extra:
        with path.with_suffix('.png').open('rb') as f:
            prefix = f.read(24)
        check(prefix[:8] == b'\x89PNG\r\n\x1a\n' and struct.unpack('>II',prefix[16:]) == SIZES[2],
              'missing or wrong full-size capture')
    if meta["variant"]=="GC3":
        from gc3_sources import validate_sources
        validate_sources(state)
    else:
        check("sources" not in state,"unrecognized 220 producer evidence")
    return dict(meta, visibility=observed_visibility(state["globals"]), scene_snapshot_id=state.get("scene_snapshot_id"), recorded_epoch=epoch(receipt,state), content=receipt["lab"].get("content"),limits=[sum(v[0] for v in state["trace"]["city"]),state["trace"]["terrain"][0],state["trace"].get("vehicle_triangles")],
                installed_serial=state.get("sources",{}).get("installed",{}).get("serial"),
                fallback_note=receipt["lab"]["libs"]["nocturnal"]["note"],
                sources_sha256=fingerprint(state["sources"]) if "sources" in state else None,
                pass_evidence=pass_evidence(state,globals_f32), quality=q, planar=arm['planar'], streaming=row['streaming'],
                payload_crc32=receipt['payload_crc32'], seal=receipt['seal'],
                town=state['town'], town_sha256=receipt['town_sha256'],
                trace_generation=state['trace']['generation'], inputs_sha256=fingerprint(state),
                status='DIAGNOSTIC_ONLY')


