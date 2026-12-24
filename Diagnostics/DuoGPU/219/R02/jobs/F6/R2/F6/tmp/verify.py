from pathlib import Path
import json, re, difflib, sys
sys.path.insert(0,str(Path.cwd()))
import check,patch
from hashlib import sha256
P=check.D/'reviews/R1/F6/input/F6'
sha=lambda p:sha256(p.read_bytes()).hexdigest()
for mode in ['split','on']:
    raw=json.load(open('evidence/'+mode+'.json'))
    assert sha(Path('patch.py'))==raw['patch_sha256']
    for n in patch.LIBS:
        lib=Path('libraries')/mode/(n+'.metal')
        a=(check.BASE/'A1'/lib.name).read_text()
        b=lib.read_text()
        assert sha(lib)==raw['out_sha256'][n]
        assert f'{mode} {n} {sha(lib)}' in Path('evidence/check.log').read_text()
        assert patch.transform(a,mode)==b
        check.stage_guard(b)
        assert b.count('inline metal::float4 f6_')==7
        print(mode,n,'7 helpers, match M1, CPU input and disk',sha(lib))
for n in patch.LIBS:
    f1=check.D/'jobs/F1/R1/F1/on'/(n+'.metal')
    a=f1.read_text()
    b=patch.transform(a,'on')
    check.stage_guard(b)
    assert b.count('// duo219 ')==1
    reduced=b.replace('// F6 R2 on\n','')
    for name in patch.ENTRIES:
        orig=patch.block(a,name)
        change=patch.block(b,'f6_'+name)+'\n\n'+patch.block(b,name)
        reduced=reduced.replace(change,orig)
    assert reduced.replace(patch.block(b,'brdf'),patch.block(a,'brdf'))==a
    print('F1 input',n,sha(f1),'non-overlap preserved, memory only')
scene='graphics/src/apple/scene.rs'
pipeline='graphics/src/apple/pipeline.rs'
ref=(check.BASE/'src218'/scene).read_text()
root=check.D/'work/app'
print('work/app draw copies',patch.dispatch((root/scene).read_text(),(root/pipeline).read_text(),ref))
for rel in [scene,pipeline]:
    print(rel,sha(root/rel))
for p in [*Path('.').glob('*.msl'),Path('patch.py'),Path('api.md'),Path('check.py'),Path('cases.hpp'),Path('cpu.hpp')]:
    assert sha(P/p)==sha(check.D/'jobs/F6/R1/F6'/p)
for patchfile, paths in [('minimal.patch',[Path('patch.py'),Path('anchors.json'),*sorted(Path('.').glob('*.msl'))]),
                         ('profile/minimal.patch',[Path('profile/patch.py'),Path('profile/selector.rs')])]:
    content=[]
    for p in paths:
        original=P/p
        a=original.read_text().splitlines(keepends=True) if original.exists() else []
        b=p.read_text().splitlines(keepends=True)
        if a==b: continue
        assert b[-1].endswith('\n') and (not a or a[-1].endswith('\n'))
        changes=list(difflib.unified_diff(a,b,fromfile='a/'+str(p) if a else '/dev/null',tofile='b/'+str(p),n=3))
        content+=changes
        i=0
        replay=[]
        for line in changes[2:]:
            if line.startswith('@@'):
                j=max(0,int(re.match(r'@@ -(\d+)',line)[1])-1)
                assert j>=i
                replay.extend(a[i:j]);i=j
            else:
                if line[0]!='+':
                    assert a[i]==line[1:]
                    i+=1
                if line[0]!='-':
                    replay.append(line[1:])
        assert replay+a[i:]==b
        print(p,'patch replay OK')
    Path(patchfile).write_text(''.join(content))
    print(patchfile,sha(Path(patchfile)))
