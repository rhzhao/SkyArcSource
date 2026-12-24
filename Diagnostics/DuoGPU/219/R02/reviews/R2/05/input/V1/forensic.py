"""Read-only b219 P0 extraction and CPU replay, only local output."""
from __future__ import annotations
import csv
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
R1=patch.D/'jobs/05/R1/V1'
CUT=patch.D/'images/b219/cut219.csv'


def csvrows(path):
    with path.open(newline='') as f:
        return list(csv.DictReader(f))


def replay(work):
    files=patch.plan(B)
    v3=(HERE.parent/'V3/v3_core.rs').read_bytes()
    print('V3 CPU audit source SHA',hashlib.sha256(v3).hexdigest(),flush=True)
    (work/'v3_core.rs').write_bytes(v3)
    rust=Path((B/'.local/rust-home').read_text().strip())/'rustup/toolchains/stable-aarch64-apple-darwin/bin'
    old=(R1/'v219.rs').read_bytes()
    assert hashlib.sha256((R1/'patch.py').read_bytes()+old).hexdigest()=='ea9213454990aee9f8509d4c8281b61343768d7ea56e8d145239eea7861a6fdf'
    (work/'r1.rs').write_bytes(old)
    for rel in patch.MODULES:
        (work/rel.name).write_text(files[rel])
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
    for name in ('glam','sky_world'):
        lib=next((builds/name.replace('_','-')).glob('*/out/lib'+name+'-*.rlib'))
        cmd.extend(['--extern',f'{name}={lib}'])
    for directory in builds.glob('*/*/out'):
        cmd.extend(['-L','dependency='+str(directory)])
    subprocess.run(cmd,cwd=work,check=True)
    sample_dir=work/'Documents/SkyTrials/CPU-Only'
    sample_dir.mkdir(parents=True)
    # Standalone CPU fixture with an isolated fake HOME under V1/tmp.
    with subprocess.Popen([work/'census','--duo','nora-stages','--run','CPU-Only'],cwd=work,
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
    logged=csvrows(work/'Documents/SkyTrials/CPU-Only/v1.frames.csv')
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
    cut=csvrows(CUT)
    real=[r for r in cut if r['arm']=='VS']
    assert len(real)==10
    assert all(int(r['a_samples'])==5 for r in real)
    print('cut219 SHA256',hashlib.sha256(CUT.read_bytes()).hexdigest())
    print('new pixels outside A envelope',sum(int(r['beyond']) for r in real),'peak',max(int(r['peak']) for r in real),'over8',sum(int(r['over8']) for r in real))
    for period in ('0','1'):
        capture=Path(next(r['path'] for r in real if r['period']==period)).parent
        route=csvrows(capture/'route218.csv')
        assert len(route)==690 and all(r['arm']=='VS' and r['library_origin']=='A' and int(r['candidates'])==int(r['candidate_tris'])==0 for r in route)
        drift=[(i+1,t['r1_runs'],r['batches'],t['r1_tris'],r['tris']) for i,(t,r) in enumerate(zip(trace,route))
               if (t['r1_runs'],t['r1_tris'])!=(r['batches'],r['tris'])]
        print('P'+period,'R1 VS replay vs capture',690-len(drift),'/690 exact logical runs and triangles','deltas',drift[:5])
        assert not drift
        marker=[r for r in cut if r['arm']=='A' and r['period']==period and r['image']=='Nora-01.png']
        assert len(marker)==5
        keys=('id','period','t','x','y','z','speed','mach','bank','yaw','pitch','quality','rt','fx','w','h','out_w','out_h','weather')
        def subset(path,name,cols):
            return [tuple(r[k] for k in cols) for r in csvrows(path/name)]
        for name,cols in [('flight.csv',keys),('nora.csv',('id','t','cx','cy','cz','shot','aircraft')),('route218.csv',('serial','library','library_sha256','library_origin','planar','hidden_sea'))]:
            expected=subset(capture,name,cols)
            agreements=[sum(a==b for a,b in zip(expected,subset(Path(r['path']).parent,name,cols))) for r in marker]
            print('P'+period,'five A frame matches',name,agreements)
            assert agreements==[690]*5
    hits=csvrows(work/'peak.csv')
    for h in hits:
        if h['cell']=='12':
            print('centre', *[h[k] for k in ('serial','out_x','out_y','page','tile','first','material','a_start','a_end','r1_start','r1_end','dnormal','fp_1','fp_2','k1','k2','dray')])
    print('coverage',len(hits),'different A boundary',sum((h['a_start'],h['a_end'])!=(h['r1_start'],h['r1_end']) for h in hits),
          'material interpolation changes',sum(h['k1']!=h['k2'] for h in hits),
          'rint changes',sum(h['rint1']!=h['rint2'] for h in hits),
          'raw equality/range changes',sum(h['k1']!=h['k2'] and h['material'] in ('47','49','51','52','53') or (38<=float(h['k1'])<=45)!=(38<=float(h['k2'])<=45) for h in hits))
    print('largest normal delta',max((float(h['dnormal']),h['serial'],h['cell'],h['material']) for h in hits if h['uses_dnormal']=='1'))
    print('largest footprint delta',max((abs(float(h['fp_1'])-float(h['fp_2'])),h['serial'],h['cell'],h['material']) for h in hits))


if __name__=='__main__':
    (HERE/'tmp').mkdir(exist_ok=True)
    os.environ["TMPDIR"]=str(HERE/'tmp')
    folder=Path(tempfile.mkdtemp(prefix='replay-',dir=HERE/'tmp'))
    os.environ['CLANG_MODULE_CACHE_PATH']=str(folder/'clang')
    print(folder,patch.fingerprint(),flush=True)
    replay(folder)
    compare(folder)
