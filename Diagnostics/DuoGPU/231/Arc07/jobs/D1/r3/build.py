"""Single rustc file per CPU check; no project build or accelerator."""
from inputs import *
import io, zlib
sys.path.insert(0,str(J))
import run as old
def compile_tool(source,label):
    guard()
    original=J/'data/build.json';digest(original)
    args=json.loads(original.read_text())
    args[args.index(str(J/'project.rs'))]=str(source.resolve())
    tmp=T/'tmp'/('tool-'+Path.cwd().name);tmp.mkdir(exist_ok=True)
    binary=tmp/label
    args[args.index('project')]=str(binary)
    args+=['--remap-path-prefix=/Volumes/SkyArcStorage=store','--remap-path-prefix='+str(Path.home())+'=home']
    assert not binary.exists()
    subprocess.run(args,check=True)
    subprocess.run(['nice','-n','15',str(binary)],check=True)
def load_z(name):
    return csv.DictReader(io.StringIO(zlib.decompress(Path(name).read_bytes()).decode('ascii')))
def verify():
    for p in [J/'run.py',J/'project.rs',J/'data/inputs.sha256',D/'tools/fc/gen.py',S/'gp219.rs',X/'sample.npz',K/'handoff.sha256',J/'handoff.sha256']:
        digest(p)
    assert digest(K/'handoff.sha256')=='88bf3df3709ee28ebacea4a94401a41f4525c36299b3340349e67e77ea3f5c32'
    assert digest(J/'handoff.sha256')=='d61b7649ca12096f94179660e806ccb97681a3c6b25e7c4fef16194167865f2b'
    assert digest(X/'sample.npz')=='714a3ac84b95cfdeb2a3a24859a4474b776170175e8324ddac58da9ddda36065'
    assert old.verify()==(J/'data/inputs.sha256').read_text()
def facade():
    guard();verify()
    obs=set(map(xy,read('points.csv')))
    xy0={(x,y)for s,x,y in obs}
    rays=obs|{(s,x,y)for s in FIX for x,y in xy0}
    # fixed-frame registration controls use every recorded xy, including those from moving frames.
    pixels={(s,i,j)for s,x,y in rays for i in range(max(x-4,0),min(x+5,W)) for j in range(max(y-4,0),min(y+5,H))}
    pixels|={(325,x,y)for y in range(636,740)for x in range(700,836)}
    table('pixels.csv','serial x y',sorted(pixels))
    d3=D/'jobs/D3/r2/expected_f.csv'
    sn={s for s,x,y in pixels}
    rows=[r for r in read(d3)if int(r['serial'])in sn]
    table('expected_f.csv',' '.join(rows[0].keys()),[r.values() for r in rows])
    compile_tool(T/'probe.rs','probe')
    assert read('geo.csv')==read(Y/'fc1/geo.csv')
    views={int(r['serial']):r for r in read(D/'jobs/D2/r2/views.csv')}
    for r in read('view_check.csv'):
        s=int(r['serial']);a=views[s]
        assert a['vp_f32_hex']==r['vp_f32_hex']
        assert all(np.float32(a[k])==np.float32(r[k])for k in 'px py pz eye_x eye_y eye_z'.split())
    counts=read('count.csv')
    assert {int(r['serial'])for r in counts}==sn
    for r in counts:
        s=int(r['serial'])
        assert int(r['drawn'])==sum(int(q['triangles'])for q in rows if int(q['serial'])==s)
    store('build.sha256')
    print('positions',len(obs),'controls including overlapping targets',len(rays),'registered centers',len(pixels))
    print('frames bitwise pose and VP',len(counts),'packed crc32 pages',22,'triangles scanned',sum(int(r['drawn'])for r in counts))
if __name__=='__main__':facade()
