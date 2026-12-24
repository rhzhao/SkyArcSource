from pathlib import Path
from itertools import product
from math import inf, nan
from struct import pack, unpack
from hashlib import sha256
import patch

root=Path(__file__).resolve().parent / 'copy'
host=root / patch.FILE
src=Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217/lab') / patch.FILE
base=src.read_bytes()
assert sha256(base).hexdigest()==patch.BASE
assert not host.is_symlink() and host.stat().st_nlink==1 and host.resolve()==host
host.write_bytes(base)
for anchor in (patch.BODY,patch.HEADER,patch.CALL):
    for replacement in ('',anchor*2):
        try: patch.change(base.decode().replace(anchor,replacement))
        except ValueError: continue
        raise AssertionError('anchor')
host.write_bytes(base+b' ')
try: patch.apply(root)
except ValueError as e: print(e)
else: raise AssertionError('drift')
host.write_bytes(base)
print(patch.apply(root))
post=host.read_bytes()
try: patch.apply(root)
except ValueError as e: print(e)
else: raise AssertionError('duplicate')
assert post==host.read_bytes() and src.read_bytes()==base
assert post.split(b'fn profiled(')[1]==base.split(b'fn profiled(')[1]
print('anchor guards 6/6, profile unchanged')
def f(bits): return unpack('f',pack('I',bits))[0]
values=(-inf, f(0x41ffffff),32.,f(0x42000001),inf,nan)
count=reads=saved=0
for n in (1,2,3,4,6,8,9,12,16):
    samples=product(values,repeat=n) if n<=4 else ( (inf,)*k+(v,)+(40.,)*(n-1-k) for k in range(n) for v in values )
    for arr in samples:
        m=inf
        for x in arr: m=min(m,x)
        for h in (32.,inf,nan):
            out=inf
            for i,x in enumerate(arr):
                if x<=h:
                    out=-inf
                    break
            assert (m>h)==(out>h),(arr,h)
            count+=1
            reads+=n
            saved+=n-i-1
print('synthetic predicate checks, baseline reads, skipped reads',count,reads,saved)
print('wrong strict < would accept equality',32.<32.,'vs',32.<=32.)
