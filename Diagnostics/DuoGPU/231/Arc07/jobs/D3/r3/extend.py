"""Reuse the pinned CPU-only model over the union of the two 490 difference sets."""
from common import *
import subprocess,re
def run(name):
    assert re.fullmatch('cutcpu[a-z0-9_]{0,18}',name)
    d=J/name;d.mkdir(exist_ok=False)
    p=J/'cpu/model.rs'
    assert p.read_bytes()==(J/'cpu2/model.rs').read_bytes()
    src=p.read_text()
    assert src.count('../queries.csv')==1 and src.count('serials.push(610);')==1
    src=src.replace('../queries.csv','../cut_queries.csv').replace('serials.push(610);','assert!(serials.iter().all(|&x|x==490));')
    (d/'model.rs').write_text(src)
    pinned={}
    for line in (J/'cpu_inputs.sha256').read_text().splitlines():
        h,path=line.split('  ',1)
        item=(J/path).resolve()
        assert sha(item.read_bytes())==h
        pinned[item.name]=item
    args=[pinned['rustc'],'-O','--edition=2021','model.rs','-o','model']
    for f in pinned.values():
        if f.suffix=='.rlib':
            b=f.parents[3]
            args.extend(['--extern',f.name[3:].split('-')[0]+'='+str(f)])
    for pkg in ['bytemuck_derive','miniz_oxide','adler2','simd-adler32','crc32fast','cfg-if']:
        for dep in sorted((b/pkg).glob('*/out')):args.extend(['-L','dependency='+str(dep)])
    env=dict(os.environ,TMPDIR=str(d),CARGO_NET_OFFLINE='true')
    subprocess.run(args,env=env,cwd=d,check=True)
    subprocess.run([d/'model'],env=env,cwd=d,check=True)
    for f in ('ticks.csv','geometry.csv'):assert (d/f).read_bytes()==(J/'cpu'/f).read_bytes()
if __name__=='__main__':run(sys.argv[1])
