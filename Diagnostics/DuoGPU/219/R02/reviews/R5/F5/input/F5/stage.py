"""Stage independent evidence under this job only. Never touch the work clone."""
import argparse
import difflib
import os
from pathlib import Path
import tempfile
import patch
from pinned import load
from verify import check

HERE = Path(__file__).resolve().parent


def stage(base,tool):
    bases=patch.frozen(base)
    m1=load('M1',tool)
    (HERE/'tmp').mkdir(exist_ok=True)
    dest=HERE/'evidence'
    if dest.exists():
        dest=Path(tempfile.mkdtemp(prefix='stage-',dir=HERE/'tmp'))
    else:
        dest.mkdir()
    for name,render in patch.ARMS.items():
        for mode in ('split','on'):
            tag=name+'-'+mode
            target=dest/tag
            target.mkdir()
            sources={}
            for lib in patch.LIBS:
                text=render(bases[lib],mode)
                sources[lib]=text
                (target/(lib+'.metal')).write_bytes(text.encode())
            results=m1.check_texts(bases,sources,mode)
            (dest/(tag+'.txt')).write_text(m1.render(results,tag)+'\n')
            warnings=[r for r in results if r['level']=='WARN']
            failures=[r for r in results if r['level']=='FAIL']
            print(tag,'FAIL',len(failures),'WARN',len(warnings),flush=True)
            check(not failures,'M1 '+str(failures[:2]))
            if mode=='on':
                # Minimal single-library patch, with the five full sources adjacent.
                delta=difflib.unified_diff(bases['hardware'].splitlines(True),
                    sources['hardware'].splitlines(True),'a/hardware.metal','b/hardware.metal',n=2)
                (dest/(name+'.patch')).write_text(''.join(delta))
    if dest!=HERE/'evidence':
        expected=HERE/'evidence'
        files=lambda d: {p.relative_to(d):p.read_bytes() for p in d.rglob('*') if p.is_file()}
        check(files(dest)==files(expected),'replay differs from original evidence')
        print('Replay matches archived evidence')
    else:
        print('Evidence',dest.relative_to(HERE))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('base',type=Path)
    parser.add_argument('--m1',type=Path,default=os.environ.get('F5_M1'))
    args=parser.parse_args()
    if not args.m1:
        parser.error('specify --m1 /path/to/msl219.py or F5_M1')
    stage(args.base,args.m1)
