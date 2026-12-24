from patch import apply,INPUTS,sha256
from pathlib import Path
from struct import pack,unpack
import re
def check_reject(x):
    try: apply(x)
    except ValueError: return
    raise AssertionError('accepted wrong input')

for name,digest in INPUTS.items():
    src=(Path(__file__).resolve().parents[2]/'proof/M03stable'/(name+'.metal')).read_text()
    out=apply(src)
    check_reject(out)
    check_reject(src+' ')
    assert src.count('detail_sun(')==4
    for token in ('g.sun.w','g.climate.x','g.atmosphere.x','nativeAny(','.sample(','dfdx(','dfdy('):
        assert out.count(token)==src.count(token)
    before,after=src.split(next(l for l in src.splitlines() if 'metal::abs(q_17 -' in l))
    assert out.startswith(before) and out.endswith(after)
    def extract(x):
        return [tuple(map(float,re.findall(r'-?\d+\.\d+',l))) for l in re.findall(r'metal::abs\(q_17 - metal::float2\([^)]+\)\) < metal::float2\([^)]+\)',x)]
    boxes=extract(src)
    assert extract(out)==boxes[::-1] and len(boxes)==5
    print(name,digest,sha256(out.encode()).hexdigest(),'PASS')
def f(x):return unpack('f',pack('f',x))[0]
def around(x):
    i=unpack('I',pack('f',x))[0]
    return [unpack('f',pack('I',i+k))[0] for k in (-1,0,1)]
def points(index):
    return {0.0}|{v for box in boxes for k in (-1,0,1) for v in around(box[index]+k*box[index+2])}
count=hits=0
for z in points(1)|{v for t in (-6000,-3500,8800,10000,16000) for v in around(t)}:
    n=4 if z<-6000 else 3 if z<-3500 else None if z<8800 else 2 if z<10000 else 1 if z<16000 else 0
    for x in points(0):
        def inside(b):return abs(f(x-b[0]))<b[2] and abs(f(z-b[1]))<b[3]
        expected=any(map(inside,boxes))
        assert expected==(n is not None and inside(boxes[n])),(x,z,n)
        count+=1
        hits+=expected
print('f32 union',count,'hits',hits,'mismatch 0')
