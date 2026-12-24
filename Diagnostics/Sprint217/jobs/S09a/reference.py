"""Read-only Sprint217 static fixtures. No GPU or shader compilation."""
from pathlib import Path
from hashlib import sha256
from struct import pack, unpack
D=Path(__file__).resolve().parents[2]
def f(x):return unpack('<f',pack('<f',x))[0]
def bits(x):return unpack('<I',pack('<f',x))[0]
def number(i):return unpack('<f',pack('<I',i))[0]
for file in sorted((D/'baseline').glob('*.metal')):
    src=file.read_bytes()
    print(file.name,sha256(src).hexdigest())
    for name in ['tree_fs','leaf_fs']:
        for i,line in enumerate(src.splitlines(),1):
            if line.startswith(b'fragment ') and (name+'(').encode() in line:print(name,i)
T=bits(.415)
for i in [T-1,T,T+1]:
    print('alpha',hex(i),number(i),'keep',number(i)>=f(.415))
for pixels,full,small in [(13,.25,.75),(25.5,.25,.75),(25.5,.75,0),(38,.25,.75)]:
    t=max(0,min(1,(pixels-13)/25))
    weight=1-t*t*(3-2*t)
    alpha=(1-weight)*full+weight*small
    print('px/full/small/weight/alpha/main_keep/leaf_keep',pixels,full,small,weight,alpha,alpha>=f(.415),full>=f(.415))
for dist in [360,490,620]:
    for light in (0,.5,1):
        t=(dist-360)/260
        print('d/compare/tree/other',dist,light,*[round(1-k*(1-light)*(1-t*t*(3-2*t)),6) for k in (.53,.82)])
for step in [12,120]:
    print('snap',step,[round(v)*step for v in [-1.5,-.5,.5,1.5]])
