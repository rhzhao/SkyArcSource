#!/usr/bin/env python3
"""Independent offline Arc07 / Nora real-time audit. Python 3.9+, stdlib.
Run from FX05: python3 -B inspect217.py --out NEW_DIRECTORY
No device, engine code execution, external packages, writes outside FX05 or timestamp repair.
"""
import argparse
import ast
import csv
from decimal import Decimal
from hashlib import sha256
import io
from itertools import groupby, combinations
import json
import math
from pathlib import Path
import re
from statistics import fmean, median
import struct

HERE = Path(__file__).resolve().parent
D = HERE.parents[1]
PHONE, SRC = D/'phone217', D/'stock/frozen'
ROUTE = SRC/'graphics/src/apple/route/nora.rs'
ROUTE_HASH = '4d89f16a4a1a1ba93cc52c95e61ebf5ff981c0d90458a77728bbc0f2d0bb601e'
SEC, MS = 100_000_000, 100_000  # 10 ns text resolution, not an accuracy claim
IDS = ['01','02','03','04']
NAMES = ['港铁','绿穹顶','湖心','东岸越顶']
SIZE = [1536,1081,2853,2007]
SHOTS = [5.,8.8,14.3,16.8]
CUTS = [6.9,11.55,15.55]
SOURCES = ['run.json','metrics.json','data/flight.csv','data/nora.csv','launch.log']

def check(ok, why):
    if not ok:
        raise ValueError(why)

def inputs():
    raw = ROUTE.read_bytes()
    check(sha256(raw).hexdigest() == ROUTE_HASH, 'Nora trajectory changed, re-audit required')
    text = raw.decode()
    path = ast.literal_eval(text.split('const PATH: [Knot; 8] = ',1)[1].split(';',1)[0])
    pan = ast.literal_eval(text.split('let pan = ',1)[1].split(';',1)[0])
    check(len(path)==len(pan)==8, 'bad path')
    return path,pan

def f32(x):
    return struct.unpack('f',struct.pack('f',x))[0]

def index(t):
    return math.floor(f32(f32(f32(t)+2.)*120.)+.5)

def ticks(t):
    # The printout has five decimals. Test feasible roundings at both ends,
    # without changing recorded t or selecting a synthetic device timestamp.
    return range(index(t-.000005),index(t+.000005)+1)

def pose(t):
    """Independent quintic Hermite basis in SI units. Source knots only."""
    j = next(j for j in range(7) if t <= PATH[j+1][0])
    a,b = PATH[j:j+2]
    h = b[0]-a[0]
    u = (t-a[0])/h
    s = u**3*(10-15*u+6*u*u)
    ds = 30*u*u*(1-u)**2
    basis = [1-s, u-6*u**3+8*u**4-3*u**5, u*u*(1-u)**3/2,
             s, -4*u**3+7*u**4-3*u**5, u**3*(1-u)**2/2]
    slope = [-ds, 1-18*u*u+32*u**3-15*u**4, u*(1-u)**2*(2-5*u)/2,
             ds, -12*u*u+28*u**3-15*u**4, u*u*(1-u)*(3-5*u)/2]
    p,v = [],[]
    for axis in range(3):
        controls = [k[d+1][axis]*h**d for k in (a,b) for d in range(3)]
        p.append(f32(math.fsum(x*y for x,y in zip(controls,basis))))
        v.append(f32(math.fsum(x*y for x,y in zip(controls,slope))/h))
    bank = a[4]*(1-s)+b[4]*s
    pitch = a[5]*(1-s)+b[5]*s
    yaw = math.degrees(math.atan2(v[0],-v[2]))+PAN[j]*(1-s)+PAN[j+1]*s
    yaw_r,pitch_r = map(math.radians,(yaw,pitch))
    cp = math.cos(pitch_r)
    offset = [-math.sin(yaw_r)*cp, math.sin(pitch_r), math.cos(yaw_r)*cp]
    camera = [x+30.5*y for x,y in zip(p,offset)]
    speed = math.hypot(*v)
    mach = speed/math.sqrt(1.4*287.05*(288.15-.0065*p[1]))
    return p,camera,speed,mach,bank,yaw,-pitch

def derive_pose(r):
    p,c = [r[k] for k in 'xyz'],[r['c'+k] for k in 'xyz']
    t = r['t']
    possibilities = []
    for tick in ticks(t):
        expected = pose(f32(f32(tick/120.)-2.))
        pe,ce = math.dist(p,expected[0]),math.dist(c,expected[1])
        possibilities.append((pe+ce,pe,ce,tick,expected))
    _,pe,ce,tick,ref = min(possibilities)
    speed,mach,bank,yaw,pitch = [abs(r[k]-y) for k,y in zip(('speed','mach','bank','yaw','pitch'),ref[2:])]
    check(pe<.0011 and ce<.0012 and speed<.0006 and mach<.000055 and max(bank,yaw,pitch)<.0051,
          f"serial={r['serial']} pose Δ={pe:.7f}/{ce:.7f}, v={speed}, M={mach}, angles={bank}/{yaw}/{pitch}")
    check(abs(t-(tick/120.-2.))<.00418, f"pose time discrepancy at {r['serial']}")
    return dict(pose_tick=tick,tick_choices=len(possibilities),tick_minus_t_ms=(tick/120.-2.-t)*1000.,
                aircraft_error_m=pe,camera_error_m=ce,unrounded_path_diff_m=math.dist(p,pose(t)[0]),
                speed_error_m_s=speed,mach_error=mach,max_angle_error_deg=max(bank,yaw,pitch))

