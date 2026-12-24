"""R8. Rebuild private text in memory. No work-tree or device access."""
import difflib
import hashlib
import importlib.util
import csv
import io
import re
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parent
D = ROOT.parent.parent.parent.parent
P = D / "reviews/R7/F1/input/F1"
BASE = D / "baseline/A1"
C03 = D/"reviews/R3/01/input/C03/src"
KEYS = ("bed","wall","paving","contact","corner")
LIBS = ("hardware","daylight","clear_dusk","nocturnal","night")


def module(path):
    spec = importlib.util.spec_from_file_location("standalone", path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


def write(path, data):
    assert ROOT in path.resolve().parents
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        assert path.read_bytes() == data.encode(), str(path)
    else:
        with path.open("x") as f:
            f.write(data)


def diff(before, after, folder, mode, name):
    return "".join(difflib.unified_diff(before.splitlines(True), after.splitlines(True),
                    "a/"+folder+"/"+name, "b/"+mode+"/"+name, n=3))


def replay(old,diff):
    before=old.splitlines(True)
    out=[]
    pos=0
    for line in diff.splitlines(True)[2:]:
        if line.startswith("@@ "):
            a,b=map(int,re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)",line).groups())
            start=max(a-1,0)
            assert pos<=start
            out.extend(before[pos:start])
            assert len(out)==max(0,b-1)
            pos=start
            continue
        assert line[0] in "+- "
        if line[0] in " -":
            assert before[pos]==line[1:]
            pos+=1
        if line[0] in " +":
            out.append(line[1:])
    out.extend(before[pos:])
    return "".join(out)



def digest(data):
    return hashlib.sha256(data if isinstance(data,bytes) else data.encode()).hexdigest()


def table(fields, rows):
    f = io.StringIO()
    out = csv.writer(f,lineterminator="\n")
    out.writerow(fields.split())
    out.writerows(rows)
    return f.getvalue()


def packages():
    yield 'F', module(ROOT/'patch.py'), ROOT
    yield 'page', module(ROOT/'page_patch.py'), ROOT/'page'
    for key in KEYS+('vs_closure',):
        d = ROOT/'jf1'/key
        yield key, module(d/'patch.py'), d


def patchfile(name, files):
    result=[]
    for rel in files:
        before = (P/rel).read_text() if (P/rel).is_file() else ''
        after = (ROOT/rel).read_text()
        delta = ''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),
                            'a/'+rel if before else '/dev/null','b/'+rel,n=3))
        assert replay(before,delta)==after
        if delta:
            result.append(delta)
    write(ROOT/name,''.join(result))




MODES=('off','split','on')
PARENT='3e30151ae33ffa3a50f4da71ff7251d9eb45a791e0a0f16bdda835fdb6f9531a'
R2HASH='d5eb7ebd2b49170f8c9e80f64e75ec150ebcf6fa472c2d98ebddde6e3f8ab669'
R2=D/'reviews/R2/F1/input/F1'

def frozen(folder,fp):
    raw=(folder.parents[1]/'input.sha256').read_bytes()
    assert digest(raw)==fp
    return {s[69:]:s[:64] for s in raw.decode().splitlines() if s[66:].startswith('F1/')}

def rows(path):
    return list(csv.DictReader(path.read_text().splitlines()))

def refused(fun,s,mode):
    try: fun(s,mode)
    except ValueError: return
    raise AssertionError('unexpected input accepted')

def reproduce():
    if not __debug__: raise SystemExit('require assertions')
    lib={n:(ROOT/'off'/(n+'.metal')).read_text() for n in LIBS}
    index=rows(ROOT/'selection.csv')
    assert len(index)==120 and {x['family'] for x in index}=={'F','page',*KEYS,'vs_closure'}
    for family,impl,d in packages():
        selected=[x for x in index if x['family']==family]
        assert len(selected)==15
        assert {(x['mode'],x['library']) for x in selected}=={(m,n) for m in MODES for n in LIBS}
        texts={}
        for r in reversed(selected):
            mode,n=r['mode'],r['library']
            name=n+'.metal'
            assert ROOT/r['path']==d/mode/name
            assert ROOT/r['selector']==Path(impl.__file__)
            assert digest(Path(impl.__file__).read_bytes())==r['selector_sha']
            s=impl.transform(lib[n],mode)
            assert s.encode()==(d/mode/name).read_bytes()
            assert digest(s)==r['source_sha'] and r['gate']=='offline_only' and r['default']=='A'
            assert (mode=='off')==(s==lib[n])
            texts[n,mode]=s
        deltas=[]
        for n in LIBS:
            assert impl.transform(lib[n])==texts[n,'on']
            refused(impl.transform,lib[n],'bad')
            for mode in MODES:
                assert impl.transform(lib[n],mode)==texts[n,mode]
                if mode!='off':
                    refused(impl.transform,lib[n]+'\n',mode)
                    for t in MODES[1:]:
                        refused(impl.transform,texts[n,t],mode)
            delta=diff(texts[n,'split'],texts[n,'on'],'split','on',n+'.metal')
            assert replay(texts[n,'split'],delta)==texts[n,'on']
            deltas.append(delta)
        assert ''.join(deltas)==(d/'delta.diff').read_text()
    pairs=rows(ROOT/'page/pairs.csv')
    assert len(pairs)==6 and {(x['library'],x['mode']) for x in pairs}=={(n,m) for n in LIBS[:3] for m in MODES[1:]}
    for r in pairs:
        for prefix,key in [('page','full'),('page/companion','companion')]:
            blob=(ROOT/prefix/r['mode']/(r['library']+'.metal')).read_bytes()
            assert digest(blob)==r[key+'_sha'] and len(blob)==int(r[key+'_bytes'])
    print('PASS 120 frozen full sources, 8 independent scripts replayed both orders, 8 diffs and 6 page pairs')
    print('No rendering or packaging. No material or zero selector loaded.')

def main():
    if not __debug__: raise SystemExit('require assertions')
    assert ROOT==D/'jobs/F1/R8/F1'
    index=frozen(P,PARENT)
    old=frozen(R2,R2HASH)
    assert len(index)==265
    a=(BASE.parent/'A1.sha256').read_bytes()
    assert digest(a)=='03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513'
    for s in a.decode().splitlines():
        data=(BASE/s[66:]).read_bytes()
        assert digest(data)==s[:64]
        if s[66:] in ['apple.metal','post.metal']:
            for _,impl,_ in packages():
                for m in MODES[1:]: refused(impl.transform,data.decode(),m)
        else:
            assert (ROOT/'off'/s[66:]).read_bytes()==data
    for r in rows(ROOT/'selection.csv'):
        assert index[r['path']]==r['source_sha']
        assert index[r['selector']]==r['selector_sha']
    for name in ('selection.csv','sources.sha256','page/pairs.csv','host.py','evidence/retired.csv'):
        assert digest((ROOT/name).read_bytes())==index[name]
    assert not any((ROOT/'jf1'/n).exists() for n in ('material','zero'))
    for item in ROOT.rglob('*.metal'):
        assert digest(item.read_bytes())==index[str(item.relative_to(ROOT))]
    for m in MODES:
        for name in LIBS:
            f=m+'/'+name+'.metal'
            assert digest((ROOT/'history/measured_R2'/f).read_bytes())==old[f]
            assert (old[f]==index[f])==(m!='on')
    reproduce()
    print('PASS R7 rows, 218 A1, R2 archive, and unchanged Metal sources, no new active route.')

if __name__=='__main__': main()
