"""Bounded CPU census. The only draw ranges consumed are the archived A intervals."""
import csv
import hashlib
import io
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from collections import defaultdict,Counter

from check_cpu import HERE,D,A,compile_unit
from archive import CASES,ROOT,raw
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

OLD=D/'jobs/05/Stop221/V1'
DISTRICTS=[A/f'graphics/assets/atlas{a}/{i:02d}.z' for i,a in enumerate([150,150,152,152,150,152,150,154],1)]
SHADERS=[D/f'baseline/A1/{n}.metal' for n in ('apple','hardware','daylight','clear_dusk','nocturnal','night')]


def static():
    survey=(A/'graphics/src/world/survey.rs').read_text()
    scene=(A/'graphics/src/apple/scene.rs').read_text()
    pipe=(A/'graphics/src/apple/pipeline.rs').read_text()
    assert 'FACADE_STRIDE == 24' in survey and 'SURVEY_STRIDE == 28' in survey
    assert '[(Float3, 0), (Char4, 12), (Float, 16), (Short2, 20)]' in pipe
    assert 'facade_depth: pipe("facade_depth_vs", "")?' in pipe
    assert 'if hardware.is_none() && direct && self.cell != Some(cell)' in scene
    assert 'filter(|_| v.rays && v.quality != 0 && !v.preview)' in scene
    assert scene.index('b.add(&m, false)')<scene.index('pages.push(Geometry::district(d, m))')
    for path in SHADERS:
        text=path.read_text()
        for entry in ('facade_depth_vs','district_vs'):
            body=text.split('vertex '+entry+'Output '+entry+'(',1)[1].split('\n}',1)[0]
            out=body.split('return ',1)[1]
            assert 'g.district' in body and 'g.origin' in body
            assert re.search(r'float4\(\w+\.p - \w+\.xyz, 1\.0\)',out)
            assert 'normal_material' not in out and 'discard' not in body
            if entry=='facade_depth_vs':
                assert all(f in body for f in ('.normal_material','.u,','.vw'))
        print(path.name,'depth results use position. Full Facade inputs still declared and assembled.')
    print('District depth gated by hardware.is_none() && direct && changed cell. Hardware-RT fixed route: no such depth pass.')


def records(name):
    with (OLD/'evidence'/name).open(newline='') as f:
        for row in csv.DictReader(f):
            if row['basis']=='vo_model':
                yield {k:int(v) for k,v in row.items() if k not in ('basis','parent_ends')} | (
                    {'ends':list(map(int,row['parent_ends'].split('|')))} if 'parent_ends' in row else {})


def signed_pages(period):
    group,name,=next((g,n) for g,n,a,p in CASES if a=='VO' and p==period)
    root=ROOT/group/name
    import json
    body=raw(root/'data/v3.pages.csv')
    receipt=raw(root/'complete.json')
    assert hashlib.sha256(receipt).hexdigest() in json.loads(raw(root.parent/'finished.json'))['runs']
    assert hashlib.sha256(body).hexdigest()==json.loads(receipt)['hashes']['data/v3.pages.csv']
    return [{k:int(v) for k,v in r.items()} for r in csv.DictReader(io.StringIO(body.decode()))]


def narrow(low,high):
    if not 0<=low<=high<2**32: raise ValueError('bad absolute index bounds')
    return high-low<=65534


