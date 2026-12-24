"""Validate the two experimental reflection implementations against stock 217."""
from stock_programs import D,ROOT,B,PIN,libs,sums,digest
from pathlib import Path
import re, json, runpy

def make(code,variant=''):
    path=Path(__file__).parent/code/'patch.py'
    fn=runpy.run_path(str(path))['apply']
    data={}
    for n,src in libs.items():
        rt=n not in ('apple.metal','post.metal')
        out=fn(src,variant) if variant else fn(src)
        assert (out!=src)==rt
        for pat in [r'\[\[(?:texture|sampler|buffer)\(\d+\)\]\]',r'^(?:vertex|fragment|kernel)\s+\S+\s+\w+\(',r'tracer\.intersect\(']:
            assert re.findall(pat,out,re.M)==re.findall(pat,src,re.M),(n,pat)
        assert out.count('opaque.intersect(')==int(rt and code!='RQR')
        if rt:
            assert out.count('intersection_query<')==src.count('intersection_query<')
            try: fn(out)
            except ValueError: pass
            else: raise AssertionError('accepted repeated patch')
        data[n]=out
    assert data['daylight.metal'].replace('g.sun.w','0.24f').replace('g.climate.x','0.0f').replace('g.atmosphere.x','0.0f')==data['clear_dusk.metal']
    dst=D/'proof'/('Mix'+code+variant)
    if not dst.exists():
        dst.mkdir()
        for n,v in data.items():(dst/n).write_text(v)
        (dst/'SHA256SUMS').write_text(sums(data))
        (dst/'source.json').write_text(json.dumps(dict(key=code+variant,author=str(path),author_sha=digest(path),adapter=digest(Path(__file__)),pin=PIN,diagnostic=True,release=False),indent=2))
    assert all((dst/n).read_text()==v for n,v in data.items())
    assert sums(data)==(dst/'SHA256SUMS').read_text()
    print(dst.name)
if __name__=='__main__':
    make('FGL','lazy')
    make('FGL','early')
    make('RQR')
