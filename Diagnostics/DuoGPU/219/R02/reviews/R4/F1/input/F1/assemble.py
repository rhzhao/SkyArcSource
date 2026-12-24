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
P = D / "reviews/R3/F1/input/F1"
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


def main():
    assert ROOT == D/'jobs/F1/R4/F1' and __debug__
    assert digest((P.parents[1]/'input.sha256').read_bytes())=='b0a217e74348e9cbe42fd5f7cda892624cabb732d20bf5e0649ddb4601c40f8f'
    assert (ROOT/'jf1_patch.py').read_bytes()==(ROOT/'jf1/bed/patch.py').read_bytes()
    pre = {k:(BASE/(k+'.metal')).read_text() for k in LIBS}
    manifest, selection, changes = [],[],[]
    for label,mod,root in packages():
        selector = Path(mod.__file__)
        patches=[]
        for lib,src in pre.items():
            name = lib+'.metal'
            data = {mode:mod.transform(src,mode) for mode in ('off','split','on')}
            assert data['off']==src and data['split']!=src and data['on']==mod.transform(src)!=data['split']
            if label not in ('page','vs_closure'):
                assert data['split']==(P/'control/split'/name).read_text()
            for mode,text in data.items():
                assert 'f1_at_night(' not in text
                dest=root/mode/name
                write(dest,text)
                rel=dest.relative_to(ROOT)
                if label!='vs_closure':
                    previous=(P/rel).read_text()
                    old_wrapper=previous.count('bool f1_at_night(')
                    assert old_wrapper==int(mode!='off' and not (mode=='split' and label=='page'))
                    if old_wrapper:
                        pred=mod._function(previous,'bool f1_at_night')
                        clean=previous.replace(pred+'\n\n','').replace('f1_at_night(g)','at_night()' if lib=='night' else 'at_night(g)')
                        assert clean==text
                    else:
                        assert previous==text
                    assert (P/'literal'/rel).read_text()==text
                    changes.append((label,mode,lib,digest(previous),digest(text),old_wrapper))
                manifest.append(digest(text)+'  '+str(rel)+'\n')
                selection.append((label,selector.relative_to(ROOT),digest(selector.read_bytes()),mode,lib,
                                  rel,digest(text),len(text.encode()),'A','offline_only'))
            delta=diff(data['split'],data['on'],'split','on',name)
            assert replay(data['split'],delta)==data['on']
            patches.append(delta)
        for lib in reversed(LIBS):
            for mode in ('on','split','off'):
                assert mod.transform(pre[lib],mode)==(root/mode/(lib+'.metal')).read_text()
        write(root/'delta.diff',''.join(patches))
        if label not in ('F','page'):
            patchfile(str(root.relative_to(ROOT)/'minimal.patch'),[str(selector.relative_to(ROOT))])
        print(label,'15 complete sources, modes, reverse order, replay')
    assert sum(row[-1] for row in changes)==65 and len(changes)==105 and len(selection)==120
    write(ROOT/'selection.csv',table('family selector selector_sha mode library path source_sha bytes default gate',selection))
    write(ROOT/'evidence/restore.csv',table('family mode library R3_sha R4_sha removed_wrapper',changes))
    write(ROOT/'sources.sha256',''.join(manifest))
    patchfile('minimal.patch',['patch.py','page_patch.py','jf1_patch.py']+
              ['jf1/'+k+'/patch.py' for k in KEYS])
    print('105 retained, 65 predicate repairs, 15 independent vertex controls')


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('enable assertions')
    main()

