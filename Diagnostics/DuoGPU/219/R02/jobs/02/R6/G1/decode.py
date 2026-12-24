"""Read unscaled little-endian RG32Float GP219 sidecars, without a GPU or packages."""
import argparse
import selector_policy as policy
from gc3_sources import SUN_BITS,validate_sources
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import sys
import zlib
from collections import Counter
from functools import lru_cache

GROUPS = {
    'curtain': (32, 37, 63), 'window_wall': (1, 2, 4, 5), 'soft_sky_49': (49,),
    'window_3': (3,), 'kovik_59': (59,), 'procedural': (100,), 'terminal': (108,),
    'still_lake': (7,), 'district_river': (31,), 'sea': (118,),
    'flowing_inland': (119,), 'cascade': (120,), 'deck_excluded': (121,),
    'air_skin_excluded': (122,), 'other': (0,),
}
CODES = {code: group for group, codes in GROUPS.items() for code in codes}
EVENTS = {
    8:'outer_sky', 9:'facade_glass', 10:'emitted', 11:'city_issued',
    12:'city_first_hit', 13:'rechecked', 14:'changed_id', 15:'valid_surface',
    16:'accepted_city', 17:'terrain_issued', 18:'aircraft_hit',
    21:'coated', 22:'mask_gt_025', 23:'night_path',
}
WIN = ('miss', 'aircraft', 'city', 'terrain')
COUNTS = (
    'visible', *EVENTS.values(), 'sky_only_49', 'nested_sky', 'no_ray',
    'recheck_candidates_lower_bound', 'rechecks_ge_15', 'city_displaced',
    'aircraft_displaced', 'winner_miss', 'winner_aircraft', 'winner_city',
    'winner_terrain', 'positive', 'zero_on_ray', 'weight_sum',
    'weight_aircraft', 'weight_city', 'weight_terrain',
)
SHOTS = (150, 264, 429, 504, 549)
SIZES = {1:(1536,1081), 2:(2853,2007)}


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


@lru_cache(maxsize=4096)
def classify(bits):
    tag = bits & 255
    check(bits >> 28 == 13 and tag in CODES, f'bad GP cookie or receiver {bits:#010x}')
    b = {name: (bits >> n) & 1 for n, name in EVENTS.items()}
    emit, issued, first, narrow, changed, valid, accepted, relief, aircraft = (
        b[k] for k in ('emitted', 'city_issued', 'city_first_hit', 'rechecked', 'changed_id',
                       'valid_surface', 'accepted_city', 'terrain_issued', 'aircraft_hit'))
    win = (bits >> 19) & 3
    count = (bits >> 24) & 15
    ok = (first == narrow and changed <= narrow <= issued <= emit
          and accepted <= valid <= first and relief <= emit and aircraft <= emit
          and (not count or narrow) and (not changed or count)
          and (win == 3 and relief or win == (2 if accepted else 1 if aircraft else 0))
          and (not emit or tag != 0)
          and (tag not in (0, 3, 49) or not emit)
          and (tag in (1,2,3,4,5) or not (b['coated'] or b['mask_gt_025'])))
    if b['night_path']:
        ok &= not (b['facade_glass'] or b['outer_sky'] or relief or aircraft)
        ok &= not emit or tag in (7,31,119,120)
    else:
        if tag in (32,37,63,59,108):
            ok &= bool(b['facade_glass'])
        elif tag in (1,2,3,4,5):
            ok &= bool(b['outer_sky'])
            ok &= not b['facade_glass'] or (not b['coated'] and b['mask_gt_025'] and tag != 3)
            ok &= not emit or bool(b['facade_glass'])
        elif tag == 49:
            ok &= bool(b['outer_sky']) and not b['facade_glass']
        else:
            ok &= not b['facade_glass']
        if tag not in (7,31,118,119,120):
            ok &= issued == emit
    if tag in (121,122):
        ok &= bits == (0xd0000000 | tag)
    if tag == 0:
        ok &= (bits & ~((1<<23) | 0xd0000000)) == 0
    check(ok, f'inconsistent GP event chain {bits:#010x}')
    b.update(visible=1, no_ray=1-emit, sky_only_49=int(tag == 49 and b['outer_sky']),
             nested_sky=b['outer_sky'] & b['facade_glass'],
             recheck_candidates_lower_bound=count, rechecks_ge_15=int(count == 15),
             city_displaced=int(accepted and win != 2), aircraft_displaced=int(aircraft and win != 1))
    if emit:
        b['winner_' + WIN[win]] = 1
    return tag, win, b


