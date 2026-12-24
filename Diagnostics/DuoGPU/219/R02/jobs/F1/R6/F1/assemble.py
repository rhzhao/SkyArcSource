"""Materialize independent, pure selectors. No work-tree or device access."""
import difflib
import hashlib
import importlib.util
import csv
import io
import re
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parent
D = ROOT.parents[3]
P = D / "reviews/R5/F1/input/F1"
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



NEW = ('material','zero')
MODES = ('off','split','on')
PARENT = '16c905a8ede963f37004f1a8e7a684eb5a271e2d77aa2a015c77f03b6022b572'

def all_packages():
    yield from packages()
    for k in NEW:
        path=ROOT/'jf1'/k
        yield k,module(path/'patch.py'),path

def rejected(fn,*args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError("accepted wrong selector context")

def main():
    assert ROOT==D/'jobs/F1/R6/F1' and __debug__
    assert digest((P.parents[1]/'input.sha256').read_bytes())=='d7db78123d1df86f18832bed6618c6446b681b4c93099870a607d930a9e81cd6'
    assert digest((P/'manifest.sha256').read_bytes())==PARENT
    parent={s[66:]:s[:64] for s in (P/'manifest.sha256').read_text().splitlines()}
    assert digest((BASE.parent/'A1.sha256').read_bytes())=='03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513'
    frozen={s[66:]:s[:64] for s in (BASE.parent/'A1.sha256').read_text().splitlines()}
    base={}
    for name,fp in frozen.items():
        raw=(BASE/name).read_bytes()
        assert digest(raw)==fp
        base[name[:-6]]=raw.decode()
    manifest,selection,replay_rows=[],[],[]
    for family,mod,root in all_packages():
        patchpath=ROOT/'page_patch.py' if family=='page' else root/'patch.py'
        sel=patchpath.relative_to(ROOT)
        psha=digest(patchpath.read_bytes())
        retain=family not in NEW
        if retain:
            assert psha==parent[str(sel)]
        for frozen_name in ('apple','post'):
            for mode in MODES[1:]:
                rejected(mod.transform,base[frozen_name],mode)
        changes=[]
        for lib in LIBS:
            src=base[lib]
            name=lib+'.metal'
            out={mode:mod.transform(src,mode) for mode in MODES}
            assert src==out['off'] and mod.transform(src)==out['on']
            rejected(mod.transform,src,'bad')
            for m in MODES[1:]:
                rejected(mod.transform,src+'\n',m)
            night_only=not retain and lib in LIBS[3:]
            if night_only:
                assert set(out.values())=={src}
            else:
                assert len(set(out.values()))==3
                for mode in MODES[1:]:
                    for other in MODES[1:]:
                        rejected(mod.transform,out[mode],other)
            if family=='material' and not night_only:
                assert out['split']==(P/'split'/name).read_text()
            for mode,text in out.items():
                path=root/mode/name
                rel=str(path.relative_to(ROOT))
                fp=digest(text)
                resolved='off' if night_only else mode
                if retain:
                    ref=rel
                    assert fp==parent[ref]
                else:
                    ref=('off' if resolved=='off' else 'split')+'/'+name
                    assert (fp==parent[ref])==(resolved=='off' or (family=='material' and mode=='split'))
                assert 'f1_at_night(' not in text
                write(path,text)
                manifest.append(fp+'  '+rel+'\n')
                selection.append((family,sel,psha,mode,lib,rel,fp,len(text.encode()),'A','offline_only',
                                  resolved,'R5' if retain else 'R6'))
                replay_rows.append((family,mode,lib,ref,parent[ref],fp,int(fp==parent[ref]),resolved))
            d=diff(out['split'],out['on'],'split','on',name)
            assert replay(out['split'],d)==out['on']
            changes.append(d)
        for lib in reversed(LIBS):
            for mode in reversed(MODES):
                assert mod.transform(base[lib],mode)==(root/mode/(lib+'.metal')).read_text()
        write(root/'delta.diff',''.join(changes))
        if retain:
            assert digest(''.join(changes))==parent[str((root/'delta.diff').relative_to(ROOT))]
        else:
            patchfile(str(root.relative_to(ROOT)/'minimal.patch'),[str(sel)])
        print(family,'15 standalone outputs, reverse replay, split-to-on patch,',
              'R5 bytes unchanged' if retain else 'two night libraries forced off')
    assert len(selection)==150
    assert ''.join(manifest[:120])==(P/'sources.sha256').read_text()
    assert (ROOT/'jf1_patch.py').read_bytes()==(ROOT/'jf1/bed/patch.py').read_bytes()
    write(ROOT/'selection.csv',table('family selector selector_sha mode library path source_sha bytes default gate effective_mode revision',selection))
    write(ROOT/'evidence/replay.csv',table('family mode lib R5_reference R5_sha R6_sha identical effective_mode',replay_rows))
    write(ROOT/'sources.sha256',''.join(manifest))
    patchfile('minimal.patch',[f'jf1/{k}/patch.py' for k in NEW])
    print('PASS 120 retained and 30 new full texts, 2 isolated keys, 8 night activation requests resolved off')

if __name__=='__main__':
    if not __debug__: raise SystemExit('enable assertions')
    main()

