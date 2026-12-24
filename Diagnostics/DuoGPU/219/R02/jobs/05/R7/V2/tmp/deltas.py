import pins,chain,patch,g5,difflib
from pathlib import Path
for suffix,g in [('g3',chain.G1),('g5',pins.D/'jobs/02/R5/G1'),('off',None)]:
    src=chain.before(pins.PEERS,pins.J/'compat7/C03',host=pins.J/'compat7',g1_path=g,with_g1=bool(g))
    edits=g5.plan(src) if suffix=='g5' else patch._adapter(*(src[n+'.rs'] for n in ('mod','geometry','scene','pipeline','render','v219')))
    diff=[]
    for n,body in {**edits,**{n:Path(n).read_text() for n in patch.SOURCES}}.items():
        path=str(patch.APPLE/n)
        diff.extend(difflib.unified_diff(src.get(n,'').splitlines(True),body.splitlines(True),
                    fromfile='a/'+path if n in src else '/dev/null',tofile='b/'+path))
    Path('minimal-c7-'+suffix+'.patch').write_text(''.join(diff))