def summarize(stream, width, height, expected_crc=None):
    check(all(type(n) is int and n>0 for n in (width,height)), 'zero or invalid GP extent')
    histogram = Counter()
    crc = 0
    positive, weights = Counter(), Counter()
    for y in range(height):
        row = stream.read(width * 8)
        check(len(row) == width * 8, f'truncated GP row {y}')
        crc = zlib.crc32(row,crc)
        for x, (bits, weight) in enumerate(struct.iter_unpack('<If', row)):
            histogram[bits] += 1
            if weight != 0:
                if not (0 < weight <= 1 and ((bits >> 19) & 3)):
                    raise ValueError(f'bad effective weight {weight} at {x},{y} bits={bits:#x}')
                positive[bits] += 1
                weights[bits] += weight
    check(stream.read(4) == struct.pack('<I',crc), 'missing trailer or corrupt GP payload')
    check(not stream.read(1), 'extra bytes after GP image')
    check(expected_crc is None or crc == expected_crc,'wrong GP frame receipt CRC')
    totals = {code:Counter() for code in CODES}
    for bits, n in histogram.items():
        tag, win, b = classify(bits)
        c = totals[tag]
        for k, v in b.items():
            c[k] += v * n
        c['positive'] += positive[bits]
        c['zero_on_ray'] += b['emitted'] * n - positive[bits]
        c['weight_sum'] += weights[bits]
        if win:
            c['weight_' + WIN[win]] += weights[bits]
    check(sum(c['visible'] for c in totals.values()) == width * height, 'missing receiver')
    return totals


def rows(totals):
    for group, codes in GROUPS.items():
        counts = [(tag, totals[tag]) for tag in codes]
        if len(codes) > 1:
            counts.insert(0, ('all', sum((totals[tag] for tag in codes), Counter())))
        for code, c in counts:
            check(c['emitted'] == sum(c['winner_' + w] for w in WIN), 'winner mismatch')
            excluded = code in (121,122)
            scope = ('excluded_from_ray_counts' if excluded else 'sea_scene_ray_all_periods'
                     if code==118 else 'glass_water_only')
            yield {'group':group, 'code':code, 'scope':scope,
                   **{name:('' if excluded and name!='visible' else c[name]) for name in COUNTS},
                   'weight_per_ray': c['weight_sum']/c['emitted'] if c['emitted'] else '',
                   'weight_per_visible': c['weight_sum']/c['visible'] if c['visible'] and not excluded else ''}


def read_csv(path):
    with path.open(newline='') as f:
        return list(csv.DictReader(f))


# Local trust anchors. A copied or renamed earlier capture cannot redefine its own variant.
PINNED = {
    'D': ('fingerprints.json','e9d4165b6320356d30efe215fdbfb40b08f71500f79e54c7b6540242ad56c479'),
    'GC3': ('gc3.json','0d60f2a8e4e3d47e698d778be1fe552c133e5c49c116b7b3168454dbd926679a'),
}
LIBS=('apple','hardware','daylight','clear_dusk','nocturnal','night')
RASTER='37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd'
POST='799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9'


@lru_cache(maxsize=3)
def manifest(variant):
    name,expected=PINNED[variant]
    raw=Path(__file__).with_name(name).read_bytes()
    check(hashlib.sha256(raw).hexdigest()==expected,'library manifest drift')
    return json.loads(raw)


def hash_for(plane, lib, variant='GC3'):
    check(str(lib) in ('1','2','3','4','5') and plane in ('D','A-E','G-E','A-C','G-C'),
          'unknown GP plane or library')
    if plane=='D':
        check(variant in ('GC3','D'),'unknown D family')
        return manifest('D')[str(lib)]['on']
    check(variant=='GC3','sealed diagnostic requires GC3')
    return manifest(variant)[plane][str(lib)]


def seal(lab):
    # Match C03's build and in-process selection record, including unloaded entries.
    fields=[lab['requested'],lab['actual']]
    for name in LIBS:
        fields.extend(lab['libs'][name][k] for k in ('origin','sha256','note'))
    fields.append(lab['resources'])
    if 'seal_version' in lab or 'content' in lab:
        check(lab.get('seal_version')==2 and re.fullmatch('[0-9a-f]{16}',lab.get('content','')),
              'missing C03 v2 scene content')
        fields.append(lab['content'])
    result=0xcbf29ce484222325
    for f in fields:
        for b in f.encode()+b'\xff':
            result=((result^b)*0x100000001b3)&0xffffffffffffffff
    return f'{result:016x}'


