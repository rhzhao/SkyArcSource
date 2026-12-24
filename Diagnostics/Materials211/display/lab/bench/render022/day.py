"""Single-factor D specializations. Only run under the existing daylight guard."""
import sys
from pathlib import Path
src, dst = map(Path,sys.argv[1:])
d=(src/'daylight.metal').read_text()
a=(src/'hardware.metal').read_text()
sun='''bool no_direct_sun(
    constant Globals& g
) {
    float _e3 = g.sun.w;
    return _e3 <= 0.0;
}'''
if sun not in d:
    marker=sun.split('{')[0]+'{\n    return false;\n}'
    assert d.count(marker)==1 and a.count(sun)==1
    d=d.replace(marker,sun)
assert d.count(sun)==1 and d.count('g.optics.x')==31
b=d.replace(sun,sun.split('{')[0]+'{\n    return false;\n}')
c=d.replace('g.optics.x','1.0')
for k,v in dict(A=a,D=d,B=b,C=c).items():
    assert v.count('tracer.intersect(')==5
    (dst/(k+'.metal')).write_text(v)
