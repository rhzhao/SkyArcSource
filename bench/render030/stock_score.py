"""Offline fixed-view paired GPU screening. Each input is LEFT:RIGHT:run-dir or LEFT:RIGHT:raw.csv.
Use A:A and B:B for same-baseline controls. No runtime invocation or image approval.
"""
import argparse
import csv
import hashlib
import io
import json
import re
from collections import defaultdict
from decimal import Decimal as D, InvalidOperation
from pathlib import Path
from statistics import median

ORDERS = ('ABBA', 'BAAB')
POSE = ('id', 'ms', 'weather', 'vis', 'lib', 'quality')
MATCH = (*POSE,'exe','left','base','base_sha','left_sea','heat')
HEAD = 'job left right id ms weather vis lib quality exe base base_sha target_sha left_sea right_sea'.split()
BLOCK = 'rep order heat valid reason frames s0 s1 s2 s3 drift_outer drift_inner drift a b gain max16a max16b peak'.split()
SUMMARY = ('n total heat ABBA BAAB gain_ABBA gain_BAAB aa aa_ABBA aa_BAAB aa_refs aa_max threshold '
           'A_ms B_ms paired_ms pct P95_A P95_B P99_A P99_B cpu_A cpu_B cpu_delta cpu95_A cpu95_B '
           'cpu99_A cpu99_B frames_arm skip_A skip_B allocated raw_slowdown timing review gap').split()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def boolean(value):
    return {'true': 1, '1': 1, 'false': 0, '0': 0}[str(value).lower()]


def camera(i):
    if not 1 <= int(i) <= 56:
        raise ValueError('id outside 01-56')
    return f'{int(i):02}'


def quantile(samples, pct):
    values = sorted(samples)
    k, rest = divmod((len(values)-1) * pct, 100)
    return values[k] + (values[min(k+1, len(values)-1)]-values[k]) * rest / 100


def measure(rep, rows, sea, legacy):
    order = ORDERS[rep % 2]
    heat = sorted({r['heat'] for r in rows})
    b = dict(rep=rep, order=order, heat='/'.join(heat), frames=len(rows))
    reasons = []
    if len(heat) != 1 or heat[0] not in '0 1 2 3'.split():
        reasons.append('heat')
    if any(r['pending'] != 'false' for r in rows):
        reasons.append('pending')
    expected = [(str(slot), arm, str(idx)) for slot, arm in enumerate(order) for idx in range(3, 11)]
    if [(r['slot'], r['arm'], r['frame']) for r in rows] != expected:
        reasons.append('slot/order/frame')
    else:
        try:
            if not legacy and any(boolean(r['sea']) != sea[r['arm']] or
                                  boolean(r['skip']) > boolean(r['sea']) for r in rows):
                reasons.append('sea/skip')
            times = [D(r['gpu_ms']) for r in rows]
            if any(not x.is_finite() or x <= 0 for x in times + [D(r['encode_ms']) for r in rows]):
                raise ValueError('timing')
            slots = [median(times[j:j+8]) for j in range(0, 32, 8)]
            a, c = (median(v for v, arm in zip(slots, order) if arm == side) for side in 'AB')
            outer, inner = (abs(x-y)/min(x,y) for x,y in [(slots[0],slots[3]),(slots[1],slots[2])])
            if max(outer, inner) >= D('.10'):
                reasons.append('drift')
            b.update(zip(('s0','s1','s2','s3'), slots))
            b.update(a=a, b=c, gain=a-c, drift_outer=outer, drift_inner=inner, drift=max(outer, inner),
                     peak=max(int(r['allocated']) for r in rows))
            for side in 'AB':
                b['max16'+side.lower()] = max(x for x,r in zip(times,rows) if r['arm']==side)
        except (ValueError, InvalidOperation, TypeError, KeyError):
            reasons.append('bad-value')
    return dict(b, valid=int(not reasons), reason='|'.join(reasons))


