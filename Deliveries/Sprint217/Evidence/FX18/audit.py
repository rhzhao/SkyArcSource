"""Offline Sprint217 replay3, grid photo/time only. No host invocation or image export."""
import argparse, csv, hashlib, json, os, re
from collections import defaultdict
from datetime import datetime
from decimal import Decimal as M
from pathlib import Path
from statistics import median as med

HERE = Path(__file__).resolve().parent
S = HERE.parents[1] / 'stock'
os.environ['TMPDIR'] = str(HERE)
for var in ('OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','OMP_NUM_THREADS'):
    os.environ[var] = '1'
import numpy as np
from PIL import Image

EXE = 'c656804950a8f4c645bc267a028af75771e3f92c265b9e983388a1a9033c9dfe'
GRIDS = ['efc7e84e05e1a723','ef32d54cdc7f1368']
MASKS = ('00','01','10','11')
POSE = dict(zip('27 20 21 28 13 06 07 14'.split(), '2500 2000 3600 7850'.split()*2))
PAIRS = [('AA',0,3),('BB',1,2),('AB',0,1),('AB2',3,2)]
METRICS = 'n gt8 gt32 peak x y alpha'.split()
CANON = '822e0ebffd44b1e7b92f0a8b39e3182e3fe897ca1d83c70824644690c808f8cf'

def need(ok, msg):
    if not ok:
        raise ValueError(msg)

def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for data in iter(lambda: f.read(1<<20), b''):
            h.update(data)
    return h.hexdigest()

def frozen():
    proof = S/'proof/M03stable'
    need(sha(proof/'SHA256SUMS') == 'f5e8354e147647c4874cdb1325f52a67e3660409a91940034ed9836710b740df', 'shader list drift')
    libs = {p.name:sha(p) for p in proof.glob('*.metal')}
    need(libs == {k:v for v,k in map(str.split,(proof/'SHA256SUMS').read_text().splitlines())}, 'library drift')
    need(sha(S/'replay3') == EXE, 'replay3 drift')
    return libs

def rows(path, header):
    with path.open(newline='') as f:
        r = csv.reader(f, strict=True)
        need(next(r,[]) == header.split(), path.name+' columns')
        data = list(r)
    need(all(len(row)==len(header.split()) for row in data), path.name+' width')
    return data

def delta(a, b, points=None):
    # Track the first row-major RGB peak and count alpha separately, like diff211.
    if a == b:
        return [0]*7
    with Image.open(a) as left, Image.open(b) as right:
        n = g8 = g32 = peak = x = y = alpha = 0
        for top in range(0,2007,96):
            box = (0, top, 2853, min(2007,top+96))
            u,v = [np.asarray(im.crop(box),dtype=np.int16) for im in (left,right)]
            d = np.abs(u-v)
            rgb = d[:,:,:3].max(axis=2)
            n += np.count_nonzero(rgb)
            g8 += np.count_nonzero(rgb>8)
            g32 += np.count_nonzero(rgb>32)
            alpha += np.count_nonzero(d[:,:,3])
            if rgb.max() > peak:
                peak = int(rgb.max())
                dy,x = divmod(int(rgb.argmax()),2853)
                y = dy+top
            if points is not None:
                for j,i in zip(*np.nonzero(rgb | d[:,:,3])):
                    if len(points) >= 512:
                        break
                    points.append([int(i),int(j)+top,*u[j,i].tolist(),*v[j,i].tolist()])
    return [n,g8,g32,peak,x,y,alpha]

def photo(root, tag, mask, cam, diffs, files):
    paths, digests, samples, pairs, pixels = [], [], [], [], []
    for j,kind in enumerate(('A','B','repeatBB','repeatAA')):
        p = root/kind/(cam+'.png')
        stored = p.is_file()
        if j>=2 and not stored:
            need(not any(map(int,diffs[3-j][7:])), 'missing changed repeat')
            p,h = paths[3-j],digests[3-j]
        else:
            h = sha(p)
            if h not in files:
                with Image.open(p) as im:
                    need((im.format,im.mode,im.size)==('PNG','RGBA',(2853,2007)), 'image format')
                    im.verify()
                files[h] = p
        paths.append(p)
        digests.append(h)
        table = mask[int(j in (1,2))]
        samples.append([tag,cam,j,table,int(stored),str(p.relative_to(S/'run')),h])
        ref = S/'run/BBXvsXBB-photo-2-grid00w/A'/(cam+'.png')
        if ref.is_file() and h!=sha(ref):
            need(cam!='21' or sha(ref)==CANON, '21 reference drift')
            pts = []
            delta(ref,p,pts)
            pixels.extend([[tag,cam,j,table,*pt] for pt in pts])
    for row,(name,a,b) in zip(diffs,PAIRS):
        values = delta(files[digests[a]],files[digests[b]])
        need(row[6]==name and list(map(int,row[7:]))==values, f'{cam} {name} diff mismatch')
        pairs.append([tag,cam,mask,name,*values])
    return samples,pairs,pixels

