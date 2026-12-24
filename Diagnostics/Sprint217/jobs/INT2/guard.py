"""Read-only checks for replay-style CSVs. No rendering, compilation or timing."""
import argparse
import csv
import hashlib
import math
import re
import statistics as st
from collections import defaultdict
from pathlib import Path

D = Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217')
H = D.parent / 'Materials211'
route = (D / 'frozen/graphics/src/apple/route.rs').read_text()
legs = [(int(float(d)), round(float(p)*1000))
        for d,p in re.findall(r'^    leg\("[^"]+", ([.\d]+), ([.\d]+), ', route, re.M)]
MAIN = 'Survey and flight'
MIRROR = 'Planar reflection'

def require(value, msg):
    if not value:
        raise ValueError(msg)

def read(file):
    with file.open(newline='') as f:
        return list(csv.DictReader(f))

def clip(ids):
    for id_ in ids:
        k = (id_-1) % 14
        for j in range(0 if 1 <= k <= 4 else -60, legs[k][0]*30):
            yield (id_, round(j*1000/30))

def verify_frames(raw):
    require(len(legs)==14 and raw, 'bad route or empty raw')
    for n,r in enumerate(raw,1):
        require(int(r['serial'])==n and 1<=int(r['id'])<=56 and r['quality']=='2'
                and r['lib']=='hardware' and r['weather']==r['vis']=='0'
                and all(math.isfinite(float(r[k])) and float(r[k])>0 for k in ('gpu_ms','encode_ms'))
                and r['pending'] in ['true','false'] and r['arm'] in ('A','B'),
                f'bad frame {n}')

def verify_static(raw,ids,reps,count):
    verify_frames(raw)
    expected = [(i,legs[(i-1)%14][1],r,s,arm,n) for i in ids for r in range(reps)
                for s,arm in enumerate(('ABBA','BAAB')[r%2]) for n in range(3,3+count)]
    require(len(expected)==len(raw), 'static frame count')
    for r,want in zip(raw,expected):
        require(r['pending']=='false' and
                tuple(int(r[k]) for k in ('id','ms','rep','slot'))+(r['arm'],int(r['frame']))==want,
                f'static placement serial {r["serial"]}')

def verify_stages(raw,stages):
    by_serial = {r['serial']:{} for r in raw}
    for x in stages:
        n = x['repeat']
        require(n in by_serial and raw[int(n)-1]['id']==x['id']
                and x['stage'] not in by_serial[n], f'bad stage key {x}')
        by_serial[n][x['stage']] = x
    for n,items in by_serial.items():
        require(MAIN in items, f'missing main serial {n}')
        for k in ('v_ms','f_ms'):
            x = float(items[MAIN][k])
            require(math.isfinite(x) and x>0, f'bad {k} serial {n}')
    return by_serial

def verify_continuous(raw,ids):
    verify_frames(raw)
    require(len({r['arm'] for r in raw})==1 and len({r['heat'] for r in raw})==1
            and int(raw[0]['heat'])>=0, 'mixed arms or thermal state')
    require([(int(r['id']),int(r['ms'])) for r in raw]==list(clip(ids)), 'missing or shifted flight tick')

def verify_policy(raw,states,pair,sources,stages=None):
    """Normalized 217 state rows for static time/stages or free flight. No image mode."""
    require(pair in ['AA','AB','AC','BB','BC','CC'], 'unknown semantic pair')
    require(len(raw)==len(states)>0, 'missing states')
    decisions = {}
    for r,s in zip(raw,states):
        n = r['serial']
        role = pair[0 if r['arm']=='A' else 1]
        require(s['serial']==n and s['role']==role and s['sha256']==sources[role], f'wrong program {n}')
        for k in ('sea','eligible','skip','submitted','cleared'):
            require(s[k] in ('0','1'), f'bad boolean {k} serial {n}')
        sea,eligible,skip,submitted,cleared = [s[k]=='1' for k in ('sea','eligible','skip','submitted','cleared')]
        require(sea==(role!='A') and (not skip or sea and eligible)
                and submitted==(eligible and not skip) and not cleared, f'SEA state {n}')
        if stages is not None:
            require(submitted==(MIRROR in stages[n]), f'mirror timestamp mismatch {n}')
        key = (r['id'],r['ms'],r['weather'],r['vis'],sea)
        decision = (eligible,skip)
        require(decisions.setdefault(key,decision)==decision, f'inconsistent SEA {n}')
    return decisions

def maximum_window(raw):
    measured = [r for r in raw if int(r['ms'])>=0]
    windows, skipped = [], 0
    for j in range(len(measured)-29):
        band = measured[j:j+30]
        a,b = band[0],band[-1]
        if any(x['id']!=a['id'] or int(x['serial'])!=int(a['serial'])+k
               or (k and int(x['ms'])-int(band[k-1]['ms']) not in (33,34)) for k,x in enumerate(band)):
            skipped += 1
            continue
        windows.append((sum(float(x['gpu_ms']) for x in band),a['id'],int(a['ms']),int(b['ms'])))
    require(windows, 'no contiguous 30-pose window')
    return max(windows),skipped

def counterexample(label,fn):
    try:
        fn()
    except ValueError as e:
        print('rejected',label,str(e))
    else:
        raise RuntimeError(f'failed to catch {label}')