def load(path, left, right, legacy):
    raw = path.read_bytes()
    root = path.parent
    manifest = (root/'inputs.json').read_bytes()
    info = json.loads(manifest)
    name, mode, q, ids, *_ = info['spec'].split(':')
    if mode != 'time' or not (root/'ok').is_file():
        raise ValueError('needs completed time run')
    exe = info['binary']
    if not re.fullmatch('[0-9a-f]{64}', exe):
        raise ValueError('binary SHA-256 missing')
    if legacy and ('left_sea' in info or 'right_sea' in info):
        raise ValueError('217 metadata in legacy mode')
    if legacy:
        sea = dict(A=0, B=int(name in ('Checked', 'SEA', 'Both')))
    else:
        sea = dict(A=boolean(info['left_sea']), B=boolean(info['right_sea']))
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    required = set(POSE) | set('rep slot arm frame serial heat gpu_ms encode_ms allocated pending'.split())
    if not legacy:
        required.update(('sea', 'skip'))
    if len(set(reader.fieldnames or ())) != len(reader.fieldnames or ()):
        raise ValueError('duplicate column')
    if not required.issubset(reader.fieldnames or ()):
        raise ValueError('missing columns '+str(sorted(required-set(reader.fieldnames or ()))))
    rows = defaultdict(lambda: defaultdict(list))
    wanted = list(map(camera, ids.split(',')))
    previous = None
    for serial, r in enumerate(reader, 1):
        if None in r or None in r.values() or int(r['serial']) != serial:
            raise ValueError('row/serial '+str(serial))
        r['id'] = camera(r['id'])
        rep = int(r['rep'])
        if r['id'] not in wanted or r['quality'] != q or rep not in range(4):
            raise ValueError('id/quality/rep '+str(serial))
        key = r['id'],rep
        if previous != key and rep in rows[r['id']]:
            raise ValueError('interleaved blocks at '+str(serial))
        previous = key
        rows[r['id']][rep].append(r)
    base = left if legacy else info['base']
    if not isinstance(base,str) or not base:
        raise ValueError('missing baseline identifier')
    meta = dict(job=root.name,left=left,right=right,exe=exe,base=base,left_sea=sea['A'],right_sea=sea['B'])
    source = dict(meta,path=str(path),spec=info['spec'],
                  raw_sha=digest(raw),manifest_sha=digest(manifest))
    cases = []
    for i in wanted:
        reps = rows[i]
        first = next((r for part in reps.values() for r in part), None)
        if not first:
            continue
        pose = {k:first[k] for k in POSE}
        lib = pose['lib']+'.metal'
        if not legacy:
            period = (int(i)-1)//14
            kind = ('daylight', 'clear_dusk' if pose['weather']=='0' and pose['vis']=='0' else 'daylight', 'hardware', 'nocturnal')[period]
            if q not in ('1','2') or lib != (kind if q=='1' else 'hardware') + '.metal':
                raise ValueError('wrong 217 program for resolution and time')
            if info.get('aircraft') != 'Arc07':
                raise ValueError('wrong test airframe')
        if not re.fullmatch(r'[A-Za-z0-9_]+\.metal',lib):
            raise ValueError('bad library name')
        if legacy and 'control' not in info:
            base_sha = digest((root.parent.parent/'proof/AA'/lib).read_bytes())
        else:
            base_sha = info['control'][lib]
        target_sha = info['sources'][lib]
        if not all(re.fullmatch('[0-9a-f]{64}', h) for h in (base_sha,target_sha)):
            raise ValueError('missing source SHA-256')
        if left == right and (base_sha != target_sha or sea['A'] != sea['B']):
            raise ValueError('control arms differ')
        head = dict(meta, **pose, base_sha=base_sha, target_sha=target_sha)
        blocks = []
        for rep, part in reps.items():
            b = measure(rep,part,sea,legacy)
            if any(any(r[k]!=pose[k] for k in POSE) for r in part):
                b.update(valid=0, reason='pose-change')
            blocks.append(dict(head,**b))
        cases.append((head,blocks,reps))
    if len(set(wanted)) != len(wanted):
        raise ValueError('duplicate camera in spec')
    return source, wanted, cases


def match_key(head, heat):
    return tuple(head[k] for k in MATCH[:-1]) + (heat,)


