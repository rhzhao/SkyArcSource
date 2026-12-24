"""Compare R4 diagnostics and edge ranges to archived 220 receipts, only local output."""
from __future__ import annotations
import csv
import json
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import zlib
import patch, costs

HERE=Path(__file__).resolve().parent
BASE=patch.D/'baseline'
B=BASE/'src218'
A=B/patch.APPLE
ROOT=patch.D/'frames/b220/images'
def csvrows(path):
    with path.open(newline='') as f:
        return list(csv.DictReader(f))


def replay(work):
    files=patch.plan(B)
    v3=(patch.D/'packages/dev221c/proof/src/graphics/src/apple/v3_core.rs').read_bytes()
    print('V3 CPU audit source SHA',hashlib.sha256(v3).hexdigest(),flush=True)
    (work/'v3_core.rs').write_bytes(v3)
    rust=Path((B/'.local/rust-home').read_text().strip())/'rustup/toolchains/stable-aarch64-apple-darwin/bin'
    files[patch.CORE]=patch._edges(files[patch.CORE])
    for period,label,name in [(0,"DAY","02-VO-d0q1"),(1,"DUSK","01-VO-d1q1")]:
        run=ROOT/"voProof"/name
        meta=json.loads((run/'run.json').read_bytes())
        assert (meta['build'],meta['period'],meta['arm'],meta['quality'])==(220,period,"VO",1)
        f=run/"data/v3.rows.csv"
        receipt=json.loads((run/"complete.json").read_bytes())
        digest=hashlib.sha256()
        with f.open("rb") as raw:
            for chunk in iter(lambda:raw.read(1048576),b""):
                digest.update(chunk)
        assert receipt["run"]==meta["run"] and receipt["hashes"]["data/v3.rows.csv"]==digest.hexdigest()
        print(label,receipt["run"],digest.hexdigest(),flush=True)
        os.environ[label]=str(f)
    for rel in patch.MODULES:
        (work/rel.name).write_text(files[rel])
    with (work/'v219.rs').open('a') as f:
        f.write('''
pub fn offline_row(out:&mut std::fs::File, serial:usize, row:Receipt) {
    use std::io::Write;
    assert!(row.frame.valid(&row.counts));
    if serial==1 { writeln!(out,"{HEADER}").unwrap(); }
    row.write_row(serial,out).unwrap();
}
''')
    world=(B/'graphics/src/world.rs').read_text()
    (work/'cluster.rs').write_text(world[world.index('    fn cluster('):world.index('    fn landmarks(')])
    scene=(A/'scene.rs').read_text()
    nora=(A/'route/nora.rs').read_text()
    manifest=(BASE/'218.sha256').read_text()
    assert hashlib.sha256(nora.encode()).hexdigest()+'  graphics/src/apple/route/nora.rs\n' in manifest
    (work/'flight.rs').write_text('pub const DURATION:f32=21.;\n'+nora[nora.index('type Knot ='):nora.index('pub fn fly(')]+scene[scene.index('fn planes('):scene.index('fn send(')])
    data=(HERE/'census.rs').read_text()
    data=data.replace('include!("cluster.rs");',(work/'cluster.rs').read_text().replace('fn cluster(', 'pub fn cluster('))
    (work/'census.rs').write_text(data)
    builds=next((patch.D/'target').glob('native-*/release/build'))
    cmd=[rust/'rustc','--edition=2021','-C','opt-level=1','census.rs','-o','census']
    for name in ('glam','sky_world','serde_json','flate2'):
        lib=next((builds/name.replace('sky_world','sky-world')).glob('*/out/lib'+name+'-*.rlib'))
        cmd.extend(['--extern',f'{name}={lib}'])
    for directory in builds.glob('*/*/out'):
        cmd.extend(['-L','dependency='+str(directory)])
    subprocess.run(cmd,cwd=work,check=True)
    # Standalone CPU fixture with an isolated fake HOME under V1/tmp.
    with subprocess.Popen([work/'census'],cwd=work,
            env=dict(os.environ,HOME=str(work)),stdin=subprocess.PIPE) as p:
        try:
            for atlas,n in costs.LAYERS:
                rel=f'graphics/assets/atlas{atlas}/{n:02}.z'
                data=(B/rel).read_bytes()
                assert hashlib.sha256(data).hexdigest()+'  '+rel+'\n' in manifest
                raw=zlib.decompress(data)
                p.stdin.write(struct.pack('<Q',len(raw)))
                p.stdin.write(raw)
                del raw
        finally:
            p.stdin.close()
        if p.wait():
            raise RuntimeError("CPU packet check failed")


