"""Replay validation. Hash manifests refer to their own stage labels, normalized just for comparison."""
from shared5 import *
def replay(other):
    assert sys.dont_write_bytecode and Path.cwd()==A and len(other)==3 and all(p.isalnum()for p in other)
    baseline=['stage','detail','check']
    assert set(other).isdisjoint(baseline)
    checks=[]
    for x,y in zip(baseline,other):
        left=A/x;right=A/y
        a={p.name for p in left.iterdir()if p.is_file()}
        b0={p.name for p in right.iterdir()if p.is_file()}
        if x=='check':b0.discard('replay.csv')
        assert a==b0,(x,a-b0,b0-a)
        for name in sorted(a):
            p=left/name;q=right/name
            m=p.read_bytes();n=q.read_bytes()
            if name.endswith('.sha256'):
                for l,r in zip(baseline,other):
                    n=n.replace(('/jobs/D1/r5/'+r+'/').encode(),('/jobs/D1/r5/'+l+'/').encode())
                # Canonical order is by relative path. The labels repeatA and repeatB
                # sort differently than stage and detail before substitution.
                assert n.endswith(b'\n')
                n=b'\n'.join(sorted(n.splitlines(),key=lambda row:row.split(b'  ',1)[1]))+b'\n'
            same=m==n
            assert same,(x,name)
            checks.append((x,y,name,len(m),hashlib.sha256(m).hexdigest(),int(same)))
    table(A/other[-1]/'replay.csv','reference rerun artifact bytes hash_or_normalized match',checks)
    print('independent replay identical',len(checks),'artifacts')
if __name__=='__main__':replay(sys.argv[1:])