def summarize(head, blocks, reps, controls):
    good = [b for b in blocks if b['valid']]
    heats = sorted({b['heat'] for b in good})
    aa = controls.get(match_key(head,heats[0]),[]) if len(heats)==1 else []
    row = dict(head,n=len(good),total=len(blocks),heat='/'.join(heats),aa=len(aa),
               aa_refs='|'.join(f"{b['job']}#{b['rep']}" for b in aa),timing='insufficient',
               frames_arm=16*len(good),allocated=max((b.get('peak',0) for b in blocks),default=0))
    gaps = []
    if len(heats)>1:
        gaps.append('mixed-heat')
    if len(heats)==1 and not aa:
        key = match_key(head,heats[0])
        diffs = [[k for k,a,b in zip(MATCH,key,other) if a!=b] for other in controls if other[0]==key[0]]
        nearest = '+'.join(min(diffs,key=len)) if diffs else 'no-valid-control-for-id'
        gaps.append('aa-mismatch-'+nearest)
    for prefix, part in [('',good), ('aa_',aa)]:
        if len(part)<3:
            gaps.append(prefix+'n<3')
        for order in ORDERS:
            gains = [b['gain'] for b in part if b['order']==order]
            row[prefix+order] = len(gains)
            if not gains:
                gaps.append(prefix+'missing-'+order)
            elif not prefix and len(heats)==1:
                row['gain_'+order] = median(gains)
    row['gap'] = '|'.join(gaps)
    if len(heats)!=1:
        return row

    a, c, gain = (median(b[k] for b in good) for k in ('a','b','gain'))
    row.update(A_ms=a, B_ms=c, paired_ms=gain, pct=100*gain/a, raw_slowdown=int(gain<0))
    for arm in 'AB':
        part = [r for b in good for r in reps[b['rep']] if r['arm']==arm]
        gpu = [D(r['gpu_ms']) for r in part]
        cpu = [D(r['encode_ms']) for r in part]
        row['cpu_'+arm] = median(cpu)
        for p in [95,99]:
            row[f'P{p}_{arm}'] = quantile(gpu,p)
            row[f'cpu{p}_{arm}'] = quantile(cpu,p)
        if 'skip' in part[0]:
            row['skip_'+arm] = sum(boolean(r['skip']) for r in part)
    row['cpu_delta'] = row['cpu_B']-row['cpu_A']
    flags = []
    for side in 'AB':
        if row.get('skip_'+side,0) not in (0,row['frames_arm']):
            flags.append('variable-skip-'+side)
    if row['cpu_delta'] > D('.10'):
        flags.append('cpu-med+0.10')
    if row['cpu95_B']-row['cpu95_A'] > D('.20'):
        flags.append('cpu95+0.20')
    if row['P99_B']-row['P99_A'] > D('.5'):
        flags.append('gpu99+0.50')
    if gain < 0:
        flags.append('gpu-slower')
    if aa:
        noise = max(abs(b['gain']) for b in aa)
        threshold = max(noise,D('.03')*a,D('.5'))
        row.update(aa_max=noise,threshold=threshold)
        if max(noise,D('.03')*a)<gain<=D('.5'):
            flags.append('small-signal')
        if not gaps:
            row['timing'] = 'noise'
            if head['left']==head['right']:
                row['timing'] = 'control'
            elif gain > threshold and all(b['gain']>0 for b in good):
                tail = row['P95_B']-row['P95_A'] > max(noise,D('.5'))
                row['timing'] = 'tail' if tail else 'check-image'
            elif -gain > threshold and all(b['gain']<0 for b in good):
                row['timing'] = 'regression'
    row['review'] = '|'.join(flags)
    return row


def save(out, name, fields, rows):
    with (out/(name+'.csv')).open('x', newline='') as f:
        writer = csv.DictWriter(f,fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: round(x,9) if isinstance(x,D) else x for k,x in row.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out','-o',required=True,type=Path,help='new output directory')
    parser.add_argument('--legacy-211', action='store_true',help='211 historical audit ONLY')
    parser.add_argument('--expect',default='',help='additional expected IDs per job, e.g. 27,20,21,28')
    parser.add_argument('pairs',nargs='+',metavar='LEFT:RIGHT:RUN')
    args = parser.parse_args()
    expected = {camera(i) for i in args.expect.split(',') if i}
    sources, cases, gaps, seen = [], [], [], set()
    controls = defaultdict(list)
    failed = False
    for token in args.pairs:
        try:
            left,right,run = token.split(':',2)
            if not left or not right or not run:
                raise ValueError('need LEFT:RIGHT:RUN')
            p = Path(run).resolve()
            source,wanted,batch = load(p/'raw.csv' if p.is_dir() else p,left,right,args.legacy_211)
            if any(s['job']==source['job'] for s in sources):
                raise ValueError('ambiguous duplicate run name')
            if source['raw_sha'] in seen:
                raise ValueError('duplicate raw.csv')
            seen.add(source['raw_sha'])
            sources.append(source)
            cases.extend(batch)
            for missing in sorted((expected | set(wanted))-{h['id'] for h,_,_ in batch}):
                gaps.append([source['job'],missing,'','missing-id'])
            for head,blocks,reps in batch:
                for rep in sorted(set(range(4))-set(reps)):
                    gaps.append([head['job'],head['id'],rep,'missing-rep'])
                for b in blocks:
                    if not b['valid']:
                        gaps.append([b['job'],b['id'],b['rep'],b['reason']])
                    elif left==right:
                        controls[match_key(head,b['heat'])].append(b)
        except (ValueError,KeyError,OSError,TypeError,csv.Error) as err:
            gaps.append([token,'','',str(err)])
            failed = True
    results = []
    for head,blocks,reps in cases:
        row = summarize(head,blocks,reps,controls)
        results.append(row)
        if row['gap']:
            gaps.append([row['job'],row['id'],'',row['gap']])
    args.out.mkdir(parents=True,exist_ok=False)
    save(args.out,'inputs','job left right exe left_sea right_sea path spec base raw_sha manifest_sha'.split(),sources)
    save(args.out,'blocks',HEAD+BLOCK,[b for _,blocks,_ in cases for b in blocks])
    save(args.out,'timing',HEAD+SUMMARY,results)
    fields = ['job','id','rep','reason']
    save(args.out,'gaps',fields,[dict(zip(fields,r)) for r in gaps])
    print(f'{len(sources)} runs, {len(results)} cases, {len(gaps)} gaps/exclusions in {args.out}')
    return 2 if failed or not results else 0


if __name__=='__main__':
    raise SystemExit(main())