def stamp(s):
    x = Decimal(s)*SEC
    check(x.is_finite() and x==x.to_integral_value(), 'unexpected timestamp precision')
    return int(x)

def marker(t):
    return IDS[sum(t>=x for x in CUTS)]

def parse(raw,folder):
    meta = json.loads(raw['run.json'])
    period = meta['period']
    check(meta['run']==folder and meta['mode']=='nora' and meta['build']==217
          and period in (0,1) and meta['ids']==IDS and meta['weather']==0, 'unexpected metadata')
    def read(which):
        reader = csv.DictReader(io.StringIO(raw['data/'+which+'.csv'].decode()))
        check(len(set(reader.fieldnames))==len(reader.fieldnames), 'duplicate column')
        return list(reader)
    f,n = read('flight'),read('nora')
    check(len(f)==len(n)>60,'empty, short or unpaired')
    rows = []
    for j,(x,y) in enumerate(zip(f,n),1):
        label = f'serial={j} '
        check(set(x)&set(y)=={'id','t'} and y['serial']==str(j) and all(x[k]==y[k] for k in ['t','id']),label+'pairing')
        src = {**x,**y}
        r = src.copy()
        for k in src:
            if k in ('scene','id','aircraft','present_s','gpu_start_s','gpu_end_s'):
                continue
            if k in 'serial city uploads charged_bytes planar shot streaming skips allocated_bytes thermal period w h out_w out_h'.split():
                r[k] = int(src[k])
            else:
                r[k] = float(src[k])
            check(math.isfinite(r[k]),label+'nonfinite '+k)
        t,ident = r['t'],r['id']
        check(ident in (marker(t-.000005),marker(t+.000005)) and r['scene']=='Nora-'+ident+' '+NAMES[IDS.index(ident)],
              label+'wrong marker')
        check(t<21 and ((j==1 and t==-2) or (j>1 and 0<t-rows[-1]['t']<=1)),label+'timeline')
        check(r['period']==period and r['city']==1 and r['aircraft']=='Arc07' and r['status']==4 and
              [r[k] for k in ('w','h','out_w','out_h')]==SIZE and
              all(r[k]==1 for k in ('quality','fx','rt')) and
              all(r[k]==0 for k in ('shot','gear','low_power','interrupted','weather','mist_test','full_mirror')) and
              (t<0 or abs(r['throttle']-.57)<.005),label+'wrong mode')
        check(r['thermal'] in range(4) and r['planar'] in (0,1) and r['streaming'] in (0,1) and
              (r['uploads']==0)==(r['charged_bytes']==0) and
              min(r[k] for k in ('cpu_ms','encode_ms','drawable_ms','hud_ms','skips','uploads','charged_bytes','allocated_bytes'))>=0,
              label+'invalid counters')
        r.update(derive_pose(r))
        p,a,b = (stamp(src[k]) for k in ('present_s','gpu_start_s','gpu_end_s'))
        check(0<a<b and (p>0 or t<0) and (p<=0 or p>=b),label+'GPU/display timestamps')
        r.update(P=p,A=a,B=b,gpu_span_ms=(b-a)/MS,post_gpu_ms=(p-b)/MS if p>0 else None,
                 cpu_without_drawable_ms=r['cpu_ms']-r['drawable_ms'],
                 present_delta_ms=None,end_delta_ms=None,start_delta_ms=None,route_delta_ms=None,
                 gpu_overlap_ms=None,gpu_between_cmd_gap_ms=None,post_delta_ms=None,tick_delta=None,
                 delta_present_vs_wait_plus2_ms=None,start_minus_present_minus2_ms=None)
        if rows:
            z=rows[-1]
            check(a>z['A'] and b>z['B'] and r['pose_tick']>=z['pose_tick'],label+'GPU/pose order')
            r.update(end_delta_ms=(b-z['B'])/MS,start_delta_ms=(a-z['A'])/MS,route_delta_ms=(t-z['t'])*1000.,
                     gpu_overlap_ms=max(z['B']-a,0)/MS,gpu_between_cmd_gap_ms=max(a-z['B'],0)/MS,
                     tick_delta=r['pose_tick']-z['pose_tick'])
            if p>0 and z['P']>0:
                check(p>z['P'],label+'present order')
                r.update(present_delta_ms=(p-z['P'])/MS,post_delta_ms=((p-b)-(z['P']-z['B']))/MS)
        if len(rows)>=2 and rows[-2]['P']>0:
            r['start_minus_present_minus2_ms']=(a-rows[-2]['P'])/MS
            if rows[-2]['present_delta_ms'] is not None:
                rows[-2]['delta_present_vs_wait_plus2_ms']=rows[-2]['present_delta_ms']-r['drawable_ms']
        rows.append(r)
    check(rows[-1]['t']>=20.8 and [k for k,_ in groupby(rows,lambda r:r['id'])]==IDS, 'truncated or label order')
    valid=[r['P'] for r in rows if r['P']>0]
    check(all(y>x for x,y in zip(valid,valid[1:])), 'nonmonotonic observed display stamps')
    return rows

