"""Build 220 GI only. Frozen G3 inplace adapter and GP219-R2 command receipts."""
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


def pinned(path,name):
    check(not path.is_symlink() and path.is_file(), "missing frozen GI input "+name)
    data=path.read_bytes()
    check(sha(data)==PINS[name], "not GI inplace v1 "+name)
    return data


def family(registry=HERE/"gi.json", deltas=HERE/"gi_deltas.json", g3=None):
    if g3:
        for name in PINS:
            pinned(g3/name,name)
    table=json.loads(pinned(registry,"gi.json"))
    spec=json.loads(pinned(deltas,"gi_deltas.json"))
    prod=json.loads(pinned(HERE/"gi_production.json","gi_production.json"))
    check(spec["adapter_sha256"]==prod["inplace"]==PINS["inplace.py"] and
          prod["patch"]==PINS["patch.py"] and set(spec["edits"])==set(table)==set(PLANES) and
          len({h for row in table.values() for h in row.values()})==20,"incomplete GI family")
    check(all(sha(text.encode())==h for h,text in spec["lines"].items()),"GI line hash")
    return table,spec,prod["production"]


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
    meta=dict(variant="GI",run=run,plane=plane,w=w,h=h,serial=serial,shot=sid,period=p,t=t,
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
    fields=[lab["requested"],lab["actual"]]
    for key in ALL_LIBS:
        fields.extend(lab["libs"][key][k] for k in ("origin","sha256","note"))
    fields.append(lab["resources"])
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
    for pos,name in enumerate(ALL_LIBS):
        row=lab["libs"][name]
        check(row["id"]==pos and type(row["loaded"]) is bool and row["note"]=="","library fallback")
        if row["loaded"]:
            h=table[meta["plane"]][str(pos)] if pos else RASTER
            check(row["origin"]==("GP" if pos else "A") and row["sha256"]==h,"non-GI library")
        else:
            check(pos not in (0,1,lib,town) and row["origin"]=="-" and not row["sha256"],"missing GI library")


def check_receipt(path, meta, row, arm, table):
    receipt=read_json(path.with_suffix('.gp219.json'))
    check(receipt['schema']=='GP219-R2' and receipt['same_command'] is True
          and receipt['cold'] is bool(meta['cold']) and numbers([receipt['payload_crc32']],1)
          and re.fullmatch('[0-9a-f]{16}',receipt['seal'])
          and all(receipt[k]==meta[k] for k in ('run','plane','variant','resources','library_sha256','serial','shot')),
          'missing or mismatched GP receipt')
    state=receipt['inputs']
    lib=int(meta['library'])
    town=state['town']
    check_lab(receipt,meta,lib,town,table)
    selection=state['selection']
    check(len(selection)==4 and all(type(x) is bool for x in selection),'invalid library selector evidence')
    day,clear,night,mixed=selection
    period=meta['period']
    # Use the real Scene predicates and availability for this exact command.
    # A future q2 specialization must carry that gate and matching route SHA.
    check(state['period']==period and state['quality']==int(row['quality'])
          and (not day or period in (0,1)) and (not clear or (day and period==1 and row['weather']=='0'))
          and (not (night or mixed) or period==3) and not (night and mixed)
          and lib==state['library']==(4 if night else 3 if clear else 2 if day else 1)
          and town==(5 if mixed else lib) and receipt['town_sha256']==table[meta['plane']][str(town)],
          'wrong period, mixed town or specialization')
    check(type(state['planar']) is bool and str(int(state['planar']))==arm['planar'] and
          state['uploads']==[int(arm['uploads']),int(arm['charged'])], 'mismatched planar/stream submissions')
    check(numbers(state['globals'],192) and numbers([state['camera']],1),'missing actual camera/Globals')
    g=struct.unpack('<192f',struct.pack('<192I',*state['globals']))
    check(all(math.isfinite(v) for v in g) and g[112:114]==(meta['w'],meta['h']) and
          g[119]==0 and g[172]==1 and g[87]==0 and g[182]==0 and
          all(abs(g[84+i]-float(row[k]))<=.00051 for i,k in enumerate(('x','y','z'))),
          'wrong camera, quality, RT or replay marker')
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


def validate(path, meta, table, tables, app):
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
    check(int(arm['serial']) == serial and all(arm[k] == 'GP' for k in ('requested','actual','arm','library_origin'))
          and all(arm[k] == meta[k] for k in ('library','library_sha256','resources')), 'stale route, arm or resource')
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
        check(str(app['build'])=='220' and app['run'] == meta['run'] and app['mode'] == 'nora-photos'
              and app['lab']['libs']==receipt['lab']['libs'] and app['lab']['resources'] == meta['resources']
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
    return dict(meta, pass_evidence=pass_evidence(state,globals_f32), quality=q, planar=arm['planar'], streaming=row['streaming'],
                payload_crc32=receipt['payload_crc32'], seal=receipt['seal'],
                town=state['town'], town_sha256=receipt['town_sha256'],
                trace_generation=state['trace']['generation'], inputs_sha256=fingerprint(state),
                status='DIAGNOSTIC_ONLY')


