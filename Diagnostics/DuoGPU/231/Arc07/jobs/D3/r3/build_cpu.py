"""One-file CPU probe. No Cargo, Metal API, release target or outside writes."""
from common import *
import re,subprocess
def run(name):
    assert re.fullmatch('cpu[a-z0-9_]{0,24}',name)
    out=J/name
    out.mkdir(exist_ok=False)
    cached=R/'replay1'
    src=cached/'model.rs'
    prefix=src.read_text().split('const SERIALS:')[0]
    assert sha(src.read_bytes())=='79b1cad552c579af4977c4515d8fe10ee9ef75618674589215ec1a08985ceaaa'
    inputs=[src,J/'raster.rs',J/'build_cpu.py',J/'common.py',J/'queries.csv',R/'expected_f.csv',R/'expected_tile.csv']
    dct={};lib={}
    for x in (cached/'inputs.sha256').read_text().splitlines():
        h,path=x.split('  ',1);p=Path(path)
        if B in p.parents or p.name=='rustc' or p.suffix=='.rlib':
            assert sha(p.read_bytes())==h,p.name
            inputs.append(p)
            if p.suffix=='.rlib':lib[p.name[3:].split('-')[0]]=p
            elif p.name=='rustc':rustc=p
    assert len(lib)==3
    scene=(A/'scene.rs').read_text()
    selection=scene[scene.index('        let visible = |sides:'):scene.index('        let proxy = if quad')]
    text=(J/'raster.rs').read_text()
    assert text.count('@@SELECTION@@')==1
    prefix=prefix.replace(str(B),os.path.relpath(B,out))
    combined=prefix+text.replace('@@SELECTION@@',selection)
    assert '/Users/' not in combined and not any(kw in combined for kw in ['extern crate metal','core_graphics','MTLDevice'])
    (out/'model.rs').write_text(combined)
    cmd=[rustc,'--edition=2021','-O','model.rs','-o','model']
    b=next(iter(lib.values())).parents[3]
    for k,v in lib.items():cmd.extend(['--extern',k+'='+str(v)])
    for pkg in ['bytemuck_derive','miniz_oxide','adler2','simd-adler32','crc32fast','cfg-if']:
        for dep in sorted((b/pkg).glob('*/out')):cmd.extend(['-L','dependency='+str(dep)])
    env=dict(os.environ,TMPDIR=str(out),CARGO_NET_OFFLINE='true')
    subprocess.run(cmd,cwd=out,env=env,check=True)
    subprocess.run([out/'model'],cwd=out,env=env,check=True)
    listed(inputs,'cpu_inputs.sha256')
if __name__=='__main__':run(sys.argv[1])
