"""Portable R6 reader. Only uses the delivered selectors and the five root off texts."""
from pathlib import Path
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import csv
import difflib
import sys

HERE=Path(__file__).resolve().parent
LIBS=('hardware','daylight','clear_dusk','nocturnal','night')
NEW=('material','zero')
FAMILIES=('F','page','bed','wall','paving','contact','corner','vs_closure',*NEW)
MODES=('off','split','on')

def read_table(name):
    with (HERE/name).open(newline='') as f:
        return list(csv.DictReader(f))

def fingerprint(b):
    return sha256(b).hexdigest()

def exact(path):
    b=path.read_bytes()
    assert b.endswith(b'\n') and b'\r' not in b
    return b.decode('utf-8')

def unified(a,b,before,after):
    return ''.join(difflib.unified_diff(a.splitlines(True),b.splitlines(True),before,after,n=3))

def check():
    if not __debug__ or not sys.dont_write_bytecode:
        raise SystemExit('use python3 -B replay_readonly.py without -O')
    rows=read_table('selection.csv')
    expected={(f,m,l) for f in FAMILIES for m in MODES for l in LIBS}
    assert len(rows)==len(expected) and {(r['family'],r['mode'],r['library']) for r in rows}==expected
    sources=exact(HERE/'sources.sha256')
    assert fingerprint(sources.encode())=='0fe94936ecb50f8f540cfe1301541c75f86d062362b97b33cc743d6cbe1c4f5e'
    assert sources==''.join(r['source_sha']+'  '+r['path']+'\n' for r in rows)
    base={lib:exact(HERE/'off'/(lib+'.metal')) for lib in LIBS}
    combined=''
    for f in FAMILIES:
        directory=HERE if f=='F' else HERE/'page' if f=='page' else HERE/'jf1'/f
        file=HERE/'page_patch.py' if f=='page' else directory/'patch.py'
        spec=spec_from_file_location('selector',file)
        mod=module_from_spec(spec)
        spec.loader.exec_module(mod)
        tmp={}
        for r in reversed(rows):
            if r['family']!=f:
                continue
            lib,mode=r['library'],r['mode']
            assert r['default']=='A' and r['gate']=='offline_only'
            assert HERE/r['selector']==file and r['selector_sha']==fingerprint(file.read_bytes())
            assert HERE/r['path']==directory/mode/(lib+'.metal')
            value=mod.transform(base[lib],mode)
            raw=value.encode()
            assert raw==(HERE/r['path']).read_bytes()
            assert fingerprint(raw)==r['source_sha'] and len(raw)==int(r['bytes'])
            back=mode=='off' or (f in NEW and lib in LIBS[3:])
            assert r['effective_mode']==('off' if back else mode)
            assert (value==base[lib])==back
            tmp[lib,mode]=value
        delta=''.join(unified(tmp[lib,'split'],tmp[lib,'on'],'a/split/'+lib+'.metal','b/on/'+lib+'.metal') for lib in LIBS)
        assert delta==exact(directory/'delta.diff')
        if f in NEW:
            patch=unified('',exact(file),'/dev/null','b/'+file.relative_to(HERE).as_posix())
            assert patch==exact(directory/'minimal.patch')
            combined+=patch
    assert combined==exact(HERE/'minimal.patch')
    pairs=read_table('page/pairs.csv')
    assert len(pairs)==6 and {(x['library'],x['mode']) for x in pairs}=={(l,m) for l in LIBS[:3] for m in MODES[1:]}
    for x in pairs:
        for name,folder in [('full',HERE/'page'),('companion',HERE/'page/companion')]:
            raw=(folder/x['mode']/(x['library']+'.metal')).read_bytes()
            assert fingerprint(raw)==x[name+'_sha'] and len(raw)==int(x[name+'_bytes'])
    print('PASS 150 exact outputs, 10 split/on diffs, 2 standalone patches + combined patch, 6 companion pairs. No admission.')

if __name__=='__main__':
    check()
