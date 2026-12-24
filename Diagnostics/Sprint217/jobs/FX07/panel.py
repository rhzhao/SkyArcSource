#!/usr/bin/env python3
"""Sprint 217 Arc07 fixed poses. Read every completed stock time run once, no runtime calls.

python3 -B panel.py --out NEW_NAME
NEW_NAME is a new directory within FX07. No job, camera or round selection.
"""
import argparse
import csv
import hashlib
import io
import json
import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D
from functools import lru_cache
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
STOCK = HERE.parents[1] / 'stock'
PROOF = STOCK / 'proof'
SCORE = HERE / 'stock_score_217.py'
SCORE_PIN = '41751116e3a0807a7b0a14b89fef5f5bf662325538bf7ccdd24daa493f1fddaf'
ROUTE_PIN = 'f2113093268d3284f35eac6fdb260ff97ca33cd7120797907987bd63936527a3'
PINS = dict(AA='03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513',
            M03stable='f5e8354e147647c4874cdb1325f52a67e3660409a91940034ed9836710b740df')
EXE = '10d0bdcc262f82c99ae29f86840a1d530f8e56be766ad0ed888a016a685d2fa8'
if hashlib.sha256(SCORE.read_bytes()).hexdigest() != SCORE_PIN:
    raise SystemExit('FX07 scorer changed')
import stock_score_217 as sc

SIZES = {'2':'2853x2007', '1':'1536x1081'}
FOCUS = '27 20 21 28 23 24 13 06 07 14 09 10'.split()
# route::LEGS[].photo, verified against the pinned source at startup.
TIMES = [5000,7000,3500,2000,4500,2000,3600,2200,2500,2000,2400,2300,2500,7850]
COLUMNS = 'id ms weather vis lib quality rep slot arm frame serial heat gpu_ms encode_ms allocated pending sea skip'.split()
EXTRA = 'kind size control_set target_set'.split()
HEAD = sc.HEAD + EXTRA
TRIAL = 'job id rep'.split()
INFO = 'job spec status reason started finished manifest_sha raw_sha log_sha control_set target_set path'.split()
DETAIL = ('n_jobs n_jobs_valid refs min_gain max_gain positive negative zero delta95 delta99 '
          'cpu95_delta cpu99_delta threshold3 AA_n AA_ABBA AA_BAAB AA_max BB_n BB_ABBA BB_BAAB BB_max '
          'calibration_3_each_order need_review').split()
ORDER = 'order n frames_arm paired_ms min_gain max_gain positive negative zero P95_A P95_B P99_A P99_B cpu_A cpu_B cpu95_A cpu95_B cpu99_A cpu99_B refs'.split()
FIXED = {'AA':'A', 'BB':'B', 'Checked':'B', 'SEA':'SEA', 'M03stable':'M03stable'}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def hashset(manifest):
    return sc.digest(''.join(h+'  '+n+'\n' for n,h in sorted(manifest.items())).encode())