def quant(x,p):
    if not x:
        return None
    y = sorted(x)
    i,f = divmod((len(y)-1)*p,100)
    return (y[i]*(100-f)+y[min(i+1,len(y)-1)]*f)/100

def windows(rows):
    """(P_i, P_i + 1s]. Never join across absent or nonconsecutive data."""
    if not rows or any(r['P']<=0 for r in rows):
        return
    check(all(b['serial']==a['serial']+1 and b['P']>a['P'] for a,b in zip(rows,rows[1:])), 'window discontinuity')
    end = 0
    for i,r in enumerate(rows):
        bound = r['P']+SEC
        if bound>rows[-1]['P']:
            break
        while end+1<len(rows) and rows[end+1]['P']<=bound:
            end+=1
        yield (i,end)

def heat(rows):
    return '>'.join(str(k) for k,_ in groupby(rows,key=lambda r:r['thermal']))

def distribution(rec,name,x,full=False):
    rec[name+'_mean'] = fmean(x) if x else None
    rec[name+'_p95'] = quant(x,95)
    if full:
        rec[name+'_p50'] = quant(x,50)
        rec[name+'_p99'] = quant(x,99)
        rec[name+'_max'] = max(x,default=None)

def stats(rows,intervals):
    # Each interval belongs to its END row. Caller supplies consecutive rows
    # for durations / fps, or explicit endpoint cohorts for isolated statistics.
    display_pairs = [r for r in intervals if r['present_delta_ms'] is not None]
    result = dict(frames=len(rows),pairs=len(display_pairs),gpu_pairs=len(intervals))
    for col,name in [('present_delta_ms','display_ms'),('end_delta_ms','gpu_end_delta_ms'),
                     ('gpu_overlap_ms','overlap_ms'),('gpu_between_cmd_gap_ms','gpu_gap_ms'),
                     ('route_delta_ms','route_ms')]:
        distribution(result,name,[r[col] for r in intervals if r[col] is not None],name in ('display_ms','gpu_end_delta_ms'))
    for col in ['gpu_span_ms','post_gpu_ms','cpu_ms','drawable_ms','cpu_without_drawable_ms','encode_ms','hud_ms']:
        distribution(result,col,[r[col] for r in rows if r[col] is not None],col in ('gpu_span_ms','post_gpu_ms','drawable_ms','encode_ms'))
    result.update(overlap_pairs=sum(r['gpu_overlap_ms']>0 for r in intervals),
                  late33_pairs=sum(r['present_delta_ms']>33.5 for r in display_pairs),
                  late40_pairs=sum(r['present_delta_ms']>40 for r in display_pairs),
                  uploads=sum(r['uploads'] for r in rows),upload_frames=sum(r['uploads']>0 for r in rows),
                  charged_bytes=sum(r['charged_bytes'] for r in rows),peak_charge=max(r['charged_bytes'] for r in rows),
                  planar_frames=sum(r['planar'] for r in rows),streaming_frames=sum(r['streaming'] for r in rows),
                  rejected=sum(r['skips'] for r in rows),metal_peak_bytes=max(r['allocated_bytes'] for r in rows))
    return result

def segment(rows):
    first,last = rows[0],rows[-1]
    missing = sum(r['P']<=0 for r in rows)
    result = dict(heat=heat(rows),first=first['serial'],last=last['serial'],first_t=first['t'],last_t=last['t'],
                  missing=missing,display_duration_s=None,fps=None)
    if len(rows)>1 and not missing:
        result.update(display_duration_s=(last['P']-first['P'])/SEC,fps=(len(rows)-1)*SEC/(last['P']-first['P']))
    result.update(stats(rows,rows[1:]))
    wins = list(windows(rows))
    min_n = min((j-i for i,j in wins),default=None)
    ties = [(i,j) for i,j in wins if j-i==min_n]
    result.update(valid_windows=len(wins),worst_count=min_n,worst_ties=len(ties),anchor_serial=None,anchor_t=None,
                  anchor_id=None,last_in_t=None,last_in_id=None,next_t=None,next_id=None,anchor_present_s=None,limit_s=None)
    if ties:
        i,j=ties[0]
        z=rows[j+1] if j+1<len(rows) else None
        result.update(anchor_serial=rows[i]['serial'],anchor_t=rows[i]['t'],anchor_id=rows[i]['id'],last_in_t=rows[j]['t'],
                      last_in_id=rows[j]['id'],next_t=z['t'] if z else None,next_id=z['id'] if z else None,
                      anchor_present_s=rows[i]['P']/SEC,limit_s=(rows[i]['P']+SEC)/SEC)
    return result

