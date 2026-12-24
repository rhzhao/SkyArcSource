"""Bake Studio's five polygons over the original survey. Run from engine root.
Requires numpy and scipy. Pass the unmodified grid as argv[1] (see regions.sh).
Coordinates are metres, +Z south. No noise generation in the flight loop.
"""
from pathlib import Path
import json
import zlib
import sys
import numpy as np
from scipy.ndimage import gaussian_filter as blur, distance_transform_edt as edt, zoom


root = Path('fixtures/world')
plan = json.loads((root/'studio-regions.json').read_text())
src = np.fromfile(sys.argv[1], '<f4').reshape(3073, 3073)
coords = np.arange(-24576,24577,16,dtype=np.float32)
x,z = coords[None,:],coords[:,None]
rng = np.random.default_rng(49004)

def smooth(a,b,t):
    t = np.clip((t-a)/(b-a),0.,1.)
    return t*t*(3.-2.*t)

def mix(a,b,t):
    return a+(b-a)*t

def polygon(r):
    u,v = np.asarray(r['polygonXZ']).reshape(-1,2).T
    p,q = np.roll(u,1),np.roll(v,1)
    mask = np.zeros_like(src, bool)
    for j,y in enumerate(coords):
        k = (v>y) != (q>y)
        cuts = np.sort(u[k]+(y-v[k])*(p[k]-u[k])/(q[k]-v[k]))
        for a,b in np.searchsorted(coords,cuts).reshape(-1,2):
            mask[j,a:b] = True
    return mask

def distance(m):
    return (edt(m)-edt(~m)).astype('f')*16

def field(n):
    return zoom(rng.standard_normal((n,n)).astype('f'),3073/n,order=3)