def pose(i, q):
    leg = int(i) - 1
    lib = 'hardware' if q=='2' else ['daylight','clear_dusk','hardware','nocturnal'][leg//14]
    return dict(id=i, ms=str(TIMES[leg%14]), weather='0', vis='0', lib=lib, quality=q)


def check_route():
    data = (STOCK/'frozen/graphics/src/apple/route.rs').read_bytes()
    require(sc.digest(data)==ROUTE_PIN, 'unexpected route')
    photos = re.findall(r'\bleg\("[^"]+", [\d.]+, ([\d.]+), (?:true|false)\)', data.decode())
    require([int(D(s)*1000) for s in photos]==TIMES, 'photo times differ')


@lru_cache(None)
def library_set(name):
    path = PROOF/name
    libs = {p.name:sc.digest(p.read_bytes()) for p in sorted(path.glob('*.metal'))}
    require(len(libs)==7 and set(libs)=={x+'.metal' for x in
             'apple clear_dusk daylight hardware night nocturnal post'.split()}, 'bad library set '+name)
    sha = hashset(libs)
    if name in PINS:
        require(sha==PINS[name], 'wrong stock freeze '+name)
    checksum = STOCK/'A1.sha256' if name=='AA' else path/'SHA256SUMS'
    if checksum.is_file():
        require(sha==sc.digest(checksum.read_bytes()), 'proof checksum '+name)
    return libs


def diagnostic(name):
    if 'PH' in name or 'Lake' in name or (PROOF/name/'diagnostic.json').exists():
        return True
    src = PROOF/name/'source.json'
    return src.is_file() and json.loads(src.read_bytes()).get('diagnostic') is True


def identify(name):
    require(re.fullmatch('[A-Za-z0-9_]+',name), 'invalid arm name')
    key = {'SEA':'AA','BB':'M03stable','Checked':'M03stable'}.get(name,name)
    sea = int(name in ('SEA','BB','Checked') or name.startswith('Mix'))
    return FIXED.get(name,name), library_set(key), sea


def metadata(d, entry):
    data = (d/'inputs.json').read_bytes()
    entry['manifest_sha'] = sc.digest(data)
    info = json.loads(data)
    entry['spec'] = info['spec']
    name,mode,q,ids,*suffix = info['spec'].split(':')
    require(re.fullmatch('[A-Za-z0-9_]+',name), 'bad name')
    left,right = name.split('XvsX') if 'XvsX' in name else ('AA',name)
    probe = diagnostic(left) or diagnostic(right)
    if mode!='time' or probe:
        entry.update(status='excluded', reason=('diagnostic/' if probe else '')+mode)
        return None
    require(d.name=='-'.join([name,mode,q]+suffix), 'spec/path mismatch')
    require(q in SIZES and info['aircraft']=='Arc07' and info['binary']==EXE, 'quality/Arc07/stock executable mismatch')
    wanted = [sc.camera(i) for i in ids.split(',')]
    require(wanted and len(set(wanted))==len(wanted), 'duplicate ID')
    start = float(info['started'])
    end = float((d/'ok').read_text())
    require(math.isfinite(start) and math.isfinite(end) and 0<start<=end, 'bad completion marker')
    entry.update(started=start, finished=end)
    ln,base,ls = identify(left)
    rn,target,rs = identify(right)
    require(info['base']==left and sc.boolean(info['left_sea'])==ls and
            sc.boolean(info['right_sea'])==rs, 'base/SEA mismatch')
    require(info['control']==base and info['sources']==target, 'manifest source hashes differ from proof')
    entry.update(control_set=hashset(base), target_set=hashset(target))
    require((ln==rn)==(base==target and ls==rs), 'control arms differ or candidate aliases control')
    log = (d/'log').read_bytes()
    entry['log_sha'] = sc.digest(log)
    s = log.decode()
    expect = list(dict.fromkeys(pose(i,q)['lib'] for i in wanted))
    require('test result: ok. 1 passed; 0 failed;' in s and '211 Apple M5 Pro '+SIZES[q]+' init=' in s
            and 'Metal hardware RT • 5038538 triangles' in s
            and '23 city pages, 12659018 city triangles, 4315648 land triangles' in s, 'incomplete log/device/RT/geometry mismatch')
    require(re.findall(r'^211 loaded (\w+) ',s,re.M)==expect and
            re.findall(r'^211 reference override (\w+)$',s,re.M)==([] if left=='AA' else expect),
            'runtime library mismatch')
    require(re.findall(r'^211 (\d+) serial=(\d+) ',s,re.M)==[(i,str(128*(k+1))) for k,i in enumerate(wanted)],
            'log incomplete/time count')
    kind = ('control' if ln==rn else 'combination' if {ln,rn}=={'A','B'} else
            'component' if {ln,rn} & {'M03stable','SEA'} else 'candidate')
    # Checked and BB use the same explicit M03stable override and SEA. Only AA uses embedded code.
    reference = 'BB' if left=='Checked' else left
    common = dict(job=d.name,left=ln,right=rn,exe=EXE,base=reference,left_sea=ls,right_sea=rs,
                  kind=kind,size=SIZES[q],control_set=hashset(base),target_set=hashset(target))
    heads = {}
    for i in wanted:
        p = pose(i,q)
        lib = p['lib']+'.metal'
        heads[i] = dict(common, **p, base_sha=base[lib], target_sha=target[lib])
    return heads


def parse_raw(raw, heads):
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')),strict=True)
    require(reader.fieldnames==COLUMNS, 'invalid header')
    rows = defaultdict(list)
    previous = None
    ids = list(heads)
    for n,r in enumerate(reader,1):
        require(None not in r and None not in r.values() and r['serial']==str(n), 'bad row/serial '+str(n))
        i = r['id']
        require(i in heads and r['rep'] in list('0123'), 'bad camera/rep '+str(n))
        key = (ids.index(i),int(r['rep']))
        require(previous is None or key>=previous,'interleaved/out-of-order reps')
        previous = key
        rows[key].append(r)
    for pos,(i,h) in enumerate(heads.items()):
        sea = {'A':h['left_sea'],'B':h['right_sea']}
        for rep in range(4):
            part = rows[pos,rep]
            measured = sc.measure(rep,part,sea,False)
            why = [measured['reason']] if measured['reason'] else []
            if not part:
                why = ['missing-rep']
            if any(any(r[k]!=h[k] for k in sc.POSE) for r in part):
                why.append('wrong-pose/library/quality')
            if any(not r['allocated'].isdigit() or int(r['allocated'])<=0 for r in part):
                why.append('allocated')
            measured.update(valid=int(not why),reason='|'.join(why))
            yield dict(h, **measured,first_serial=part[0]['serial'] if part else '',
                       last_serial=part[-1]['serial'] if part else ''),part


def ingest(dirs):
    entries, jobs, seen = [], [], {}
    for d,done in dirs:
        entry = dict(job=d.name,path=str(d),status='incomplete',reason='no-ok')
        entries.append(entry)
        if not done:
            continue
        try:
            heads = metadata(d,entry)
            if heads is None:
                continue
            raw = (d/'raw.csv').read_bytes()
            entry['raw_sha'] = sc.digest(raw)
            blocks = list(parse_raw(raw,heads))
            jobs.append((entry,blocks))
        except (ValueError,TypeError,KeyError,OSError,IndexError,AttributeError,ArithmeticError,csv.Error) as err:
            entry.update(status='rejected',reason=str(err))
    accepted = []
    for entry,blocks in sorted(jobs,key=lambda pair:(pair[0]['started'],pair[0]['job'])):
        sha = entry['raw_sha']
        if sha in seen:
            entry.update(status='duplicate',reason='same raw as '+seen[sha])
            continue
        seen[sha] = entry['job']
        entry.update(status='counted',reason='')
        accepted.extend(blocks)
    return entries,accepted


def priority(i):
    return FOCUS.index(i) if i in FOCUS else len(FOCUS)+int(i)


def rank(r):
    return (-int(r['quality']),priority(r['id']),r['heat'],r['left'],r['right'])


def ref(b):
    rep = b['rep']
    return b['job']+'#'+str(rep[1] if isinstance(rep,tuple) else rep)


def signs(part):
    gains = [b['gain'] for b in part]
    return dict(min_gain=min(gains),max_gain=max(gains),positive=sum(x>0 for x in gains),
                negative=sum(x<0 for x in gains),zero=gains.count(0))


def by_order(head, good, samples, order):
    part = [b for b in good if b['order']==order]
    result = dict(head,order=order,n=len(part),frames_arm=len(part)*16,refs='|'.join(map(ref,part)))
    if not part:
        return result
    result.update(signs(part),paired_ms=median(b['gain'] for b in part))
    for side in 'AB':
        frames = [r for b in part for r in samples[b['rep']] if r['arm']==side]
        cpu = [D(r['encode_ms']) for r in frames]
        gpu = [D(r['gpu_ms']) for r in frames]
        result['cpu_'+side] = median(cpu)
        for p in (95,99):
            result[f'P{p}_{side}'] = sc.quantile(gpu,p)
            result[f'cpu{p}_{side}'] = sc.quantile(cpu,p)
    return result


def aggregate(pairs):
    groups = defaultdict(list)
    controls = defaultdict(lambda: defaultdict(list))
    standard = defaultdict(list)
    key_fields = [k for k in HEAD if k!='job']
    for b,part in pairs:
        groups[tuple(b[k] for k in key_fields)+(b['heat'],)].append((b,part))
        if b['valid'] and b['left']==b['right']:
            controls[b['control_set']][sc.match_key(b,b['heat'])].append(b)
            if b['left'] in ('A','B'):
                standard[b['quality'],b['id'],b['heat'],b['left']].append(b)
    pooled,orders,peaks = [],[],[]
    for group in groups.values():
        first = group[0][0]
        heat = first['heat']
        head = {k:first[k] for k in key_fields}
        names = list(dict.fromkeys(b['job'] for b,_ in group))
        head['job'] = '|'.join(names)
        # Raw rep 0 in a second job must never replace rep 0 in the first.
        # Scope the synthetic key only to summarize(); keep original reps in blocks and control references.
        blocks = [dict(b,rep=(b['job'],b['rep'])) for b,_ in group]
        samples = {b['rep']:part for b,(_,part) in zip(blocks,group)}
        require(len(samples)==len(blocks),'duplicate in group')
        good = [b for b in blocks if b['valid']]
        row = sc.summarize(head,blocks,samples,controls[head['control_set']])
        row.update(heat=heat,n_jobs=len(names),n_jobs_valid=len({b['job'] for b in good}),
                   refs='|'.join(ref(b) for b,_ in group if b['valid']))
        # Keep allocations for valid blocks only. Excluded peaks stay in blocks.csv.
        row['allocated'] = max((b['peak'] for b in good),default='')
        for role in 'AB':
            calibration = standard[(head['quality'],head['id'],heat,role)]
            prefix = role*2+'_'
            row[prefix+'n'] = len(calibration)
            for order in sc.ORDERS:
                row[prefix+order] = sum(b['order']==order for b in calibration)
            row[prefix+'max'] = max((abs(b['gain']) for b in calibration),default='')
        row['calibration_3_each_order'] = int(all(row[name+'_'+o]>=3 for o in sc.ORDERS for name in ('AA','BB')))
        extra = []
        if good:
            row.update(signs(good),delta95=row['P95_B']-row['P95_A'],delta99=row['P99_B']-row['P99_A'],
                       cpu95_delta=row['cpu95_B']-row['cpu95_A'],cpu99_delta=row['cpu99_B']-row['cpu99_A'],
                       threshold3=D('.03')*row['A_ms'])
            if row['positive'] and row['negative']:
                extra.append('sign-reversal')
            if row['zero']:
                extra.append('zero-block')
            if head['base_sha']==head['target_sha'] and head['left_sea']==head['right_sea'] and head['kind']!='control':
                extra.append('identical-active-program')
            if head['left_sea']==head['right_sea'] and row['skip_A']!=row['skip_B']:
                extra.append('unequal-skip')
            if row['delta95']>max(D('.5'),row.get('aa_max',0)):
                extra.append('gpu95-tail')
            for side in 'AB':
                data = [(b,r) for b in good for r in samples[b['rep']] if r['arm']==side]
                require(len(data)==row['frames_arm'],'lost frames')
                for metric in ('gpu_ms','encode_ms'):
                    ranked = sorted(data,key=lambda br:D(br[1][metric]))
                    for p in (95,99,100):
                        low,weight = divmod((len(ranked)-1)*p,100)
                        indices = [(low,100-weight)] + ([(low+1,weight)] if weight else [])
                        for index,w in indices:
                            b,r = ranked[index]
                            peaks.append(dict(job=b['job'],metric=metric,percentile=p,
                                              rank=index+1,n=len(ranked),weight=D(w)/100,**r))
        row['need_review'] = '|'.join([x for x in [row.get('review',''),*extra] if x])
        pooled.append(row)
        for order in sc.ORDERS:
            orders.append(by_order(dict(head,heat=heat),good,samples,order))
    return sorted(pooled,key=rank),sorted(orders,key=rank),peaks


def coverage(rows):
    result = []
    for q in ('2','1'):
        for i in FOCUS:
            sample = [r for r in rows if r['quality']==q and r['id']==i]
            heats = sorted({r['heat'] for r in sample if r['heat'] in ('0','1','2','3')}) or ['']
            for heat in heats:
                current = [r for r in sample if r['heat']==heat]
                item = dict(quality=q,id=i,heat=heat,lib=pose(i,q)['lib'])
                task,extra = [],[]
                for pair in ('AA','BB','AB'):
                    ab = [r for r in current if r['left']+r['right']==pair and len(r['left'])==1]
                    require(len(ab)<=1,'ambiguous core pair')
                    row = ab[0] if ab else {}
                    n = row.get('n',0)
                    forward,reverse = [row.get(k,0) for k in sc.ORDERS]
                    item[pair] = f'{n} ({forward}/{reverse})'
                    if n<3 or min(forward,reverse)<1:
                        task.append(pair)
                    if pair!='AB' and min(forward,reverse)<3:
                        extra.append(f'{pair} +{max(0,3-forward)}/+{max(0,3-reverse)}')
                    if pair=='AB':
                        item['timing'] = row.get('timing','missing')
                        item['review'] = row.get('need_review','')
                item.update(retest='|'.join(task),f2_extra='|'.join(extra))
                result.append(item)
    return result



def components(rows):
    # Side-by-side only. Never infer a component by subtracting two runs.
    targets = ('A','M03stable','SEA','B')
    selected = [r for r in rows if r['left']=='A' and r['right'] in targets and r['heat'] in ('0','1','2','3')]
    cells = defaultdict(dict)
    for r in selected:
        key = tuple(r[k] for k in sc.MATCH) + (r['control_set'],)
        require(r['right'] not in cells[key], 'ambiguous component source')
        cells[key][r['right']] = r
    result = []
    for data in cells.values():
        r = next(iter(data.values()))
        item = {k:r[k] for k in ('quality','lib','id','heat','ms','base_sha')}
        needed = []
        for variant in targets:
            label = {'A':'AA','B':'AB'}.get(variant,variant)
            cell = data.get(variant,{})
            for key in ('n','ABBA','BAAB','paired_ms','threshold','timing','need_review'):
                item[label+'_'+key] = cell.get(key,'')
            if not cell or cell['n']<3 or not (cell['ABBA'] and cell['BAAB']):
                needed.append(label)
        item['missing_or_short'] = '|'.join(needed)
        item['matched_coverage'] = int(not needed)
        result.append(item)
    return sorted(result,key=lambda r:(-int(r['quality']),priority(r['id']),r['heat']))

def render(rows, entries, pairs, coverage_rows):
    statuses = Counter(e['status'] for e in entries)
    reasons = Counter(b['reason'] for b,_ in pairs if not b['valid'])
    md = ['# FX07 · Arc07 定点计时','',
          f"计入 {statuses['counted']} 批，{sum(b['valid'] for b,_ in pairs)}/{len(pairs)} 块有效。"
          f"拒绝整批 {statuses['rejected']}，重复 {statuses['duplicate']}，未完成 {statuses['incomplete']}，分账 {statuses['excluded']}。"
          f"块级排除 {dict(reasons)}。",'',
          '仅离屏整帧，单位 ms。收益为各块左减右的中位数。P99、CPU 差值按右减左，正数更慢。'
          '同热级同机位同库合并全部有效块。判定沿用 stock_score，check-image 仅进入画面复核。'
          '缺对照时门槛空白，块数不足时已列门槛只作参考。AA、BB 自比每顺序各 3 块的附加要求另列在 coverage.csv。']
    def fmt(v):
        return '—' if v is None else f'{v:+.3f}'
    for q in ('2','1'):
        md.extend(['',f'## q{q} · {SIZES[q]}','',
                   '|机位|热级|左→右|有效/总|ABBA / BAAB 收益|配对收益|门槛|ΔP99|ΔCPU 中位 / P95|初筛|警示|',
                   '|---|---|---|---|---|---|---|---|---|---|---|'])
        for r in rows:
            if r['quality']!=q or r['kind']=='control':
                continue
            fields = [r['id'],r['heat'],r['left']+'→'+r['right'],f"{r['n']}/{r['total']}",
                      ' / '.join(fmt(r.get('gain_'+o)) for o in sc.ORDERS),
                      fmt(r.get('paired_ms')),fmt(r.get('threshold')),fmt(r.get('delta99')),
                      fmt(r.get('cpu_delta'))+' / '+fmt(r.get('cpu95_delta')),r['timing'],
                      r['need_review'].replace('|',', ')]
            md.append('|'+'|'.join(fields)+'|')
    md.extend(['','## 复测','',
               '顺序为 q2 黄昏 27、20、21、28、23、24，白天辅测。q1 单独补。'
               '下列缺口按同一热级列出，禁止跨行拼样本。已达门槛的场景仍须换臂、核对画面与连续复飞。',''])
    for c in coverage_rows:
        if c['retest']:
            md.append(f"- q{c['quality']} {c['id']} 热级 {c['heat'] or '待定'} 缺 {c['retest'].replace('|','、')}")
    md.extend(['','同条件的 A/A、地形、SEA、组合并列见 components.csv，缺测留空。逐块依据见 blocks.csv，原始顺序分列 orders.csv。候选的匹配噪声、全部反例、偏差和警示见 timing.csv、review.csv。peaks.csv 逐帧列 P95、P99 插值权重与极值。'
               'stages、PH、Lake 及其他分账试验只登记在 inputs.csv，均不进入此表。'])
    return '\n'.join(md)+'\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',required=True,type=Path)
    out = (HERE/parser.parse_args().out).resolve()
    require(HERE in out.parents and not out.exists(),'--out needs a new directory in FX07')
    check_route()
    library_set('AA')
    library_set('M03stable')
    stamp = datetime.now(timezone.utc).isoformat()
    dirs = [(d,(d/'ok').is_file()) for d in sorted((STOCK/'run').iterdir()) if d.is_dir()]
    entries,pairs = ingest(dirs)
    pooled,orders,peaks = aggregate(pairs)
    coverage_rows = coverage(pooled)
    component_rows = components(pooled)
    out.mkdir()
    sc.save(out,'inputs',INFO,entries)
    sc.save(out,'blocks',HEAD+sc.BLOCK+['first_serial','last_serial'],[b for b,_ in pairs])
    sc.save(out,'orders',HEAD+['heat']+ORDER,orders)
    sc.save(out,'timing',HEAD+sc.SUMMARY+DETAIL,pooled)
    sc.save(out,'review',HEAD+sc.SUMMARY+DETAIL,
            [r for r in pooled if r['need_review'] or r['gap'] or r['timing'] in ('regression','tail')])
    sc.save(out,'coverage','quality id lib heat AA BB AB timing review retest f2_extra'.split(),coverage_rows)
    sc.save(out,'components',list(component_rows[0]) if component_rows else ['matched_coverage'],component_rows)
    sc.save(out,'peaks','job metric percentile rank n weight'.split()+COLUMNS,peaks)
    (out/'summary.md').write_text(render(pooled,entries,pairs,coverage_rows))
    audit = dict(start_utc=stamp,stock=str(STOCK),source=sc.digest(Path(__file__).read_bytes()),
                 route=ROUTE_PIN,scorer=SCORE_PIN,proof=PINS,manifest_binary=EXE,
                 jobs=Counter(e['status'] for e in entries),blocks=len(pairs),
                 valid=sum(b['valid'] for b,_ in pairs),
                 files={p.name:sc.digest(p.read_bytes()) for p in sorted(out.iterdir())})
    (out/'audit.json').write_text(json.dumps(audit,indent=2)+'\n')
    print(out, audit['jobs'],audit['valid'],'valid of',audit['blocks'])
    return 2 if not pooled or audit['jobs']['rejected'] else 0


if __name__=='__main__':
    raise SystemExit(main())