def metric_form(rec):
    x = dict(frames=rec['frames'],fps=round(rec['fps'],3),p95_ms=round(rec['display_ms_p95'],5),
             p99_ms=round(rec['display_ms_p99'],5),longest_ms=round(rec['display_ms_max'],5),
             encoder95_ms=round(rec['encode_ms_p95'],5),heat=sorted(set(map(int,rec['heat'].split('>')))))
    for k in ('uploads','charged_bytes','planar_frames','streaming_frames','rejected'):
        x[k]=rec[k]
    x['worst_second'] = None if rec['worst_count'] is None else dict(
        frames=rec['worst_count'],start_t=rec['anchor_t'],start_id=rec['anchor_id'],
        end_t=rec['last_in_t'],end_id=rec['last_in_id'],presentation_start=rec['anchor_present_s'],
        presentation_end=rec['limit_s'],next_id=rec['next_id'],next_t=rec['next_t'])
    return x

def compare(a,b,prefix=''):
    if isinstance(a,dict) and isinstance(b,dict):
        for k in sorted(a.keys()|b.keys()):
            yield from compare(a.get(k,'<missing>'),b.get(k,'<missing>'),prefix+'.'+k)
    else:
        status='equal' if a==b else 'difference'
        if status=='difference' and prefix.endswith('_ms') and isinstance(a,float) and isinstance(b,float) and abs(a-b)<.000010001:
            status='last_digit'
        yield dict(field=prefix[1:],independent=a,metrics=b,check=status)

def duration(log,pattern):
    hit = re.search(pattern+r'([0-9.]+)(ms|µs|us|s)',log)
    return float(hit[1])*dict(ms=1,µs=.001,us=.001,s=1000)[hit[2]] if hit else None

def startup(rows,log):
    first=rows[0]
    lead=[r for r in rows if r['t']<0]
    shown=next(r for r in rows if r['P']>0)
    hits=re.findall(r'Nora startup_ms=([0-9.]+)',log)
    return dict(total=len(rows),completed_log=f'Duo done rows={len(rows)} interrupted=false' in log,
                aircraft_log='SkyArc selected aircraft=Arc07' in log,hwrt_log='Metal hardware RT • 5038538 triangles' in log,
                a1_build_ms=duration(log,r'land triangles, '),scene_init_ms=duration(log,r'Scene initialization Completed '),
                light_day_ready_ms=duration(log,r'daylight D ready in '),light_dusk_ready_ms=duration(log,r'clear dusk ready in '),
                nora_startup_ms=float(hits[0]) if len(hits)==1 else None,first_cpu_ms=first['cpu_ms'],
                first_encode_ms=first['encode_ms'],first_drawable_ms=first['drawable_ms'],first_gpu_span_ms=first['gpu_span_ms'],
                first_valid_present_serial=shown['serial'],first_valid_present_s=shown['present_s'],first_valid_route_t=shown['t'],
                lead_frames=len(lead),lead_heat=heat(lead),lead_no_present_count=sum(r['P']<=0 for r in lead),
                lead_nonpositive_present=' '.join(str(r['serial'])+'='+r['present_s'] for r in lead if r['P']<=0),
                lead_skips=sum(r['skips'] for r in lead),lead_uploads=sum(r['uploads'] for r in lead),
                lead_charge=sum(r['charged_bytes'] for r in lead),lead_pending=sum(r['streaming'] for r in lead),
                lead_peak_bytes=max(r['allocated_bytes'] for r in lead),first_confirmed_p_minus_first_gpu_start_ms=(shown['P']-first['A'])/MS)

def correlations(rows,name):
    # Require a common support so every lag uses the same target intervals.
    if len(rows)<16:
        return
    def corr(xs,ys):
        mx,my=fmean(xs),fmean(ys)
        x,y=[v-mx for v in xs],[v-my for v in ys]
        norm=math.sqrt(math.fsum(t*t for t in x)*math.fsum(t*t for t in y))
        return math.fsum(a*b for a,b in zip(x,y))/norm if norm else None
    pairs=range(5,len(rows)-4)
    x=[rows[i]['present_delta_ms'] for i in pairs]
    for lag in range(-4,5):
        y=[rows[i+lag] for i in pairs]
        out=dict(segment=name,heat=heat(rows),first=rows[0]['serial'],last=rows[-1]['serial'],lag=lag,n=len(x))
        for key in ['drawable_ms','cpu_ms','encode_ms','start_delta_ms','end_delta_ms','gpu_span_ms','route_delta_ms','uploads','charged_bytes']:
            out[key+'_r']=corr(x,[v[key] for v in y])
        out['cpu_vs_gap_abs_p95_ms']=quant([abs(v['cpu_ms']-t) for v,t in zip(y,x)],95)
        out['start_vs_present_abs_p95_ms']=quant([abs((v['A']-rows[i]['P'])/MS) for i,v in zip(pairs,y)],95)
        yield out