def model(parent_bytes):
    assert narrow(70000,135534) and not narrow(70000,135535)
    assert narrow(0,65534) and not narrow(0,65535)
    assert narrow(0,20) and narrow(70000,70001) and not narrow(0,70001)
    groups=defaultdict(list)
    rows=[]
    for line in csv.DictReader(io.StringIO(parent_bytes.decode())):
        t={k:int(v) for k,v in line.items()}
        page=groups[t['page']]
        assert t['tile']==len(page) and t['start']==(page[-1]['end'] if page else 0)
        assert t['start']<t['end'] and t['end']%3==0 and t['max_ix']<t['page_vertices']
        page.append(t)
    assert list(groups)==list(range(1,23))
    totals=Counter()
    for page,tiles in groups.items():
        nv=tiles[0]['page_vertices']
        width=2 if nv<=65536 else 4
        ni=tiles[-1]['end']
        hits=sum(t['refs_65535'] for t in tiles)
        assert nv==sum(t['unique_vertices'] for t in tiles)
        assert min(t['min_ix'] for t in tiles)==0 and max(t['max_ix'] for t in tiles)==nv-1
        assert all(t['page_vertices']==nv for t in tiles)
        par=sum(t['end']-t['start'] for t in tiles if width==4 and narrow(t['min_ix'],t['max_ix']))
        r=dict(page=page,district=tiles[0]['district'],width=width,max_ix=nv-1,
               parents=len(tiles),vertices=nv,indices=ni,refs_65535=hits,restart_risk_refs=hits if width==2 else 0,
               original_index_B=ni*width,u32_ix=ni if width==4 else 0,parent_fit_ix=par,
               packed_B=nv*24,position_B=nv*12,attributes_B=nv*12,ribbon_vertices=sum(t['ribbon_vertices'] for t in tiles))
        rows.append(r)
        totals.update({k:v for k,v in r.items() if k not in ('page','district','width','max_ix')})
    print('22 compact pages, max index',max(r['max_ix'] for r in rows),'u16 pages',
          [(r['page'],r['vertices'],r['max_ix']) for r in rows if r['width']==2])
    print('exact 65536-vertex pages',sum(r['vertices']==65536 for r in rows),dict(totals))
    assert sha(OLD/'DELIVERY.sha256')=='f9bf02557d69e59e178b877406315275b66fe954b9cf68eec62a280885d111dd'
    for line in (OLD/'DELIVERY.sha256').read_text().splitlines():
        h,name=line.split('  ')
        if name in ('evidence/ranges.csv','evidence/frames.csv','evidence/pages.csv','evidence/replay.log'):
            assert sha(OLD/name)==h
    counter=defaultdict(Counter)
    page_stats=defaultdict(Counter)
    last_end={}
    for r in records('ranges.csv'):
        f,p=r['serial'],r['page']
        page=groups[p]
        tiles=page[r['tile0']:r['tile1']+1]
        a,b=r['a_first'],r['a_end']
        assert a==tiles[0]['start'] and b==tiles[-1]['end']
        assert [t['end'] for t in tiles]==r['ends']
        assert a>last_end.get((f,p),-1)
        last_end[f,p]=b
        n=b-a
        width=r['width']
        assert width==rows[p-1]['width']
        wide=width==4
        low,high=min(t['min_ix'] for t in tiles),max(t['max_ix'] for t in tiles)
        fit=wide and narrow(low,high)
        parent_bound=sum(t['end']-t['start'] for t in tiles if wide and narrow(t['min_ix'],t['max_ix']))
        assert parent_bound>=n*fit
        page_stats[f,p].update(draws=1,selected=len(tiles))
        counter[f].update(draws=1,indices=n,original_B=n*width,u32_ix=n*wide,
                          parent_fit_ix=parent_bound,merged_fit_ix=n*fit,fit_draws=int(fit),
                          odd_fit_draws=int(fit and a%2),aligned_fit_ix=n*int(fit and a%2==0),
                          logical_delta_B=2*n*fit)
    frames=list(records('frames.csv'))
    pages=list(records('pages.csv'))
    assert len(pages)==690*22 and [r['serial'] for r in frames]==list(range(1,691))
    assert all(1<=f<=690 for f in counter)
    for r in frames:
        c=counter[r['serial']]
        assert (c['draws'],c['indices'],c['original_B'])==(r['a_draws'],r['a_ix'],r['a_bytes'])
    windows={'all':(1,691),'lead':(1,61),'route':(61,691),'port':(247,277),'dome':(319,349),'east':(550,580)}
    sums=[]
    for period in (0,1):
        signed=signed_pages(period)
        assert len(signed)==len(pages)
        for i,(p,q) in enumerate(zip(pages,signed)):
            f,n=1+i//22,1+i%22
            t=rows[n-1]
            assert all(p[k]==q[k] for k in ('serial','page','parents','indices','main_width','selected','draws'))
            assert (f,n,t['indices'],t['parents'],t['width'])==(p['serial'],p['page'],p['indices'],p['parents'],p['main_width'])
            assert all(page_stats[f,n][k]==q[k] for k in ('draws','selected'))
        for name,(a,b) in windows.items():
            s=Counter()
            for f in range(a,b): s.update(counter[f])
            sums.append(dict(period=period,window=name,serial_first=a,serial_last=b-1,**s))
        print('period',period,'signed VO pages and prior original-range census match, 690 frames, empty',sum(not c['draws'] for c in counter.values()))
    return rows,sums


def main(generate):
    static()
    unit=Path(tempfile.mkdtemp(dir=HERE/'tmp',prefix='census-'))
    src='index_model.rs'
    (unit/src).write_bytes((HERE/src).read_bytes())
    output=subprocess.check_output([compile_unit(unit,src,[]),*DISTRICTS],cwd=unit)
    pages,summary=model(output)
    def save(name,data):
        path=HERE/'evidence'/name
        if generate: path.write_bytes(data)
        assert path.read_bytes()==data
    save('parents.csv',output)
    for name,rows in [('pages.csv',pages),('windows.csv',summary)]:
        f=io.StringIO()
        writer=csv.DictWriter(f,list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
        save(name,f.getvalue().encode())
    print('Model only, no base-page, no hardware reads inferred. Parent bounds are not merged draw results.')


if __name__=='__main__':
    if not __debug__ or not sys.dont_write_bytecode or sys.argv[1:] not in ([],['--generate']):
        raise SystemExit('python3 -B index_model.py [--generate]')
    main('--generate' in sys.argv)
