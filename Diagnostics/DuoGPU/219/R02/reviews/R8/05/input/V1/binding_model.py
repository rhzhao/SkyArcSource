"""Independent CPU-only J05-R7-01 model. No patch or rendering entry point."""
from collections import defaultdict
import csv
import hashlib
import io
import subprocess
import sys
import tempfile

from index_model import D,A,HERE,OLD,records,signed_pages,sha
from check_cpu import RUST,part
from patch import APPLE

PARENT=D/'reviews/R7/05/input/V1'
WINDOWS={'all':(1,690),'lead':(1,60),'route':(61,690),'port':(247,276),'dome':(319,348),'east':(550,579)}


def once(text,key,new):
    if text.count(key)!=1: raise ValueError('binding fixture drift '+key)
    return text.replace(key,new)


def fixture():
    scene=(PARENT/'full'/APPLE/'scene.rs').read_text()
    geom=(PARENT/'full'/APPLE/'geometry.rs').read_text()
    survey=(A/'graphics/src/world/survey.rs').read_text()
    draw=part(geom,'    pub fn draw(','    pub(super) fn has_trees(')
    subset=part(scene,"fn subset<'a>(",'// Same uniforms, material functions')
    reflected=part(scene,'fn reflected_runs(','fn triangle(')
    mirror=part(survey,'pub(crate) fn mirror_runs(','#[cfg(test)]')
    for chunk in (subset,reflected): assert chunk in (A/APPLE/'scene.rs').read_text()
    assert draw in (A/APPLE/'geometry.rs').read_text()
    assert 'e.set_vertex_bytes(0, bytes.len() as u64' in scene and 'proxy.draw(e, 0..end);' in scene
    assert 'subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));' in scene
    bound='enc.set_vertex_buffer(0, Some(&self.v), 0);'
    delayed=once(draw,'pub fn draw(&self, enc: &RenderCommandEncoderRef,','fn delayed(&self, enc: &RenderCommandEncoderRef, scope: &mut Scope,')
    delayed=once(delayed,bound,'if !scope.bound { '+bound+' scope.bound=true; }')
    assert subset.count('m.draw(e, ix);')==2
    defer=once(subset,'fn subset','fn delayed_subset')
    defer=once(defer,'    let mut ix:', '    let mut scope=Scope::default();\n    let mut ix:')
    defer=defer.replace('m.draw(e, ix);','m.delayed(e, &mut scope, ix);')
    reflected2=once(reflected,'fn reflected_runs','fn delayed_reflected_runs')
    reflected2=once(reflected2,'    let mut mode = None;', '    let mut scope=Scope::default();\n    let mut mode = None;')
    reflected2=once(reflected2,'mode = Some(dry);','mode = Some(dry); scope.end();')
    reflected2=once(reflected2,'m.draw(e, ix);','m.delayed(e, &mut scope, ix);')
    rust=(HERE/'binding_oracle.rs').read_text()
    for name,chunk in [('ORIGINAL_DRAW',draw),('DELAYED_DRAW',delayed),('MIRROR_RUNS',mirror),
            ('ORIGINAL_SUBSET',subset),('DELAYED_SUBSET',defer),('ORIGINAL_REFLECT',reflected),('DELAYED_REFLECT',reflected2)]:
        rust=once(rust,'// '+name,chunk)
    return rust


def source():
    assert sha(OLD/'DELIVERY.sha256')=='f9bf02557d69e59e178b877406315275b66fe954b9cf68eec62a280885d111dd'
    pins={name:h for h,name in (row.split('  ',1) for row in (OLD/'DELIVERY.sha256').read_text().splitlines())}
    assert sha(OLD/'evidence/ranges.csv')==pins['evidence/ranges.csv']
    parents=defaultdict(list)
    with (PARENT/'evidence/parents.csv').open(newline='') as f:
        for r in csv.DictReader(f):
            page=parents[int(r['page'])]
            assert int(r['tile'])==len(page) and int(r['start'])==(page[-1] if page else 0)
            page.append(int(r['end']))
    assert len(parents)==22
    runs=defaultdict(list)
    masks=defaultdict(int)
    prior=(0,0)
    for r in records('ranges.csv'):
        key=r['serial'],r['page']
        assert (1<=key[0]<=690 and 1<=key[1]<=22 and key>=prior)
        prior=key
        tiles=parents[key[1]]
        a,b=r['tile0'],r['tile1']
        assert 0<=a<=b<len(tiles) and tiles[a:b+1]==r['ends']
        lo,hi=r['a_first'],r['a_end']
        assert lo==(0 if a==0 else tiles[a-1]) and hi==tiles[b]
        assert not runs[key] or lo>sum(runs[key][-1])
        runs[key].append((lo,hi-lo))
        assert len(runs[key])==r['draw']
        assert r['width']==(2 if key[1]==3 else 4)
        masks[key]|=((1<<(b-a+1))-1)<<a
    return parents,runs,masks