def detailed_windows(rows):
    spans=list(windows(rows))
    worst=min(j-i for i,j in spans)
    for i,j in spans:
        anchor,tail=rows[i],rows[j]
        after=rows[j+1] if j+1<len(rows) else None
        event=rows[i+1:j+1]
        # anchor is excluded from the event count, included in provenance.
        rec=dict(heat=heat(rows[i:j+1]),anchor=anchor['serial'],anchor_t=anchor['t'],anchor_id=anchor['id'],
                 anchor_present_s=anchor['present_s'],bound_s=format(Decimal(anchor['present_s'])+1,'f'),
                 count=j-i,tied_worst=int(j-i==worst),last=tail['serial'],last_t=tail['t'],last_id=tail['id'],
                 last_present_s=tail['present_s'],next_t=after['t'] if after else None,next_id=after['id'] if after else None,
                 next_present_s=after['present_s'] if after else None,
                 tail_slack_ms=(anchor['P']+SEC-tail['P'])/MS,
                 next_overrun_ms=(after['P']-anchor['P']-SEC)/MS if after else None,
                 arrival_mean_ms=(tail['P']-anchor['P'])/MS/(j-i) if j>i else None,
                 completion_mean_ms=(tail['B']-anchor['B'])/MS/(j-i) if j>i else None,
                 overlap_n=sum(r['gpu_overlap_ms']>0 for r in event),
                 charged_bytes=sum(r['charged_bytes'] for r in event),uploads=sum(r['uploads'] for r in event),
                 upload_rows=sum(r['uploads']>0 for r in event),streaming_rows=sum(r['streaming'] for r in event),
                 clean_rows=sum(r['streaming']==r['uploads']==0 for r in event),
                 skipped=sum(r['skips'] for r in event))
        for k in ['gpu_span_ms','post_gpu_ms','gpu_overlap_ms','drawable_ms','cpu_ms','encode_ms','present_delta_ms','end_delta_ms']:
            rec[k+'_mean']=fmean(r[k] for r in event) if event else None
            rec[k+'_max']=max((r[k] for r in event),default=None)
        yield rec

def slices(rows):
    lead=[r for r in rows if r['t']<0]
    official=rows[len(lead):]
    yield 'all',official
    yield 'lead',lead
    yield 'submitted_first60',rows[:60]
    valid_begin=next(i for i,r in enumerate(rows) if r['P']>0)
    valid60=rows[valid_begin:valid_begin+60]
    if len(valid60)==60 and all(r['P']>0 for r in valid60):
        yield 'first_observed60',valid60
    yield 'official_first60',official[:60]
    for lo,hi,name in [(-2,-1.8,'lead0-.2'),(-1.8,-1.5,'lead.2-.5'),(-1.5,0,'lead.5+'),
                       (0,.2,'0-.2'),(.2,.5,'.2-.5'),(.5,21,'.5+')]:
        group=[r for r in rows if lo<=r['t']<hi]
        if group:
            yield name,group
    for k,bound in zip(IDS,[0]+CUTS):
        part=[r for r in official if r['id']==k]
        yield k,part
        for lo,hi,label in [(0,.2,'0-.2'),(.2,.5,'.2-.5'),(.5,21,'.5+')]:
            yield k+' t+'+label,[r for r in part if bound+lo<=r['t']<bound+hi]
        for index_,(t,sub) in enumerate(groupby(part,key=lambda r:r['thermal']),1):
            yield f'{k} heat {t} block {index_}',list(sub)
    yield '03→04',[r for r in official if SHOTS[2]<=r['t']<=SHOTS[3]]
    for index_,(t,sub) in enumerate(groupby(official,key=lambda r:r['thermal']),1):
        yield f'heat {t} block {index_}',list(sub)
    for lo,hi,label in [(14.3,15.55,'03 tail'),(15.55,16.8,'04 head'),(19,21,'04 final2s')]:
        yield label,[r for r in official if lo<=r['t']<hi]
    for i in range(21):
        yield f't{i:02d}',[r for r in official if i<=r['t']<i+1]

def milestones(rows):
    for idx,at in enumerate(SHOTS):
        near=min(rows,key=lambda r:abs(r['t']-at))
        ref=pose(at)
        yield dict(tag=IDS[idx],goal_t=at,serial=near['serial'],measured_t=near['t'],delta_ms=1000*(near['t']-at),
                   pose_tick=near['pose_tick'],id=near['id'],heat=near['thermal'],
                   aircraft_from_goal_m=math.dist(ref[0],[near[k] for k in 'xyz']),
                   camera_from_goal_m=math.dist(ref[1],[near['c'+k] for k in 'xyz']),
                   agl=near['agl'],speed=near['speed'],x=near['x'],y=near['y'],z=near['z'],
                   cx=near['cx'],cy=near['cy'],cz=near['cz'],present_s=near['present_s'])

def cohorts(official):
    # No cross-heat or cross-marker gap. Neighbours matter because GPU work overlaps.
    key=lambda r:(r['thermal'],r['id'])
    for (_,ident),block in groupby(official,key):
        block=list(block)
        groups={}
        for i,r in enumerate(block[1:],1):
            condition='upload' if r['uploads'] else 'pending_only' if r['streaming'] else 'neither'
            groups.setdefault(condition,[]).append(r)
            if i>=2 and i+2<len(block) and all(not (s['uploads'] or s['streaming']) for s in block[i-2:i+3]):
                groups.setdefault('neither_±2',[]).append(r)
        for k,part in groups.items():
            yield dict(id=ident,thermal=part[0]['thermal'],cohort=k,first_bound=block[0]['serial'],last_bound=block[-1]['serial'],
                       **stats(part,part))

