from struct import pack, unpack
from pathlib import Path
def f(x): return unpack('f',pack('f',x))[0]
def nextup(x): return unpack('f',pack('I',unpack('I',pack('f',x))[0]+1))[0]
s=Path(__file__).resolve().parents[2]/'frozen/graphics/shaders'
assert 's.paint.w==33. || s.paint.w==34. || s.paint.w==35.' in (s/'scene.wgsl').read_text()
assert 'if k==6.&&n.y>.85' in (s/'district.wgsl').read_text()
for w in [33.,nextup(33.),34.,35.]:
 print(w,'exact branch',w in (33.,34.,35.),'round branch',round(w) in (33,34,35))
for y in [f(.85),nextup(.85)]:
 print('ny',y,'membrane for k=6',y>f(.85))
# pixel footprint=2, panel-boundary coordinate, curb_line at distance 0
radius=f(f(2*f(.23))*.5)
h=f(.052)
t=f(-f(h-radius)/f(f(h+radius)-f(h-radius)))
joint=f(f(1-f(f(t*t)*f(3-f(2*t))))*f(h/radius))
assert joint>0
print('fp 2 near 0, membrane joint',joint,'factor change if omitted',f(f(.29)*joint))
# overhead view, sun occluded but daylight persists, ray.y=1
print('vis 0, sun.w 1, facing 1, rim RGB',*[f(f(x)*f(.046)) for x in (.38,.46,.52)])