def compare(work):
    trace=csvrows(work/'trace.csv')
    logged=csvrows(work/'cpu-v1.csv')
    cross=csvrows(work/'cpu_v3_summary.csv')
    assert len(trace)==len(logged)==len(cross)==690
    for a,b,t in zip(logged,cross,trace):
        assert all(a[key]==val for key,val in b.items())
        assert a['a_hash']==a['merged_hash'] and a['valid']=='1'
        assert a['batches']==t['logical'] and a['tris']==t['tris']
        assert a['candidate_tris']==t['edge_tris'] and a['candidates']==t['edge_runs']
    assert [int(t['serial']) for t in trace if t['logical']=='0']==list(range(652,691))
    print('CPU V1 vs V3 690/690 summaries match including 39 legitimate empty selections. Base survey intentionally stubbed.')
    print('frame totals', {k:sum(int(r[k]) for r in trace) for k in ['draw_A','logical','tris','edge_runs','edge_tris']})
    print('port proposed triangles',sum(int(r['edge_tris']) for r in trace if 6.18 <= (int(r['serial'])-61)/30 < 7.18))
    print('edge details', {k:sum(int(r[k]) for r in trace) for k in ['draw_V','whole','prefix','suffix','both','unaligned']})
    for name,lo,hi in [('all',-2,21),('port',6.18,7.18),('dome',8.60,9.60),('east',16.30,17.30)]:
        selected=[r for r in trace if lo<=(int(r['serial'])-61)/30<hi]
        print(name,len(selected),{k:sum(int(r[k]) for r in selected) for k in ('draw_A','draw_V','whole','prefix','suffix','both','edge_runs','tris','edge_tris','source_vertices','omitted_source_vertices','omitted_index_bytes')})
    import frames
    by_period={}
    for pattern in ('voProof/*-VO-d*q1','VS01/*-VS-d*q1'):
        dirs=sorted(ROOT.glob(pattern))
        assert len(dirs)==2
        for path in dirs:
            meta=json.loads((path/'run.json').read_bytes())
            done=json.loads((path/'complete.json').read_bytes())
            for file in ['run.json','data/v1.frames.csv','data/route218.csv']:
                assert hashlib.sha256((path/file).read_bytes()).hexdigest()==done['hashes'][file]
            old=frames.rows(path/'data/v1.frames.csv',frames.HEADER)
            checked=frames.check(old,frames.rows(path/'data/route218.csv'),meta['arm'])
            by_period.setdefault(meta['period'],[]).append((checked,old,meta))
            assert len(old)==690
            for x,y in zip(old,logged):
                keys=['serial','pages','compact','uploads','batches','tris','valid']
                if x['arm']=='VO':
                    keys+=['candidate_tris','candidates']
                assert all(x[k]==y[k] for k in keys)
            print('220',path.name,'690 frames match (excluding unmodeled noncompact base page)')
    assert set(by_period)=={0,1}
    for period,controls in by_period.items():
        frames.compare(*controls)
        print('220 paired full VS/VO receipts match including the base survey, period',period)

if __name__=='__main__':
    (HERE/'tmp').mkdir(exist_ok=True)
    os.environ["TMPDIR"]=str(HERE/'tmp')
    folder=Path(tempfile.mkdtemp(prefix='replay-',dir=HERE/'tmp'))
    os.environ['CLANG_MODULE_CACHE_PATH']=str(folder/'clang')
    print(folder,patch.fingerprint(),flush=True)
    replay(folder)
    compare(folder)