def history():
    p = H/'run/Checked-stages-2'
    raw,stages = read(p/'raw.csv'),read(p/'stages.csv')
    verify_static(raw,[9,10,20,23,24,27,28],1,4)
    grid = verify_stages(raw,stages)
    for i in ('09','10','24','27','28'):
        for arm in ('A','B'):
            rs = [r for r in raw if r['id']==i and r['arm']==arm]
            fs = [float(grid[r['serial']][MAIN]['f_ms']) for r in rs]
            mirrors = sum(MIRROR in grid[r['serial']] for r in rs)
            print('211 stage',i,arm,'n',len(rs),'main median/range',round(st.median(fs),6),min(fs),max(fs),'mirror count',mirrors)
    counterexample('lost stage',lambda:verify_stages(raw,[x for x in stages if (x['repeat'],x['stage'])!=('89',MAIN)]))
    # Synthetic B/C: a source override with unchanged legacy right-arm-only SEA logic.
    sources = {'B':'b'*64,'C':'c'*64}
    simulated = [dict(serial=r['serial'],role=role,sha256=sources[role],sea='1',eligible='1',skip='1',submitted='0',cleared='0')
                 for r,role in zip(raw[16:32],'BBBBCCCCCCCCBBBB')]
    verify_policy(raw[16:32],simulated,'BC',sources)
    simulated[0].update(sea='0',skip='0',submitted='1')
    counterexample('left B without SEA',lambda:verify_policy(raw[16:32],simulated,'BC',sources))
    fixed = read(H/'run/Checked-time-2/raw.csv')
    verify_static(fixed,[6,9,10,11,20,23,24,25,27,28],4,8)
    print('211 time frames',len(fixed),'SEA log lines',sum(x.startswith('SEA ') for x in (H/'run/Checked-time-2/log').read_text().splitlines()))
    shifted = [dict(r) for r in fixed]
    shifted[3].update(ms='2001')
    counterexample('same arm counts, shifted ms',lambda:verify_static(shifted,[6,9,10,11,20,23,24,25,27,28],4,8))
    old = {int(r['ms']) for r in read(H/'run/M07safe-motion-2/raw.csv') if r['id']=='28'}
    grid28 = {t for i,t in clip([28]) if 7800<=t<=9100}
    print('28 motion 211',len(old),'flight 7800..9100',len(grid28),'matching',sorted(old & grid28))
    for series,ids in [('checked_flight',[9,10,11,23,24,25,27,28]),('city_flight',[20,21])]:
        pending = defaultdict(int)
        total = 0
        for order in ('ABBA','BAAB'):
            group=[]
            for j,arm in enumerate(order):
                rr=read(H/series/order/(str(j)+arm)/'raw.csv')
                verify_continuous(rr,ids)
                require(rr[0]['arm']==arm, 'arm mismatch')
                group.append(rr)
                worst,seams = maximum_window(rr)
                print('211',series,order,j,arm,'max30',worst[1:],round(worst[0],4),'excluded windows',seams)
            for x,y in ((0,1),(3,2)):
                for a,b in zip(group[x],group[y]):
                    if int(a['ms'])>=0:
                        total+=1
                        pending[a['id']] += int(a['pending']!=b['pending'])
        print(series,'paired pending disagreement',sum(pending.values()),'of',total,dict(pending))

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('mode',choices=['history','time','stages','flight'])
    cli.add_argument('root',nargs='?',type=Path)
    cli.add_argument('--ids',help='required ordered id list, comma-separated')
    cli.add_argument('--reps',type=int,default=4)
    cli.add_argument('--count',type=int,default=8)
    cli.add_argument('--pair',choices=('AA','AB','AC','BB','BC','CC'),help='also check state.csv against semantic arm slots')
    cli.add_argument('--left',type=Path,help='left hardware.metal')
    cli.add_argument('--right',type=Path,help='right hardware.metal')
    args=cli.parse_args()
    if args.mode=='history':
        history()
        return
    require(args.root and args.ids,'supply root and --ids')
    ids=list(map(int,args.ids.split(',')))
    records=read(args.root/'raw.csv')
    stages=None
    if args.mode=='flight':
        verify_continuous(records,ids)
        print('max GPU ms / id / start ms / end ms; excluded',maximum_window(records))
    else:
        verify_static(records,ids,args.reps,args.count)
        if args.mode=='stages':
            stages=verify_stages(records,read(args.root/'stages.csv'))
    if args.pair or args.left or args.right:
        require(args.pair and args.left and args.right, 'supply --pair, --left and --right together')
        hashes=[hashlib.sha256(p.read_bytes()).hexdigest() for p in (args.left,args.right)]
        if args.pair[0]==args.pair[1]:
            require(hashes[0]==hashes[1], 'self-control source mismatch')
        decisions=verify_policy(records,read(args.root/'state.csv'),args.pair,dict(zip(args.pair,hashes)),stages)
        print('Arm records and SEA consistency checked within this run:',len(decisions),'view/policy keys')
    else:
        print('Frame placement checked. Arm identity and SEA unverified.')
    print('Cache validity, timing and visual acceptance remain separate.')

if __name__=='__main__':
    main()