def examples(r):
    wanted={'max_gap':max(r[1:],key=lambda v:v['present_delta_ms']),
            'max_upload':max(r[1:],key=lambda v:v['charged_bytes']),
            'max_gpu_span':max(r[1:],key=lambda v:v['gpu_span_ms']),
            'max_gpu_end_delta':max(r[1:],key=lambda v:v['end_delta_ms']),
            'max_drawable':max(r[1:],key=lambda v:v['drawable_ms']),
            'max_encode':max(r[1:],key=lambda v:v['encode_ms'])}
    for idx,k in enumerate(IDS[1:],1):
        wanted['cross_'+IDS[idx-1]+'→'+k]=next(x for x in r if x['id']==k)
    for i in range(1,len(r)):
        if r[i]['thermal']!=r[i-1]['thermal']:
            wanted['heat_change_'+str(r[i]['serial'])]=r[i]
    clean=[r[i] for i in range(2,len(r)-2) if all(not(v['uploads'] or v['streaming']) for v in r[i-2:i+3])]
    if clean:
        wanted['max_gap_clean_±2']=max(clean,key=lambda v:v['present_delta_ms'])
    uploads=[x for x in r[1:] if x['uploads']]
    if uploads:
        wanted['min_gap_upload']=min(uploads,key=lambda v:v['present_delta_ms'])
    for name,x in wanted.items():
        i=x['serial']-r[0]['serial']
        yield dict(event=name,prev_id=r[i-1]['id'],prev_t=r[i-1]['t'],prev_heat=r[i-1]['thermal'],
                   wait_plus2_ms=r[i+2]['drawable_ms'] if i+2<len(r) else None,
                   prev_post_ms=r[i-1]['post_gpu_ms'],**public_row(x))

def public_row(r):
    return {k:v for k,v in r.items() if k not in ('P','A','B')}

def analyze(raw,folder):
    rows=parse(raw,folder)
    base={'run':folder,'period_name':'dusk' if rows[0]['period'] else 'day'}
    lead=[r for r in rows if r['t']<0]
    official=rows[len(lead):]
    tables={}
    def add(name,record):
        tables.setdefault(name,[]).append({**base,**record})
    launch=startup(rows,raw['launch.log'].decode(errors='replace'))
    if raw['launch.log']:
        check(launch['completed_log'] and launch['aircraft_log'] and launch['hwrt_log'],'unexpected completion, airframe or hardware RT log')
    add('startup',launch)
    segs={}
    for name,part in slices(rows):
        if not part:
            continue
        data=segment(part)
        add('segments',dict(segment=name,**data))
        segs[name]=data
        if name in ('all','01','02','03','04','03→04') or name.startswith('heat '):
            for x in correlations(part,name):
                add('lags',x)
    expected=dict(build=217,mode='nora',period=rows[0]['period'],size=SIZE,lead_frames=len(lead),
                  lead_missing=launch['lead_no_present_count'],lead_uploads=launch['lead_uploads'],
                  all=metric_form(segs['all']),sections={k:metric_form(segs[k]) for k in IDS},
                  transition=metric_form(segs['03→04']))
    comparisons=list(compare(expected,json.loads(raw['metrics.json'])))
    for rec in comparisons:
        add('checks',rec)
    for r in rows:
        add('frames',public_row(r))
    for rec in milestones(official):
        add('nearest',rec)
    for rec in cohorts(official):
        add('stream',rec)
    for rec in examples(official):
        add('events',rec)
    sec=list(detailed_windows(official))
    for rec in sec:
        add('windows',rec)
    ties=[s for s in sec if s['tied_worst']]
    for goal in ('worst','fastest','transition_worst'):
        if goal=='worst':
            chosen=ties[0]
        elif goal=='transition_worst':
            chosen=next(w for w in sec if w['anchor']==segs['03→04']['anchor_serial'])
        else:
            chosen=max(sec,key=lambda w:w['count'])
        add('extrema',dict(kind=goal,**chosen))
    rec=dict(**segs['all'],lead_frames=len(lead),lead_missing=launch['lead_no_present_count'],
             nora_startup_ms=launch['nora_startup_ms'],peak_aircraft_error_m=max(r['aircraft_error_m'] for r in rows),
             peak_camera_error_m=max(r['camera_error_m'] for r in rows),peak_unrounded_diff_m=max(r['unrounded_path_diff_m'] for r in rows),
             ambiguous_ticks=sum(r['tick_choices']>1 for r in rows),
             repeated_ticks_official=sum(r['tick_delta']==0 for r in official[1:]),
             min_agl=min(r['agl'] for r in official),worst_last_anchor_t=ties[-1]['anchor_t'],
             worst_ids=' '.join(sorted(set(w['anchor_id']+'→'+w['last_id'] for w in ties))),
             transition_count=segs['03→04']['worst_count'],transition_fps=segs['03→04']['fps'],
             transition_p95=segs['03→04']['display_ms_p95'],transition_p99=segs['03→04']['display_ms_p99'],
             checks=len(comparisons),diff=sum(c['check']=='difference' for c in comparisons),
             last_digit=sum(c['check']=='last_digit' for c in comparisons))
    add('runs',rec)
    return tables