def block(tag, cam, mask, rep, data):
    order = ('ABBA','BAAB')[rep%2]
    gpu = [M(r[12]) for r in data]
    slots = [med(gpu[k:k+8]) for k in range(0,32,8)]
    drift = [abs(x-y)/min(x,y) for x,y in [(slots[0],slots[3]),(slots[1],slots[2])]]
    heat = sorted({r[11] for r in data})
    reasons = []
    if len(heat)!=1 or heat[0] not in ('0','1','2','3'):
        reasons.append('heat')
    if max(drift)>=M('.10'):
        reasons.append('drift')
    # In 10 the stock table is B. For identical tables retain signed A-B noise.
    old = 'B' if mask=='10' else 'A'
    a,b = [med(t for t,arm in zip(slots,order) if (arm==old)==is_old) for is_old in (True,False)]
    return dict(run=tag,id=cam,mask=mask,rep=rep,order=order,selected=''.join(mask[int(i=='B')] for i in order),
                heat='/'.join(heat),invalid='+'.join(reasons),s0=slots[0],s1=slots[1],s2=slots[2],s3=slots[3],
                outer=drift[0],inner=drift[1],left=a,right=b,gain=a-b,old=old,data=data)

def inspect(root, libs, files):
    m = re.fullmatch(r'BBXvsXBB-(photo|time)-2-(grid([01]{2})[A-Za-z0-9_]*)',root.name)
    need(m, 'outside fixed grid protocol')
    mode,tag,mask = m.groups()
    timed = mode=='time'
    log = (root/'log').read_text()
    alarm = re.findall(r'FX08 IMAGE ALARM (\d+)\.png mask=([01]{2})',log)
    ok = (root/'ok').is_file()
    need((ok and 'test result: ok. 1 passed' in log and 'FAILED' not in log and not alarm) or
         (not timed and not ok and len(alarm)==1 and 'test result: FAILED.' in log), 'unfinished or failed')
    cfg = json.loads((root/'inputs.json').read_text())
    name,kind,q,ids,key = cfg['spec'].split(':')
    need((name,kind,q,key)==('BBXvsXBB',mode,'2',tag) and cfg['aircraft']=='Arc07' and cfg['base']=='BB'
         and cfg['binary']==EXE and cfg['sources']==cfg['control']==libs
         and cfg['left_sea']==cfg['right_sea']==1, 'mixed inputs')
    wanted = [f'{int(i):02d}' for i in ids.split(',')]
    need(set(wanted)<=set(POSE) and len(set(wanted))==len(wanted), 'unexpected pose')
    cams = wanted if ok else wanted[:wanted.index(alarm[0][0])+1]
    if ok:
        need(0 < cfg['started'] < float((root/'ok').read_text()),'bad completion marker')
    if alarm:
        need(mask in ('01','10') and alarm[0][1]==mask, 'alarm mask')
    need(re.findall(r'FX08 M217_BOUND=(\S+) M211_SEA=(\S+) aircraft=(\S+)',log)==[(mask,'11','Arc07')], 'mask log')
    for phrase in ('211 Apple M5 Pro 2853x2007','hardware RT • 5038538 triangles','211 reference override hardware',
                   '211 loaded hardware','FX08 entries=663106 ','FX08 bytes_each=10609696 ',
                   'FX08 unchanged_xyw_guard_tail=true grid0='+GRIDS[0]+' grid1='+GRIDS[1]):
        need(log.count(phrase)==1, phrase)
    need(re.findall(r'FX08 period=(\w+) .*?interior=529984 .*?lower=(\d+) zero=(\d+) max_drop=(\d+)',log)
         ==[('Day','2470','481','1495'),('Dusk','5115','373','1564')], 'channel audit')
    costs = {k:M(v) for k,v in re.findall(r'(copy|build[01]|upload[01]|audit)_ms=([\d.]+)',log)}
    need(len(costs)==6 and min(costs.values())>0, 'build costs')
    stem = 'id ms weather vis lib quality '
    pre = stem+'rep slot arm '
    slots = rows(root/'bound217.csv',pre+'mask selected first_serial last_serial sea skip')
    raw = rows(root/'raw.csv',pre+'frame serial heat gpu_ms encode_ms allocated pending sea skip')
    diff = rows(root/'diff.csv',stem+'pair '+' '.join(METRICS))
    reps, count = (4,8) if timed else (1,1)
    need(len(slots)==len(cams)*4*reps and len(raw)==len(slots)*count and len(diff)==(0 if timed else len(slots)), 'truncated tables')
    sea = re.findall(r'^SEA (.*)$',log,re.M)
    need(len(sea)==len(slots),'SEA events')
    photos,pairs,px,blocks = [],[],[],[]
    for i,cam in enumerate(cams):
        base = [cam,POSE[cam],'0','0','hardware','2']
        for rep in range(reps):
            start = (i*reps+rep)*4
            for slot,arm in enumerate(('ABBA','BAAB')[rep%2]):
                j = start+slot
                meta = base+[str(rep),str(slot),arm]
                lo = j*count
                need(slots[j]==meta+[mask,mask[int(arm=='B')],str(lo+1),str(lo+count),'1','0'], f'slot {j}')
                need(sea[j]==f'{cam} {POSE[cam]} {arm} {slot} skip=false', f'SEA {j}')
                for idx,r in enumerate(raw[lo:lo+count]):
                    need(r[:11]==meta+[str(idx+(3 if timed else 0)),str(lo+idx+1)] and r[15:]==['false','1','0']
                         and int(r[14])>0 and all(M(t).is_finite() and M(t)>0 for t in r[12:14]), f'raw {lo+idx+1}')
            if timed:
                blocks.append(block(tag,cam,mask,rep,raw[start*8:start*8+32]))
            else:
                batch = diff[start:start+4]
                need(all(r[:6]==base for r in batch),'diff metadata')
                pics,results,points = photo(root,tag,mask,cam,batch,files)
                photos.extend(pics)
                pairs.extend(results)
                px.extend(points)
    changed = sorted({r[1] for r in pairs if r[4] or r[-1]})
    need(mask in ('00','11') or changed==[a[0] for a in alarm], 'alarm mismatch')
    verified = (root/'verified.json').is_file()
    if verified:
        v = json.loads((root/'verified.json').read_text())
        need(ok and not changed and [v[k] for k in ('candidate','mode','mask','slots','grids','binary')]==
             [name,mode,mask,len(slots),GRIDS,EXE], 'stale verified.json')
    status = 'alarm' if alarm else 'control_noise' if changed else 'checked' if verified else 'awaiting_verification'
    info = dict(status=status,mode=mode,mask=mask,tag=tag,requested=wanted,captured=cams,changed=changed,
                slots=len(slots),frames=len(raw),heat=sorted({r[11] for r in raw}),costs_ms=costs,
                sha256={p.name:sha(p) for p in sorted(root.iterdir()) if p.is_file()})
    return info,photos,pairs,px,blocks

