"""Audit independent assembly, release locks, and whole-group rollback."""
from pathlib import Path
import importlib.util
import json
import sys

import check
import group
import patch

HERE=Path(__file__).resolve().parent

def module(file):
    spec=importlib.util.spec_from_file_location('airframe',file)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def audit(root, write=False):
    tables={}
    instances={}
    for branch in ('main','profile','zero','lifetime'):
        directory=HERE if branch=='main' else HERE/branch
        code=module(directory/'patch.py')
        sources=['patch.py','anchors.json','group.py']
        if branch=='main':
            sources.extend(sorted(p.name for p in HERE.glob('*.msl')))
        else:
            sources.extend([branch+'/patch.py','profile/selector.rs' if branch=='profile' else 'trial.py'])
        inputs={n:group.digest((HERE/n).read_bytes()) for n in sources}
        assembled=code.apply(root)
        for mode in ('split','on'):
            tag=branch+'/'+mode
            dest=directory/'libraries'
            if branch!='profile':
                dest=dest/mode
            by_name={p.name:p.read_bytes() for p in dest.glob('*.metal')}
            assert by_name=={n:t.encode() for n,t in assembled[mode].items()}
            path='profile_on' if branch=='profile' else branch+'_'+mode
            proof=json.loads((HERE/'evidence'/(path+'.json')).read_text())
            assert proof['written'] and proof['patch_sha256']==group.digest((directory/'patch.py').read_bytes())
            hashes={k:group.digest(v) for k,v in by_name.items()}
            assert hashes=={n+'.metal':h for n,h in proof['out_sha256'].items()}
            assert all((b'function_constant(' in data)==(branch=='profile') for data in by_name.values())
            tables[tag]=dict(sources=inputs,libraries=hashes)
            instances[tag]=by_name
            if branch=='main':
                for n, data in by_name.items():
                    assert data==(check.D/'reviews/R2/F6/input/F6/libraries'/mode/n).read_bytes()
    raw=(json.dumps(tables,sort_keys=True,indent=2)+'\n').encode()
    path=HERE/'groups.json'
    if write and not path.exists():
        path.write_bytes(raw)
    assert path.read_bytes()==raw
    lock=group.digest(raw)
    print('groups.json', lock)
    all_ready=set(group.NAMES)
    off=group.select(check.BASE,lock,'off',{},generation=2,current=2,ready=set())
    for tag,blobs in instances.items():
        def pick(b=blobs,d=lock,g=2,r=all_ready):
            return group.select(check.BASE,d,tag,b,generation=g,current=2,ready=r)
        selected=pick()
        assert selected.branch==tag and dict(selected.libraries)==blobs
        mixed=dict(blobs)
        mixed['daylight.metal']=dict(off.libraries)['daylight.metal']
        for bad in [pick(mixed),pick(dict(list(blobs.items())[1:])),pick(d='wrong'),pick(g=1),
                    pick(r=all_ready-{'night'}),pick(dict(blobs, extra=b'x'))]:
            assert bad.branch=='A' and bad.libraries==off.libraries
        print(tag,'reassembled, exact hashes, no mixed libraries, 6 group negatives -> full A')
    for name in ['scene','pipeline','trace','frame']:
        rel='graphics/src/apple/'+name+'.rs'
        print('clone',rel,group.digest((root/rel).read_bytes()))
    print('A1, R2 main, M1 disk and regenerated groups match')


if __name__=='__main__':
    audit(Path(sys.argv[1]), '--freeze' in sys.argv[2:])