def pair_runs(all_rows,measures):
    """Exact repeated tick in the same period and single observed heat state.
    No synthetic sample, resampling, averaging of time series, or interpolation.
    """
    allowed={r['run'] for r in measures if not r['diff'] and '>' not in r['heat']}
    by_run={}
    result,summary=[],[]
    for run,chunk in groupby(all_rows,key=lambda r:r['run']):
        if run not in allowed:
            continue
        frames=[r for r in chunk if r['t']>=0]
        keyed={}
        for i in range(1,len(frames)):
            r=frames[i]
            k=(r['period'],r['thermal'],r['id'],r['pose_tick'])
            ok=i>=2 and i+2<len(frames) and all(x['streaming']==x['uploads']==0 for x in frames[i-2:i+3])
            # A repeated tick cannot be matched one-to-one. Keep duplicates out.
            keyed[k]=None if k in keyed else (r,ok)
        by_run[run]=keyed
    for (a,left),(b,right) in combinations(by_run.items(),2):
        pairs=[]
        for k in sorted(left.keys() & right.keys()):
            if not left[k] or not right[k]:
                continue
            (x,xclean),(y,yclean)=left[k],right[k]
            base=dict(run_a=a,run_b=b,period_name=x['period_name'],heat=x['thermal'],id=x['id'])
            pos=math.dist([x[c] for c in 'xyz'],[y[c] for c in 'xyz'])
            camera=math.dist([x['c'+c] for c in 'xyz'],[y['c'+c] for c in 'xyz'])
            rec=dict(**base,tick=x['pose_tick'],aircraft_diff_m=pos,camera_diff_m=camera,
                     clean_pair=int(x['streaming']==y['streaming']==x['uploads']==y['uploads']==0),
                     five_clean_pair=int(xclean and yclean))
            for c in ['serial','t','present_delta_ms','end_delta_ms','gpu_span_ms','gpu_overlap_ms','post_gpu_ms',
                      'encode_ms','drawable_ms','streaming','uploads','charged_bytes','allocated_bytes']:
                rec[c+'_a'],rec[c+'_b']=x[c],y[c]
            pairs.append(rec)
        result.extend(pairs)
        for marker_id,chunk in groupby(pairs,key=lambda r:r['id']):
            rows=list(chunk)
            for cond in ['any','clean_pair','five_clean_pair']:
                part=[x for x in rows if cond=='any' or x[cond]]
                if not part:
                    continue
                rec={k:part[0][k] for k in ('run_a','run_b','period_name','heat','id')}
                rec.update(condition=cond,n=len(part),min_tick=part[0]['tick'],max_tick=part[-1]['tick'],
                           max_position_diff_m=max(r['aircraft_diff_m'] for r in part),
                           max_camera_diff_m=max(r['camera_diff_m'] for r in part))
                for c in ['present_delta_ms','end_delta_ms','gpu_span_ms','post_gpu_ms','encode_ms','drawable_ms']:
                    for side in ('a','b'):
                        rec[c+'_'+side+'_mean']=fmean(r[c+'_'+side] for r in part)
                rec['end_delta_a_greater_n']=sum(r['end_delta_ms_a']>r['end_delta_ms_b'] for r in part)
                summary.append(rec)
    return result,summary

def save_csv(path,records):
    if not records:
        return
    def fmt(x):
        return f'{x:.10f}'.rstrip('0').rstrip('.') if isinstance(x,float) else x
    with path.open('x',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(records[0]))
        writer.writeheader()
        for rec in records:
            writer.writerow({k:fmt(v) for k,v in rec.items()})

def grouped(records):
    # Whole runs are never pooled across thermal states. Report raw per-run
    # results and medians/ranges, not significance or an A/B uplift.
    good=[r for r in records if not r['diff']]
    order=lambda r:(r['period_name']!='dusk',r['heat'])
    for (day,h),rows in groupby(sorted(good,key=order),key=order):
        rows=list(rows)
        result=dict(period_name='day' if day else 'dusk',heat=h,n=len(rows),mixed='>' in h,
                    runs=' '.join(r['run'] for r in rows))
        for k in ['fps','display_ms_p95','display_ms_p99','worst_count','transition_fps','transition_count','gpu_span_ms_mean','gpu_end_delta_ms_mean','drawable_ms_mean']:
            values=[r[k] for r in rows]
            for agg in (min,median,max):
                result[k+'_'+agg.__name__]=agg(values)
        yield result