def verify_lab(receipt,meta,lib,town):
    lab=receipt['lab']
    check(lab['actual']==lab['requested']=='GP' and lab['partial']==''
          and lab['resources']==meta['resources'] and lab['post']==POST and
          set(lab['libs'])==set(LIBS) and lab['seal']==receipt['seal']==seal(lab),
          'wrong C03 source seal or incomplete laboratory metadata')
    check(lab['libs']['nocturnal']['loaded'] != lab['libs']['night']['loaded'],'night PSO exclusivity')
    for pos,name in enumerate(LIBS):
        src=lab['libs'][name]
        check(type(src['id']) is int and src['id']==pos and type(src['loaded']) is bool and isinstance(src['note'],str),'bad library or fallback')
        check(not src.get('error') or (pos==4 and not src['loaded'] and lab['libs']['night']['loaded']),
              'unexpected compile error on selected library')
        if src['loaded']:
            sha=hash_for(meta['plane'],pos,meta['variant']) if pos else RASTER
            check(not src['note'] and src['origin']==('GP' if pos else 'A') and src['sha256']==sha,'mixed GP libraries')
        else:
            check(pos not in (0,1,2,3,lib,town) and (not src['note'] or pos==4) and src['origin']=='-' and src['sha256']=='','missing GP source')


def parse_header(line, plane='D', variant='GC3'):
    fields = line.decode('ascii').split()
    check(len(fields) == 13 and fields[0] == 'GP219v1', 'wrong GP schema')
    _, w,h,serial,i,p,t,lib,sha,resource,nora,cold,run = fields
    check(nora in ('0','1') and cold in ('0','1') and not (int(cold) and int(nora)), 'bad GP mode')
    check(re.fullmatch('[A-Za-z0-9-]{1,48}',run) and re.fullmatch('[0-9a-f]{16}',resource), 'bad GP stamp')
    check((int(w),int(h)) in SIZES.values() and int(serial)>0 and 0 <= int(p) < 4, 'bad GP shape or ID')
    check(lib in ('1','2','3','4') and math.isfinite(float(t)), 'bad GP library or time')
    check(line.endswith(b'\n') and sha==hash_for(plane,lib,variant), 'not the expected GP plane/library')
    return dict(run=run, plane=plane, variant='D' if plane=='D' else variant, serial=int(serial), shot=int(i), period=int(p), t=t, w=int(w), h=int(h),
                library=lib, library_sha256=sha, resources=resource, nora=int(nora), cold=int(cold))