def quantile(values, pct):
    v = sorted(values)
    i,r = divmod((len(v)-1)*pct,100)
    return v[i] + (v[min(i+1,len(v)-1)]-v[i])*r/100

def timing(blocks):
    groups = defaultdict(list)
    batches = {'time'}
    for b in blocks:
        batches.add(b['run'][6:])
        if not b['invalid']:
            groups[b['run'][6:],b['id'],b['mask']].append(b)
    for key in sorted(batches):
        for cam in POSE:
            buckets = {m:groups[key,cam,m] for m in MASKS}
            gaps = [m for m,bs in buckets.items() if len(bs)<3 or len({b['order'] for b in bs})!=2]
            heats = {b['heat'] for bs in buckets.values() for b in bs}
            if len(heats)>1:
                gaps.append('heat')
            noises = [max((abs(b['gain']) for b in buckets[m]),default=None) for m in ('00','11')]
            for mask in ('01','10'):
                bs = buckets[mask]
                row = [key,cam,mask,'/'.join(sorted(heats)),*(len(buckets[m]) for m in MASKS),*noises]
                if mask in gaps or 'heat' in gaps:
                    yield row+['insufficient','+'.join(gaps)]+['']*15
                    continue
                old,new,gain = (med(b[k] for b in bs) for k in ('left','right','gain'))
                limit = None if gaps else max(*noises,M('.5'),M('.03')*old)
                gains = [med(b['gain'] for b in bs if b['order']==o) for o in ('ABBA','BAAB')]
                arms = [[r for b in bs for r in b['data'] if (r[8]==b['old'])==side] for side in (True,False)]
                p95,p99,cpu,c95 = [[quantile([M(r[k]) for r in arm],q) for arm in arms]
                                    for k,q in ((12,95),(12,99),(13,50),(13,95))]
                flags = list(gaps)
                for pair,t,label in ((p95,max([M('.5')]+[v for v in noises if v is not None]),'p95'),(p99,M('.5'),'p99'),
                                     (cpu,M('.1'),'cpu50'),(c95,M('.2'),'cpu95')):
                    if pair[1]-pair[0]>t:
                        flags.append(label)
                status = 'noise_or_mixed'
                if gaps:
                    status = 'insufficient'
                elif gain>limit and all(b['gain']>0 for b in bs):
                    status = 'review_tail' if flags else 'signal_only'
                elif -gain>limit and all(b['gain']<0 for b in bs):
                    status = 'regression'
                yield row+[status,'+'.join(flags),old,new,gain,100*gain/old,limit,*gains,*p95,*p99,*cpu,*c95]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',required=True,help='fresh local result ID, e.g. check01')
    key = parser.parse_args().out
    need(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}',key),'use a new local ID')
    out = HERE/key
    out.mkdir()
    libs = frozen()
    runs,files,photos,pairs,pixels,blocks = {},{},[],[],[],[]
    summary = dict(at=datetime.now().astimezone().isoformat(),binary=EXE,grids=GRIDS,shaders=libs,runs=runs,
                   disposition='HOLD: pixel alarms and missing ray-level proof cannot be cleared by timing')
    k = S.parents[2]/'Workspace/SkyArcEngine/bench/render030'
    summary['inputs'] = {str(p):sha(p) for p in (Path(__file__),k/'bound_run.py',k/'run.py',
        S/'grid.sh',S/'grid.log',S/'recheck.sh',S/'recheck.log',S/'bound-edits.json',S/'hostfix.log',
        S/'hostbound/bench/render025/replay.rs',*(S/'hostbound/graphics/src/apple'/(f+'.rs')
        for f in ('trace','inputs','scene','route')))}
    for root in sorted((S/'run').glob('*grid*')):
        try:
            info,shots,results,pts,bs = inspect(root,libs,files)
        except (ValueError,KeyError,IndexError,OSError,csv.Error,ArithmeticError,TypeError,AttributeError) as e:
            runs[root.name] = dict(status='excluded',reason=str(e))
            continue
        runs[root.name] = info
        photos.extend(shots)
        pairs.extend(results)
        pixels.extend(pts)
        if info['status']=='checked':
            blocks.extend(bs)
    def save(name,fields,data):
        with (out/(name+'.csv')).open('x',newline='') as f:
            w = csv.writer(f)
            w.writerow(fields.split())
            for r in data:
                need(len(r)==len(fields.split()),name+' width')
                w.writerow([round(x,9) if isinstance(x,M) else x for x in r])
    save('samples','run id slot table stored path png_sha256',photos)
    save('pairs','run id mask pair '+' '.join(METRICS),pairs)
    save('pixels21','run slot table x y refR refG refB refA R G B A',([r[0],*r[2:]] for r in pixels if r[1]=='21'))
    save('pixels','run id slot table x y refR refG refB refA R G B A',pixels)
    cols = 'run id mask rep order selected heat invalid s0 s1 s2 s3 outer inner left right gain old'
    save('blocks',cols,([b[k] for k in cols.split()] for b in blocks))
    screen = list(timing(blocks))
    save('timing','key id mask heat n00 n01 n10 n11 noise00 noise11 status gaps_or_flags stock fx02 gain pct limit ABBA BAAB gpu95_stock gpu95_fx02 gpu99_stock gpu99_fx02 cpu50_stock cpu50_fx02 cpu95_stock cpu95_fx02',screen)
    summary['both_directions_signal_only'] = [[a[0],a[1]] for a,b in zip(screen[::2],screen[1::2])
                                             if a[10]==b[10]=='signal_only']
    summary['time_checked_blocks'] = len(blocks)
    summary['time_valid_blocks'] = sum(not b['invalid'] for b in blocks)
    summary['checked_photo_ids'] = {m:[i for i in POSE if any(x.get('mode')=='photo' and x['status']=='checked' and
        x['mask']==m and i in x['captured'] for x in runs.values())] for m in MASKS}
    summary['checked_time_ids'] = {m:[i for i in POSE if any(b['mask']==m and b['id']==i for b in blocks)] for m in MASKS}
    summary['nonzero_pairs'] = [r for r in pairs if r[4] or r[-1]]
    summary['21'] = {}
    for t in '01':
        sample = [r for r in photos if r[1]=='21' and r[3]==t]
        summary['21'][t] = dict(slots=len(sample),saved=sum(r[4] for r in sample),different=sum(r[-1]!=CANON for r in sample))
    (out/'summary.json').write_text(json.dumps(summary,indent=2,default=str)+'\n')
    print(out,summary['disposition'])
    for k,v in runs.items():
        print(k,v['status'],v.get('reason',''))
    print('21',summary['21'],'time blocks',len(blocks))

if __name__=='__main__':
    main()