def replay(binary,period,inputs):
    parents,runs,masks=inputs
    pages=signed_pages(period)
    assert len(pages)==690*22
    stream=io.StringIO()
    for i,row in enumerate(pages):
        key=serial,page=1+i//22,1+i%22
        assert (row['serial'],row['page'])==key and row['generation']>0
        assert row['parents']==len(parents[page]) and row['indices']==parents[page][-1]
        assert row['main_width']==(2 if page==3 else 4)
        assert row['selected']==bin(masks[key]).count('1') and row['draws']==len(runs[key])
        print(serial,page,row['generation'],row['main_width'],masks[key],*parents[page],file=stream)
    raw=subprocess.check_output([binary],input=stream.getvalue().encode(),cwd=binary.parent)
    outputs=raw.decode().splitlines()
    assert len(outputs)==len(pages)
    totals=[]
    for serial in range(1,691):
        draws=active=indices=odd=0
        for page in range(1,23):
            f,p,d,b,*tail=outputs[(serial-1)*22+page-1].split()
            actual=[tuple(map(int,s.split(':'))) for s in tail]
            assert (int(f),int(p))==(serial,page) and actual==runs[serial,page]
            assert int(d)==len(actual) and int(b)==bool(actual)
            draws+=int(d)
            active+=int(b)
            indices+=sum(n for _,n in actual)
            if page==3: odd+=sum(first%2 for first,_ in actual)
        totals.append(dict(period=period,serial=serial,D=draws,P=active,empty_pages=22-active,
                       redundant=draws-active,indices=indices,u16_odd=odd,draw_delta=0))
    print('period',period,'page records',len(pages),'exact main A trace',hashlib.sha256(raw).hexdigest())
    return totals


def summary(rows):
    with (PARENT/'evidence/windows.csv').open(newline='') as f:
        previous={(int(r['period']),r['window']):r for r in csv.DictReader(f)}
    for period in (0,1):
        same=[r for r in rows if r['period']==period]
        assert len(same)==690 and sum(r['D']==0 for r in same)==39
        for name,(lo,hi) in WINDOWS.items():
            data=same[lo-1:hi]
            sums={k:sum(r[k] for r in data) for k in ('D','P','empty_pages','redundant','indices','u16_odd','draw_delta')}
            assert sums['D']==int(previous[period,name]['draws']) and sums['indices']==int(previous[period,name]['indices'])
            assert sums['D']>=sums['P'] and sums['P']+sums['empty_pages']==len(data)*22
            assert sums['redundant']==sums['D']-sums['P'] and sums['draw_delta']==0
            yield dict(period=period,window=name,first=lo,last=hi,**sums)


def main(generate):
    rust=fixture()
    inputs=source()
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as root:
        from pathlib import Path
        folder=Path(root)
        (folder/'main.rs').write_text(rust)
        binary=folder/'page'
        subprocess.run([RUST/'rustc','--edition=2021','main.rs','-o',binary],cwd=folder,check=True)
        subprocess.run([binary,'controls'],cwd=folder,check=True)
        rows=[row for period in (0,1) for row in replay(binary,period,inputs)]
    for name,data in [('binding-frames.csv',rows),('binding-windows.csv',list(summary(rows)))]:
        buf=io.StringIO()
        writer=csv.DictWriter(buf,list(data[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(data)
        path=HERE/'evidence'/name
        if generate: path.write_bytes(buf.getvalue().encode())
        assert path.read_bytes()==buf.getvalue().encode()
    print('Same archived normalized main ranges matched to day/dusk individually. No observed mirror count or speed claim.')


if __name__=='__main__':
    if not __debug__ or not sys.dont_write_bytecode or sys.argv[1:] not in ([],['--generate']):
        raise SystemExit('python3 -B binding_model.py [--generate]')
    main('--generate' in sys.argv)