def fingerprint(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def numbers(values, length):
    return (type(values) is list and len(values)==length and
            all(type(x) is int and 0<=x<2**32 for x in values))


FAULTS_SHA256='d11c6f2c7382113d93fc5029e3f6c21004dcdba7f88d225656c9e96b1c79e691'


def _unique_json(path):
    def unique(pairs):
        out=dict(pairs)
        check(len(out)==len(pairs),'duplicate JSON key')
        return out
    check(not path.is_symlink() and path.is_file(),'missing or linked evidence')
    result=json.loads(path.read_text(encoding='utf-8'),object_pairs_hook=unique)
    check(type(result) is dict,'expected JSON object')
    return result


def _rejection_identity(path,expected_plane):
    # Use the independent pre-launch plan, not a stale payload or partial flight.csv.
    path=path.absolute()
    cold=path.parent.name=='warmup'
    east=path.parent.name=='GP-East'
    base=path.parent.parent if cold or east else path.parent
    check(base.name=='data' and path.suffix=='.gp219' and not any(
          p.is_symlink() for p in (base.parent,base,path.parent,path)),'invalid archive layout')
    plan=_unique_json(base.parent/'run.json')
    run,mode,q=plan['run'],plan['mode'],plan['quality']
    nora=mode=='nora-photos'
    check(run==base.parent.name and re.fullmatch('[A-Za-z0-9-]{1,48}',run)
          and mode in ('photos','nora-photos') and plan['arm']=='GP'
          and type(q) is int and q in SIZES and not plan.get('recovery')
          and not plan.get('weather') and not plan.get('mist_test')
          and not plan.get('full_mirror') and not plan.get('motion219'),'wrong launch')
    args=plan['args']
    check(type(args) is list and all(type(x) is str for x in args),'invalid command')
    opts={}
    it=iter(args)
    for key in it:
        check(key not in opts and key in ('--duo','--run','--quality','--experiment219',
              '--gp219-plane','--gp219-east-window','--only-period','--only-shot'),'ambiguous option')
        opts[key]=True if key=='--gp219-east-window' else next(it,None)
        check(opts[key] is not None,'missing option value')
    plane=opts.get('--gp219-plane','D')
    check(opts['--duo']==mode and opts['--run']==run and opts['--quality']==str(q)
          and opts['--experiment219']=='GP' and plan.get('plane',plane)==plane
          and ('--gp219-plane' not in opts or plane in ('A-E','G-E','A-C','G-C'))
          and expected_plane in (None,plane),'wrong plane or selectors')
    window='--gp219-east-window' in opts
    period=opts.get('--only-period')
    only=opts.get('--only-shot')
    if nora:
        check(not cold and only is None and period in ('0','1') and (not east or window),
              'invalid Nora selection')
        ids=[f'{i:02}' for i in range(1,len(SHOTS)+1)]
        selected=int(period)
        if east:
            serial=int(path.stem.removeprefix('frame-'))
            check(path.stem==f'frame-{serial:04}' and 550<=serial<580 and serial!=565,
                  'invalid east serial')
            shot=4
        else:
            shot=int(path.stem.removeprefix('Nora-'))
            check(path.stem==f'Nora-{shot:02}' and 1<=shot<=len(ids),'invalid Nora shot')
            serial=61+SHOTS[shot-1]
    else:
        check(not window and not east,'unexpected east window')
        ids=[f'{i:02}' for i in range(1,57)
             if period in (None,str((i-1)//14)) and only in (None,str(i))]
        check(path.stem in ids and (not cold or path.stem==ids[0]),'unplanned survey shot')
        shot=int(path.stem)
        serial=ids.index(path.stem)+1
        selected=(shot-1)//14
    planned=selected if nora or period is not None or only is not None else None
    check(plan['ids']==ids and type(plan['period']) is type(planned)
          and plan['period']==planned,'conflicting capture plan')
    return dict(run=run,plane=plane,shot=shot,serial=serial,period=selected,cold=cold,nora=nora)


def reject_failure(path,expected_plane=None,meta=None):
    """Always reject a sidecar. Name its first fault only after independent checks."""
    explicit=path.name.endswith('.gp219.failure.json')
    if explicit:
        path=path.with_suffix('').with_suffix('')
    failed=path.with_suffix('.gp219.failure.json')
    try:
        failed.lstat()
    except FileNotFoundError:
        check(not explicit,'invalid GP rejection source (cause unverified)')
        return
    except OSError:
        raise ValueError('invalid GP rejection source (cause unverified)') from None
    try:
        record=_unique_json(failed)
        identity=_rejection_identity(path,expected_plane)
        expected=dict(identity,schema='GP219-REJECT-R5',accepted=False,samples=0)
        check(all(type(record[k]) is type(v) and record[k]==v for k,v in expected.items()),
              'wrong failure identity')
        if meta is not None:
            header=dict(identity,cold=int(identity['cold']),nora=int(identity['nora']))
            check(all(type(meta[k]) is type(v) and meta[k]==v for k,v in header.items()),
                  'conflicting frame header')
    except (ValueError,TypeError,OSError,KeyError,RecursionError):
        raise ValueError('invalid GP rejection source (cause unverified)') from None
    try:
        table=Path(__file__).with_name('faults.csv')
        check(not table.is_symlink(),'linked codebook')
        raw=table.read_bytes()
        check(hashlib.sha256(raw).hexdigest()==FAULTS_SHA256,'unexpected codebook')
        names={int(r['code']):r['reason'] for r in csv.DictReader(raw.decode('ascii').splitlines())}
        code=record['failure_code']
        check(type(code) is int and code>0 and names[code]==record['failure_reason'],'unknown fault')
    except (ValueError,TypeError,OSError,KeyError,csv.Error):
        raise ValueError('invalid GP rejection codebook (cause unverified)') from None
    detail=' '.join(f'{k}={v}' for k,v in identity.items())
    raise ValueError(f'{failed.name} GP219 failure {code} {names[code]} {detail}')


def check_capture(receipt):
    check(type(receipt) is dict and receipt.get('schema')=='GP219-R2'
          and type(receipt.get('inputs')) is dict and 'accepted' not in receipt
          and 'samples' not in receipt, 'not a GP success receipt')
    fields=('capture_rev','failure_code','failure_reason')
    if 'selector_sha256' not in receipt['inputs'] and not any(k in receipt for k in fields):
        return  # validate() only accepts this legacy form on frozen 221.
    check('selector_sha256' in receipt['inputs']
          and type(receipt.get('capture_rev')) is int and receipt['capture_rev']==5
          and type(receipt.get('failure_code')) is int and receipt['failure_code']==0
          and receipt.get('failure_reason')=='OK','GP capture failed or missing R5 code')


def check_receipt(path, meta, row, arm, selector=policy.FROZEN):
    reject_failure(path,meta=meta)
    receipt=json.loads(path.with_suffix('.gp219.json').read_text())
    check_capture(receipt)
    check(receipt['same_command'] is True
          and receipt['cold'] is bool(meta['cold']) and numbers([receipt['payload_crc32']],1)
          and re.fullmatch('[0-9a-f]{16}',receipt['seal'])
          and all(receipt[k]==meta[k] for k in ('run','plane','variant','resources','library_sha256','serial','shot')),
          'missing or mismatched GP receipt')
    state=receipt['inputs']
    lib=int(meta['library'])
    town=state['town']
    verify_lab(receipt,meta,lib,town)
    installed=state['sources']['installed']
    check(installed['resources']==meta['resources'] and installed['content']==receipt['lab'].get('content'),
          'wrong scene content at handoff')
    selection=state['selection']
    check(type(selection) is list and len(selection)==4 and all(type(x) is bool for x in selection),'invalid library selector evidence')
    day,clear,night,mixed=selection
    period=meta['period']
    check(row['quality'] in ('1','2'),'unknown GP quality')
    q=int(row['quality'])
    full=receipt['lab']['libs']['nocturnal']['loaded']
    # No inferred native specialization. Only a separately pinned host policy
    # may select it. Legacy build 221 is checked in validate below.
    check(state.get('selector_sha256',policy.FROZEN)==selector,'wrong compiled selectors')
    check(all(type(state[k]) is int for k in ('period','quality','library','town','camera'))
          and state['period']==period and state['quality']==q and row['weather']=='0'
          and selection==policy.expected(selector,q,period,full)
          and lib==state['library']==(4 if night else 3 if clear else 2 if day else 1)
          and town==(5 if mixed else lib) and receipt['town_sha256']==hash_for(meta['plane'],town,meta['variant']),
          'wrong period, mixed town or specialization')
    check(type(state['planar']) is bool and str(int(state['planar']))==arm['planar'] and
          state['uploads']==[int(arm['uploads']),int(arm['charged'])], 'mismatched planar/stream submissions')
    check(numbers(state['globals'],192) and numbers([state['camera']],1),'missing actual camera/Globals')
    g=struct.unpack('<192f',struct.pack('<192I',*state['globals']))
    check(all(math.isfinite(v) for v in g) and g[112:114]==(meta['w'],meta['h']) and
          state['camera']==0 and g[119]==0 and g[172:174]==(1,1) and g[87]==0 and g[182]==0 and
          g[103]<=.5 and g[150]>=-5. and g[168]==g[176]==0 and g[177]==(1 if period==2 else 0) and g[183]==(23 if period==2 else 0) and
          tuple(state['globals'][88:92])==SUN_BITS[period] and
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
    light,mirror,leaf=state['shadow'],state['mirror'],state['foliage']
    check((light is not None)==(period in (0,1))==(leaf is not None) and
          (mirror is not None)==state['planar'], 'missing/unexpected light or mirror encoder')
    if light is not None:
        check(light['generation']==trace['generation'] and light['globals']==state['globals'],
              'stale light bindings')
        check(leaf['center']==state['globals'][188:192] and leaf['clear'] is clear and
              leaf['specialized'] is day and leaf['trees']==state['world'][1],
              'unexpected foliage inputs')
        active=dict(state['active'])
        check(all(key in active and active[key]==c for key,c in leaf['casters']) and
              len({k for k,_ in leaf['casters']})==len(leaf['casters']), 'stale foliage page')
    if mirror is not None:
        words=mirror['globals']
        check(mirror['generation']==trace['generation'] and numbers(words,192) and words[87]==0x3f800000,
              'missing or stale mirror binding')
        # Only VP, inverse VP, reflected eye height and origin.w may differ.
        check(all(a==b for i,(a,b) in enumerate(zip(state['globals'],words)) if i>=32 and i not in (81,87)),
              'mirror not from the same pose/scene')
        height=struct.unpack('<f',struct.pack('<f',-2*g[85]-g[81]))[0]
        check(struct.unpack('<f',struct.pack('<I',words[81]))[0]==height,'wrong reflected eye')
        rev=struct.unpack('<192f',struct.pack('<192I',*words))
        def f32(x):
            return struct.unpack('<f',struct.pack('<f',x))[0]
        check(all(map(math.isfinite,rev)) and rev[:4]==g[:4] and rev[4:8]==tuple(-v for v in g[4:8])
              and rev[8:12]==g[8:12] and all(rev[12+i]==f32(g[12+i]+f32(-2*g[85]*g[4+i]))
                                           for i in range(4)), 'wrong mirror VP')
    validate_sources(state)
    return receipt,state,g


def timeline(flight,route,trace,meta,origin="GP"):
    poses=[]
    for i,(r,a,t) in enumerate(zip(flight,route,trace)):
        tick=i-60
        shot=1+sum(2*tick>=u+v for u,v in zip(SHOTS,SHOTS[1:]))
        check(int(a['serial'])==int(t['serial'])==i+1 and int(t['id'])==int(r['id'])==shot
              and r['t']==t['t'] and abs(float(r['t'])-tick/30)<.00001 and
              int(t['shot'])==int(tick in SHOTS) and t['aircraft']=='Arc07',
              f'Nora timeline drift at {i+1}')
        check(r['status']=='4' and r['rt']=='1' and all(r[k]=='0' for k in ('interrupted','low_power','mist_test','full_mirror','weather'))
              and all(r[k]==flight[0][k] for k in ('quality','period','w','h','out_w','out_h','fx'))
              and all(a[k]==origin for k in ('requested','actual','arm','library_origin'))
              and all(a[k]==meta[k] for k in ('library','library_sha256','resources'))
              and t['uploads']==a['uploads'] and t['charged_bytes']==a['charged']
              and t['planar']==a['planar'] and a['planar'] in ('0','1') and a['hidden_sea']=='0'
              and r['streaming'] in ('0','1') and min(int(a['uploads']),int(a['charged']),int(r['skips']))>=0,
              f'Nora route drift at {i+1}')
        pose=[r[k] for k in 'id period t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h weather'.split()]
        pose+=[t[k] for k in 'cx cy cz gear shot throttle planar'.split()]
        check(all(math.isfinite(float(x)) for x in pose),'invalid flight data')
        poses.append(pose+[r['scene'],t['aircraft']])
    return fingerprint(poses)


def validate(path, meta, selector=policy.FROZEN):
    reject_failure(path,meta=meta)  # Failure may precede flight.csv creation.
    serial, shot, period, clock = (meta[k] for k in ('serial','shot','period','t'))
    extra = path.parent.name == 'GP-East'
    cold = bool(meta['cold'])
    check((path.parent.name == 'warmup') == cold, 'warmup directory mismatch')
    base = path.parent.parent if cold or extra else path.parent
    folder = base if extra else path.parent
    flight, route = read_csv(folder/'flight.csv'), read_csv(folder/'route218.csv')
    check(0 < serial <= min(len(flight),len(route)), 'missing frame')
    check(all(x['interrupted']=='0' and x['status']=='4' and x['rt']=='1' for x in flight),
          'invalid command or interrupted run')
    row, arm = flight[serial-1], route[serial-1]
    check(len(flight)==len(route) and (not cold or serial==len(route)==1),'partial flight or wrong cold serial')
    check(int(row['id']) == shot and int(row['period']) == period and row['t'] == clock,
          'frame stamp mismatch')
    check(row['status']=='4' and row['rt']=='1' and all(row[k]=='0' for k in
          ('interrupted','low_power','mist_test','full_mirror','weather')), 'failed frame or override')
    check(row['quality'] in ('1','2'), 'unknown GP quality')
    q = int(row['quality'])
    check((meta['w'],meta['h']) == SIZES[q] == (int(row['w']),int(row['h'])) and
          (row['out_w'],row['out_h'],row['fx']) == ('2853','2007',str(int(q==1))), 'wrong quality or size')
    receipt, state, globals_f32 = check_receipt(path, meta, row, arm, selector)
    check(int(arm['serial']) == serial and all(arm[k] == 'GP' for k in ('requested','actual','arm','library_origin'))
          and all(arm[k] == meta[k] for k in ('library','library_sha256','resources')), 'stale route, arm or resource')
    check(arm['hidden_sea']=='0', 'hidden sea override')
    path_sha=None
    if meta['nora']:
        trace = read_csv(base/'nora.csv')
        check(len(trace) == len(flight) == 690 and 1 <= shot <= 5, 'incomplete Nora run')
        check(period in (0,1),'unsupported Nora period')
        path_sha=timeline(flight,route,trace,meta)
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
        app = json.loads((base/'nora219.json').read_text())
        check(app['run'] == meta['run'] and app['mode'] == 'nora-photos'
              and app['rows']==690 and app['end_low_power']==0 and app['interrupted'] is False and app['selectors']==1 and app['recovery'] is False
              and app['lab']==receipt['lab'] and app['lab']['resources'] == meta['resources']
              and app['lab']['actual']=='GP' and app['lab']['partial']==''
              and type(app['quality']) is int and type(app['period']) is int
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
    run_file = base.parent/'run.json'
    launch={}
    if run_file.is_file():
        launch=json.loads(run_file.read_text())
        check(launch['run']==meta['run'] and launch.get('arm','GP')=='GP'
              and type(launch.get('quality',q)) is int and type(launch.get('period',period)) in (int,type(None))
              and launch.get('quality',q)==q and launch.get('period',period) in (None,period),
              'wrong run label, arm, quality or period')
        check(not launch.get('recovery',False) and launch['mode']==('nora-photos' if meta['nora'] else 'photos')
              and launch.get('weather',0)==0 and launch.get('model','Arc07')=='Arc07'
              and launch.get('plane') in (None,meta['plane'])
              and launch.get('plane_sha') in (None,meta['library_sha256'])
              and launch.get('resources') in (None,meta['resources'])
              and launch.get('library_sha256') in (None,meta['library_sha256'])
              and (not meta['nora'] or str(launch['build'])==str(app['build'])), 'wrong launch or host evidence')
        args=launch.get('args',[])
        if args:
            check(args.count('--quality')==1 and args[args.index('--quality')+1]==str(q)
                  and args.count('--duo')==1 and args[args.index('--duo')+1]==launch['mode']
                  and all(not a.startswith('--gp219') or a in ('--gp219-plane','--gp219-east-window') for a in args)
                  and (meta['nora'] or '--gp219-east-window' not in args)
                  and args.count('--experiment219')==1 and args[args.index('--experiment219')+1]=='GP'
                  and '--meter-recover' not in args and args.count('--gp219-east-window')<=1
                  and (not extra or '--gp219-east-window' in args),'wrong launch selector')
            check(('--gp219-plane' in args)==(meta['plane']!='D'),'missing or unexpected requested plane')
        if '--gp219-plane' in args:
            check(args.count('--gp219-plane')==1 and args[args.index('--gp219-plane')+1]==meta['plane'],
                  'wrong requested plane')
    build=app['build'] if meta['nora'] else launch.get('build')
    if 'selector_sha256' in state:
        check(bool(launch.get('args')),'missing GP launch selectors')
    if 'selector_sha256' not in state:
        check(str(build)=='221' and selector==policy.FROZEN,'missing selector evidence outside frozen 221')
    if meta['plane']!='D':
        check(str(build).isascii() and str(build).isdecimal() and int(build)>=221,'pre-221 or unknown build')
    log = base.parent/'launch.log'
    if log.is_file():
        check('Duo219 stale' not in log.read_text(errors='replace'), 'stale result logged')
    return dict(meta, capture_rev=receipt.get('capture_rev'), failure_code=receipt.get('failure_code'),
                failure_reason=receipt.get('failure_reason'), selector_sha256=selector, content=receipt['lab'].get('content'), quality=q, planar=arm['planar'], streaming=row['streaming'],
                payload_crc32=receipt['payload_crc32'], seal=receipt['seal'],
                town=state['town'], town_sha256=receipt['town_sha256'],
                install_serial=state['sources']['installed']['serial'],path_sha256=path_sha,
                vehicle_triangles=state['trace']['vehicle_triangles'],
                trace_generation=state['trace']['generation'], inputs_sha256=fingerprint(state),
                city_triangles=sum(c[0] for c in state['trace']['city']),terrain_triangles=state['trace']['terrain'][0],
                status='DIAGNOSTIC_ONLY')


def sample_counts(meta,totals):
    # Count actual winners, not the number of rows in a histogram. Keep
    # water, aircraft and terrain out of the east glass/city denominator.
    winners=sum(c['winner_'+kind] for c in totals.values() for kind in WIN[1:])
    check(winners>0,'GP zero winning samples')
    codes=GROUPS['curtain']+GROUPS['window_wall']+GROUPS['kovik_59']+GROUPS['terminal']
    city=sum(totals[k]['winner_city'] for k in codes)
    if (meta['nora'] and meta['shot']==4) or (not meta['nora'] and meta['shot'] in (7,21)):
        check(city>0,'GP zero eastern glass city winners')
    return dict(winners=winners,glass_city_winners=city)


def decode(path,selector=policy.FROZEN):
    reject_failure(path,'D')
    with path.open('rb') as f:
        meta = validate(path, parse_header(f.readline(512)),selector)
        totals = summarize(f, meta['w'], meta['h'],meta['payload_crc32'])
    meta.update(sample_counts(meta,totals))
    return meta, totals


def select(path, east=False, expected_plane=None):
    if path.name.endswith('.gp219.failure.json') or path.suffix=='.gp219':
        reject_failure(path,expected_plane)
    if path.is_file():
        check(not east, '--east requires a run directory')
        return [path]
    if (path/'data').is_dir():
        path = path/'data'
    for directory in (path,path/'warmup',path/'GP-East'):
        for failed in sorted(directory.glob('*.gp219.failure.json')):
            reject_failure(failed,expected_plane)
    if east:
        return [path/'Nora-04.gp219' if i == 565 else path/'GP-East'/f'frame-{i:04}.gp219'
                for i in range(550,580)]
    files = sorted(path.glob('*.gp219'))
    check(files and {p.stem for p in files} == {p.stem for p in path.glob('*.png')}, 'incomplete GP/PNG set')
    if (path/'nora.csv').is_file():
        check([p.stem for p in files]==[f'Nora-{n:02}' for n in range(1,6)], 'missing Nora shot')
    else:
        check([p.stem for p in files]==[r['id'] for r in read_csv(path/'flight.csv')], 'missing survey shot')
    return files


def compare(path, meta, reference):
    """Strict same-encoder pair. No color correction or resizing allowed."""
    ref = reference/'data' if (reference/'data').is_dir() else reference
    extra = path.parent.name == 'GP-East'
    gp = path.parent.parent if extra or meta['cold'] else path.parent
    saved = ref/'warmup' if meta['cold'] else ref
    source = gp/'warmup' if meta['cold'] else gp
    index = meta['serial']-1
    a_frames, observations = read_csv(saved/'flight.csv'), read_csv(source/'flight.csv')
    routes=read_csv(saved/'route218.csv')
    check(len(a_frames)==len(observations)==len(routes) and
          all(r['low_power']==r['interrupted']=='0' and r['status']=='4' and r['rt']=='1' for r in a_frames),
          'A replay length, command, power or interruption')
    a, b = a_frames[index], observations[index]
    fields='id period scene t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h weather full_mirror mist_test streaming'.split()
    check(all(a[k] == b[k] for k in fields) and a['status']=='4' and a['interrupted']=='0',
          'A and GP frame inputs differ')
    arm=routes[index]
    hashes = manifest('D')
    check(all(arm[k]=='A' for k in ('arm','requested','actual','library_origin')) and
          int(arm['serial'])==meta['serial'] and arm['library']==meta['library'] and
          arm['library_sha256']==hashes[meta['library']]['source'] and
          arm['resources']==meta['resources'] and arm['planar']==meta['planar'], 'A arm or resource mismatch')
    if meta['nora']:
        a_app,b_app=[json.loads((d/'nora219.json').read_text()) for d in (ref,gp)]
        check(all(a_app[k]==b_app[k] for k in ('build','gpu','os','model','mode','quality','period')),
              'A build, device or run mismatch')
        lab=a_app['lab']
        check(a_app['run']!=b_app['run'] and a_app['interrupted'] is False and a_app['recovery'] is False
              and a_app['end_low_power']==0 and a_app['rows']==690 and lab['actual']==lab['requested']=='A'
              and not lab['partial'] and lab['seal']==seal(lab) and lab['resources']==meta['resources']
              and lab.get('content')==meta['content'] and lab['post']==POST,'invalid A reference')
        for pos,name in enumerate(LIBS):
            src=lab['libs'][name]
            check(src['loaded']==b_app['lab']['libs'][name]['loaded'] and not src['note'] and
                  (not src['loaded'] or (src['origin']=='A' and
                  src['sha256']==(hashes[str(pos)]['source'] if pos else RASTER))),'wrong A library')
        a_trace=read_csv(ref/'nora.csv')
        check(len(a_trace)==690 and timeline(a_frames,routes,a_trace,dict(meta,library_sha256=arm['library_sha256']),'A')
              ==meta['path_sha256'],'A full path or route drift')
        ta,tb=a_trace[index],read_csv(gp/'nora.csv')[index]
        check(all(ta[k]==tb[k] for k in 'serial id t cx cy cz gear shot aircraft throttle planar'.split()),
              'A camera or aircraft mismatch')
    if extra:
        return 'pose_only'
    check((saved/path.with_suffix('.png').name).read_bytes()==path.with_suffix('.png').read_bytes(),
          'PNG bytes differ: stop and inspect same-input repeat and pixel differences')
    return 'identical_png_bytes'


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('path', type=Path)
    ap.add_argument('--east', action='store_true', help='require all 30 diagnostic east window poses')
    ap.add_argument('--reference',type=Path,help='paired A capture directory, require identical encoded PNGs')
    ap.add_argument('--selector-scene',type=Path,help='independently trusted compiled scene.rs source')
    a = ap.parse_args()
    selector=policy.digest(a.selector_scene.read_text()) if a.selector_scene else policy.FROZEN
    result = []
    identity = None
    for path in select(a.path,a.east,'D'):
        meta, totals = decode(path,selector)
        current = tuple(meta[k] for k in ('run','resources','content','quality','nora','cold','trace_generation','install_serial','seal','path_sha256'))
        check(identity is None or identity == current, 'mixed captures')
        identity = current
        if a.reference:
            meta['A_result']=compare(path,meta,a.reference)
        result.extend({**meta, **row} for row in rows(totals))
    check(result, "empty GP sample set")
    writer = csv.DictWriter(sys.stdout, fieldnames=list(result[0]))
    writer.writeheader()
    writer.writerows(result)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, IndexError, struct.error, csv.Error) as exc:
        sys.exit(f'Invalid GP219 capture: {exc}')
