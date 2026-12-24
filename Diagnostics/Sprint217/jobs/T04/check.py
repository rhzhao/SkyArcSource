#!/usr/bin/env python3
"""Algebraic witnesses for Sprint217 SEA. Does not launch the renderer."""
import math as m
from pathlib import Path
from struct import pack,unpack
D=Path(__file__).resolve().parents[2]
A=D/'lab/graphics/src/apple'
B=D/'proof/M03stable/src/graphics/shaders'
for path, anchor in [(A/'scene.rs','h.truncate() - local * h.w'),(A/'scene.rs','let (sx, sy) = (2.004 / W as f32, 2.004 / H as f32)'),(A/'route.rs','43f32.to_radians(), aspect, 0.55'),(A/'route/nora.rs','39f32.to_radians(), aspect, 0.55'),(B/'scene.wgsl','select(1.,1.38,period_has(PERIOD_STRONG_WAVES))'),(B/'waves.wgsl','s+.22*(s*s-.5)')]:
    assert anchor in path.read_text(), path
f=lambda x:unpack('f',pack('f',x))[0]
W,H=2853,2007
edge=1.002
def dy(pitch,fov,y):
    p=m.radians(pitch)
    return -m.sin(p)+y*m.cos(p)*m.tan(m.radians(fov/2))
for tag,alt,pitch,fov,boom in [('10/24',816,12,43,36),('09/23',2620,22,43,36),('27',580,22,43,36),('N01',371,15.5,39,30.5),('N02',263,14,39,30.5),('N03',167.6,9.2,39,30.5),('N04',152.6,6,39,30.5)]:
    print(tag,'eye_y, padded d.y min/max, near max radius',*[round(x,6) for x in (alt+boom*m.sin(m.radians(pitch)),dy(pitch,fov,-edge),dy(pitch,fov,edge),.55*m.sqrt(1+edge**2*(1+(W/H)**2)*m.tan(m.radians(fov/2))**2))])
ampl=sum([.382,.222,.153,.091,.041,.037,.026,.018])
peak=ampl*2.49*1.38
assert peak<3.5 and 65+850+35000<35916
print('wave absolute max, slack',peak,3.5-peak)
for n,res in [(64,W),(48,H)]:
    step=f(f(2.004)/n)
    xs=[f(f(-edge)+f(i*step)) for i in range(n)]
    diffs=[b-f(a+step) for a,b in zip(xs,xs[1:])]
    print('FP32 cell disjoint boundaries (unfused), worst gap (NDC, px)',sum(x>0 for x in diffs),max(diffs),max(diffs)*res/2)
    assert max(diffs)>0
# Counterexample 1. Same reverse-Z perspective family, larger near.
# Local eye 0 and constant terrain 65 over entire footprint, no refinement.
# For every cell the first height trial is 100-40=60. All terrain clipped.
lo,hi=[-dy(60,43,y) for y in (edge,-edge)]
assert lo>0 and 65<100-32 and 65>60+.5
assert (100-65)/lo<80<(100-3.5)/hi
print('near witness: terrain max forward, near, sea min forward',(100-65)/lo,80,(100-3.5)/hi)
# Counterexample 2. VP built for local true eye = 0, supplied local stale.
# Direction at z=.5 shifts by -local * .5/.55. Choose unit spurious centre.
s=m.sin(m.radians(25))
stale=-2*s*.55/.5
min_dy=dy(25,43,-edge)-stale*.5/.55
assert min_dy>0 and .98<m.hypot(-s-stale*.5/.55,m.cos(m.radians(25)))<1.02
assert 100/s<35915 and 100+stale>=64
print('stale local y, false minimum dy, true centre forward at sea y=0',stale,min_dy,100/s)
# Counterexample 3. Inverse rows [1,0,0,0],[0,1,0,0],[0,0,0,-1],[-.999,0,1/.55,1-.5/.55].
# Invertible. Centre length is 1, with local zero. Corner test accepts this W.
hw=lambda x,z:1-.999*x+(z-.5)/.55
assert hw(1,.5)>0 and hw(edge,.5)<0 and hw(1,0)<0
print('nonstandard inverse w: unit edge, padded edge, z0 at unit edge',hw(1,.5),hw(edge,.5),hw(1,0))
import csv,collections
for group in ['photo','motion','weather']:
    with (D/f'run/Checked-{group}-2-base/raw.csv').open() as f1:
        rows=collections.Counter((r['id'],r['skip'],r['vis'] if group=='weather' else '-') for r in csv.DictReader(f1) if r['quality']=='2' and r['arm']=='B' and r['sea']=='1' and r['id'] in ['09','10','23','24','27','38','52'])
        print(group,sorted(rows.items()))