def digest(tables):
    records=sorted(tables['runs'],key=lambda r:r['period_name']!='dusk')
    lines=['# Nora 217 · Arc07 逐趟验算','',
           '仅实时 flight 与 nora 成对日志。均衡 1536×1081 → 2853×2007，晴，RT 与 MetalFX 启用。时间单位 ms，t 为轨迹秒。热级依采样先后排列，混热不作配对。','',
           '| 目录时间 | 时段 | 热级 | 正式帧 | FPS | P95 / P99 | 最慢一秒 / 并列窗 | 首窗锚点 t / 标号 | 03→04 FPS / 最慢 | 预滚缺戳 | 差异 |',
           '|---|---|---|---:|---:|---:|---:|---|---:|---:|---:|']
    for r in records:
        lines.append('| {short} | {period_name} | {heat} | {frames} | {fps:.3f} | {display_ms_p95:.3f} / {display_ms_p99:.3f} | {worst_count} / {worst_ties} | {anchor_t:.5f} {anchor_id}→{last_in_id} | {transition_fps:.3f} / {transition_count} | {lead_missing} | {diff} |'.format(short=r['run'].split('-')[3],**r))
    lines.extend(['','## 全程最慢一秒的首个并列窗','',
                  '窗口 (锚点上屏, 锚点上屏 + 1 秒]。锚点不计入帧数，末帧与下一帧保留原始时间。相邻上屏与 GPU 完成间隔包括从锚点到首帧的一对。各列独立，严禁相加。','',
                  '| 目录时间 | 热级 | 上屏均值 | GPU 完成间隔 | GPU 单命令跨度 | 相邻重叠均值 | 等 drawable | 编码 | 无流送且无上传帧 / 总帧 |',
                  '|---|---|---:|---:|---:|---:|---:|---:|---:|'])
    for r in records:
        w=next(x for x in tables['extrema'] if x['run']==r['run'] and x['kind']=='worst')
        if not w['count']:
            lines.append(f"| {r['run'].split('-')[3]} | {w['heat']} | 无有效间隔 | — | — | — | — | — | 0 / 0 |")
            continue
        lines.append('| {short} | {heat} | {arrival_mean_ms:.2f} | {completion_mean_ms:.2f} | {gpu_span_ms_mean:.2f} | {gpu_overlap_ms_mean:.2f} | {drawable_ms_mean:.2f} | {encode_ms_mean:.2f} | {clean_rows} / {count} |'.format(short=r['run'].split('-')[3],**w))
    lines.extend(['','## 证据范围',''])
    for r in tables['manifest']:
        lines.append(('- '+r['run']+' · '+r['state']+' '+r['reason']).rstrip())
    lines+=['','目录时间只用于定位日志。热状态由应用约每 0.5 秒轮询，不能推算频率。汇总差异及末位舍入见 checks.csv。完整定义和限制见上级 report.md。']
    return '\n'.join(lines)+'\n'

def audit_source():
    source={name:h for h,name in (line.split('  ',1) for line in (PHONE/'src.sha256').read_text().splitlines())}
    paths=['graphics/src/apple/'+name+'.rs' for name in ('route/nora','route','trial','render','geometry','mod','scene')]
    paths+=['graphics/src/session.rs','platform/Apple/duo-nora.py','platform/Apple/build-native.sh']
    for name in paths:
        digest=sha256((SRC/name).read_bytes()).hexdigest()
        yield dict(path=name,stock_sha256=digest,phone_manifest_sha256=source.get(name),matches=digest==source.get(name))

def main():
    global PATH,PAN
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',required=True,type=Path,help='New directory below FX05. Relative paths are relative to this script.')
    args=parser.parse_args()
    out=(HERE/args.out).resolve()
    if HERE not in out.parents or out.exists():
        parser.error('output must be a new directory under '+str(HERE))
    PATH,PAN=inputs()
    check(PHONE.is_dir(),'missing phone217')
    tables={'manifest':[],'runs':[],'source':list(audit_source())}
    check(all(r['matches'] for r in tables['source']),'stock source differs from phone manifest')
    failures=0
    for folder in sorted(PHONE.glob('nora-217-*')):
        if not folder.is_dir():
            continue
        rec=dict(run=folder.name,state='pending',reason='',**{k+'_sha256':'' for k in SOURCES})
        tables['manifest'].append(rec)
        if not (folder/'metrics.json').is_file():
            rec['reason']='no metrics.json'
            continue
        try:
            raw={}
            for k in SOURCES:
                fn=folder/k
                if k=='launch.log' and not fn.is_file():
                    raw[k]=b''
                    continue
                raw[k]=fn.read_bytes()
                rec[k+'_sha256']=sha256(raw[k]).hexdigest()
            audit=analyze(raw,folder.name)
            check(all((folder/k).read_bytes()==raw[k] for k in SOURCES if rec[k+'_sha256']),'source changed during inspection')
            rec['state']='ok'
            if audit['runs'][0]['diff']:
                rec['state']='mismatch'
                failures+=1
            if not raw['launch.log']:
                rec['reason']='missing startup log'
            for k,v in audit.items():
                tables.setdefault(k,[]).extend(v)
        except (OSError,ValueError,IndexError,KeyError,TypeError,ArithmeticError,csv.Error,StopIteration) as exc:
            rec.update(state='rejected',reason=f'{type(exc).__name__} {exc}')
            failures+=1
    tables['by_heat']=list(grouped(tables['runs']))
    tables['paired_ticks'],tables['paired_summary']=pair_runs(tables.get('frames',[]),tables['runs'])
    out.mkdir(parents=True,exist_ok=False)
    for name,records in tables.items():
        save_csv(out/(name+'.csv'),records)
    summary=digest(tables)
    (out/'summary.md').write_text(summary,encoding='utf-8')
    files=[Path(__file__).resolve(),PHONE/'src.sha256']+[SRC/r['path'] for r in tables['source']]
    (out/'provenance.sha256').write_text(''.join(f'{sha256(p.read_bytes()).hexdigest()}  {p}\n' for p in files))
    print(summary)
    return int(bool(failures or not tables['runs']))

if __name__=='__main__':
    raise SystemExit(main())
