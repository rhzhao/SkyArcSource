import difflib,re,sys
from pathlib import Path
from hashlib import sha256
base=Path(sys.argv[1])
plans={'minimal.patch':['patch.py','group.py','groups.json'],
       'profile/minimal.patch':['profile/selector.rs','profile/check_profile.py','profile/proof.py','profile/asset_test.py','profile/asset_cases.rs'],
       'rough/minimal.patch':['rough/patch.py'],
       'checks.patch':['assemble.sh','cases.hpp','cpu.hpp','trial_trace.hpp','check.py','check_chain.py','check_groups.py','check_trials.py','negative.py']}
for name,files in plans.items():
    content=[]
    for key in files:
        ref=base/key
        a=ref.read_text().splitlines(True) if ref.exists() else []
        b=Path(key).read_text().splitlines(True)
        assert a!=b and b[-1].endswith('\n') and (not a or a[-1].endswith('\n'))
        diff=list(difflib.unified_diff(a,b,fromfile='a/'+key if a else '/dev/null',tofile='b/'+key))
        out=[]
        pos=0
        for line in diff[2:]:
            if line.startswith('@@'):
                idx=max(0,int(re.match(r'@@ -(\d+)',line)[1])-1)
                assert idx>=pos
                out.extend(a[pos:idx])
                pos=idx
            else:
                if line[0]!='+':
                    assert a[pos]==line[1:]
                    pos+=1
                if line[0]!='-':
                    out.append(line[1:])
        assert out+a[pos:]==b
        content+=diff
        print(key,'replayed OK')
    p=Path(name)
    p.write_text(''.join(content))
    print(name,sha256(p.read_bytes()).hexdigest())
changes={str(p) for p in Path('.').rglob('*') if p.is_file() and p.suffix in ('.msl','.rs','.py','.sh','.hpp','.json') and p.parts[0] not in ('evidence','tmp') and (not (base/p).exists() or (base/p).read_bytes()!=p.read_bytes())}
assert changes=={key for files in plans.values() for key in files}
print('all changed/new implementation and test sources covered',len(changes))