north,gorge,peaks,west,south = map(polygon,plan['regions'])
protected = peaks|west|south
outside = ~(protected|north|gorge)
d = distance(protected)
# Vegetation mask for the original preserve. Snow uses world elevation.
alpine = smooth(96,420,d)
np.rint(255*alpine[::4,::4]).astype('u1').tofile(root/'alpine.mask')
edited = src.copy()
stamps = np.array(plan['layer'][6:]).reshape(-1,2)
edited.flat[stamps[:,0].astype(int)] = stamps[:,1]
# Roll off the old ridges into a mosaic of open meadows, drumlins and
# winding draws. The existing tidal contour and low coastal infrastructure stay fixed.
climate = np.clip(.5+.31*field(21),0.,1.)
spurs = field(72)
grain = field(322)
shelf = blur(np.maximum(src,0.),16)
roll = 36+np.minimum(390,shelf*.225)*(.36+.6*climate)+spurs*(14+20*climate)
roll += 9*field(155)+2.4*grain-25*np.exp(-6*(spurs-.3)**2)
roll = 24+np.logaddexp(0,(roll-24)/23)*23
hills = mix(src,np.minimum(roll,535),smooth(29,105,src))
# Feather inwards too. The skirt cannot leave a wall of former summit
# elevations on the outside of a hand-drawn boundary.
rim = np.minimum(665+32*spurs,np.maximum(0,shelf)*.53)
skirt = mix(hills,np.maximum(rim,hills),smooth(-1320,140,d)*smooth(36,250,src))
h = mix(skirt,src,smooth(0,635,d))
# Honour the hand-levelled northern terraces with a low-pass transition.
blend = smooth(-176,168,distance(north))*(1-smooth(-80,176,d))
soft = blur(edited,7)
terrace = np.minimum(soft,640+.13*soft)+5*grain+9*spurs
h = mix(h,mix(edited,terrace,smooth(12,120,edited)),blend)
# Original western and eastern lake beds and both original outlets. Protect
# the wetted footprint and form a low rolling bank, not a new mountain crest.
water = np.zeros_like(src)
water[848:1329,1936:2865] = np.fromfile(root/'eastern-river.bin','<u2').reshape(481,929,2)[:,:,1]/8
u,v = x+6800,z-4340
c,s = np.cos(.27),np.sin(.27)
west_lake = ((u*c-v*s)/2870)**2+((u*s+v*c)/1690)**2<1
water[west_lake] = 738.
wet = (water>0)&(src<water)
dist,idx = edt(~wet,return_indices=True)
dist = dist.astype('f')*16
near = water[tuple(idx)]
del idx
bank = blur(near,8)
rise = (19+2*grain+4*spurs)*smooth(0,165,dist)
bench = mix(bank+rise, hills, smooth(80,1750,dist))
h = np.maximum(h,np.minimum(src,bench))
# Tuck hidden stage under the new slopes instead of levelling the land
# out to the old rectangular guard texels. Retain the shoreline exactly.
relax = (dist>64)&~west_lake&(water>0)&~wet
water[relax] = np.minimum(water[relax],np.maximum(0,h[relax]-15))
h = np.where((dist<=32)|(water>0)&(src<water+12),src,h)
h = np.where((water>0)&~wet,np.maximum(h,water+np.minimum(12,src-water)),h)
water[west_lake] = 0
# Replace the former X-monotone ledges with a branching watershed.
from watershed import fold, carve
fold(h,src,x,z,d,hills,spurs,grain,dist,[west,peaks,south])
h[wet]=src[wet]
water[west_lake]=738.
h=np.where((water>0)&~wet,np.maximum(h,water+np.minimum(9,src-water)),h)
water[west_lake]=0
carve(h,water,x,z,grain,spurs,wet,src,root)
# Blend out to the undisturbed road survey before packing the height tiles.
# The road mesh is authored in absolute metres. Keep its interpolation
# neighbourhood and building pads, including the two bridges.
city = zlib.decompress(Path('graphics/assets/district-runtime.bin').read_bytes())
count = np.frombuffer(city,'<u4',6)[4]
roads = np.frombuffer(city,'<f4',count*7,24).reshape(-1,7)
paved = np.zeros_like(src,bool)
i,j = np.rint(roads[:,[0,2]]/16+1536).astype(int).T
paved[j,i] = True
parcel = np.unpackbits(np.fromfile('graphics/assets/district.mask','u1'),bitorder='little').reshape(1536,512)
paved[1196:1964,1536:1792] |= parcel.reshape(768,2,256,2).any(axis=(1,3))
influence = edt(~paved).astype('f')*16
h = mix(src,h,smooth(38,138,influence))
# The old summit station lies *outside* the preserve. Continue the ridge
# down to an 815 m wooded shoulder and seat the upper platform there.
along = -.36*(x+7968)+.9329523*(z-5088)
side = .9329523*(x+7968)+.36*(z-5088)
pad = np.interp(along,[0,350,540,710,950,1150,1390,1670],[750,808,827,840,805,788,812,756])
pad += np.minimum(0,24-abs(side))*.18
strip = smooth(220,480,along)*(1-smooth(1400,1730,along))*(1-smooth(25,385,abs(side)))
h = mix(h,pad.astype('f'),strip*(~wet))
h[wet]=src[wet]
assert not (outside & (alpine>0)).any()
np.rint(water[848:1537,1664:2865]*8).astype('<u2').tofile(root/'catchment.bin')
# 32x32 sparse tiles, sentinel posts inherit exact source values.
changed = np.abs(h-src)>.0625
assert not changed[-1,:].any() and not changed[:,-1].any()
packed = np.where(changed,np.rint((h+512)*8),65535).astype('<u2')
tiles = packed[:-1,:-1].reshape(96,32,96,32).transpose(0,2,1,3).reshape(-1,1024)
live = (tiles!=65535).any(axis=1)
with (root/'foothills.bin').open('wb') as f:
    np.where(live,live.cumsum(),0).astype('<u2').tofile(f)
    tiles[live].tofile(f)
print('updated',changed.sum(),'tiles',live.sum())
print('exterior land percentiles', np.percentile(h[outside&(h>0)],[25,50,75,95,99,100]))
for i,r in enumerate([north,gorge,peaks,west,south]):
    print('region',i+1,'max',round(src[r].max()),round(h[r].max()),'unchanged %',round(100*(~changed[r]).mean(),2))
plan["format"] = "SkyArc Studio 04"
plan['layer'] = plan['layer'][:3]+[0,0,0]
(root/"Regions04.json").write_text(json.dumps(plan,ensure_ascii=False))
