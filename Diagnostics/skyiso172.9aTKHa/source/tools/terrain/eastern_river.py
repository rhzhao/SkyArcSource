"""Rebuild the eastern catchment from the accepted 16 m survey and pre-brush relief.
Run from SkyArcEngine: python3 tools/terrain/eastern_river.py <accepted.bin> <pre-brush.bin>.
Coordinates in metres, x east, z south. Fixed-point records contain bed and stage.
"""
import sys
from pathlib import Path
import numpy as np

def field(path):
    a=np.fromfile(path,'<u2').reshape(3073,3073,2)
    return a[848:1329,1936:2865,0]/8-512
old,rock=map(field,sys.argv[1:3])
z,x=np.mgrid[-11008:-3327:16,6400:21249:16]
assert x.shape==old.shape==(481,929)
def mix(a,b,t):return a+(b-a)*t
def fade(a,b,x):
    t=np.clip((x-a)/(b-a),0,1)
    return t*t*(3-2*t)
def interp(p,x):
    a,b=np.transpose(p)
    return np.interp(x,a,b)
def spline(p,x):
    a,b=np.transpose(p)
    slope=np.gradient(b,a)
    j=np.clip(np.searchsorted(a,x)-1,0,len(a)-2)
    w=a[j+1]-a[j]
    t=np.clip((x-a[j])/w,0,1)
    return mix(b[j],b[j+1],t*t*(3-2*t))+w*t*(1-t)*((1-t)*slope[j]-t*slope[j+1])
# Follow the original bend near 13 km and the long northern reach below.
route=[(9600,-7040),(10032,-7210),(10464,-7360),(10768,-7300),(11104,-7456),
 (11488,-7280),(11904,-7460),(12384,-7280),(12896,-6980),(13232,-6870),
 (13584,-7090),(13872,-7392),(14240,-7472),(14640,-7232),(15008,-7312),
 (15360,-7696),(15776,-7830),(16288,-7616),(16688,-7424),(17040,-7510),
 (17440,-7744),(17776,-7632),(18272,-7890),(18800,-7616),(19184,-7380),
 (19616,-7168),(20048,-7270),(20672,-7472),(21300,-7344)]
def course(x):
    return spline(route,x)+(24*np.sin(x/87)+11*np.sin(x/46+1.5)+3*np.sin(x/23))*fade(9950,11000,x)
center=course(x)
slope=(course(x+96)-course(x-96))/192
u=(z-center)/np.sqrt(1+slope*slope)
# A monotone surface with step pools alternating with steeper gorge reaches.
# The downstream end opens into the low tidal basin, then into the east sea.
profile=[(10336,1264),(10900,1241),(11312,1085),(11904,1025),(12272,908),
 (13056,824),(13504,792),(13840,610),(14320,548),(15024,504),(15536,348),
 (16176,279),(16624,228),(17312,51),(17680,12),(18000,0)]
def stage(x):
    h=np.zeros_like(x,dtype=float)+1264
    for (a,p),(b,q) in zip(profile,profile[1:]):
        t=np.clip((x-a)/(b-a),0,1)
        h+=(q-p)*(.4*t+.6*t*t*(3-2*t))
    return np.maximum(0,h)
level=stage(x)
grain=np.sin(.022*x+.015*z)+.57*np.sin(.041*z-.025*x)+.25*np.cos(.098*x-.074*z)
detail=grain+.3*np.sin(x*.17+z*.14)
half=interp([(10000,54),(10600,40),(11500,31),(12300,43),(13200,55),(14100,62),
 (15500,84),(16500,106),(17600,140),(18400,203),(19100,181),(20000,231),(20700,322)],x)
half=half*(1+.122*np.sin(x/165)+.07*np.sin(x/67)) + 3.5*detail
bank=np.abs(u)-half
# Asymmetric talus benches and exposed walls with alternating cutbanks.
gorge=sum(np.exp(-((x-a)/w)**2) for a,w in [(11240,350),(12272,370),(13744,460),(15536,500),(17136,390)])
side=np.tanh(u/80)*np.sin(x/247)
v=np.maximum(bank,0)
bench=22+21*(1-gorge*.68)+14*side
face=np.maximum(v-bench,0)
rib=np.sin((x+.35*z)/74)+.5*np.sin((x-.5*z)/33)+.3*grain
wall=v*(.27+.13*side+.12*gorge)+face*(.43+1.02*gorge+.17*side+.105*rib)
wall*=1-.42*fade(340,1050,v)
channel=level+np.where(bank<0,np.maximum(bank*.38,-10-half*.067),wall)
channel+=detail*fade(0,80,v)*3.7
# Merge the original lake with the user's widened southern arm. Keep
# existing west and north shorelines, with lobes carved through the old rim.
def ellipse(a,b,rx,rz,angle):
    c,s=np.cos(angle),np.sin(angle)
    return (np.hypot(((x-a)*c+(z-b)*s)/rx,((z-b)*c-(x-a)*s)/rz)-1)*min(rx,rz)
def union(a,b,k):
    return np.minimum(a,b)-np.maximum(k-np.abs(a-b),0)**2/(4*k)
d=ellipse(9650,-6810,1070,618,.65)
for args in [(10190,-6610,826,603,-.48),(10040,-6170,670,535,.55),
 (10340,-5620,503,680,-.35),(10230,-5130,302,580,.33),
 (10610,-5470,603,257,-.57),(9700,-5480,486,165,.33),
 (10400,-7270,439,179,-.32),(9260,-7340,668,453,.43)]:
    d=union(d,ellipse(*args),95)
d+=grain*18+28*np.sin(x/83+z/186)+16*np.cos(z/67)+detail*4
lake=1264+np.where(d<0,np.maximum(-89+grain*4,.32*d),d*(.36+.09*np.sin(x/100)))
# Reconstruct the non-edited slopes as a continuous valley rim.
shore=union(rock,lake,18)
shore=mix(shore,np.maximum(shore,1264+np.maximum(0,d)*.14),fade(110,470,d)*fade(9280,9790,x))
lakebox=np.maximum(np.abs(x-10080)-830,np.abs(z+6400)-1560)
shore=mix(rock,shore,fade(780,310,lakebox))
# Preserve the northwest archipelago while branching the lake into the gorge.
bowl=ellipse(8520,-8430,2010,1050,1.12)
margin=union(d,bowl,220)
envelope=union(margin,bank+np.maximum(10250-x,0)*1.7,180)
support=fade(545,250,envelope)
# Full stage across the channel. Taper to zero well inside the dry hills.
support*=fade(-11008,-10352,z)*fade(-3328,-4096,z)*fade(6400,7040,x)
surface=level*support
deep=fade(10160,10736,x)
valley=mix(shore,channel,fade(1120,520,v)*fade(9700,10360,x))
valley=mix(valley,union(shore,channel,10),fade(10800,10220,x)*fade(9700,10250,x)*fade(620,280,v))
valley=mix(valley,channel,deep*fade(820,440,v))
# Rejoin original mountains beyond the valley. Retain the lower tidal cove.
low=mix(channel,rock,fade(74,610,v))
low=union(low,rock,8)
valley=mix(valley,low,fade(17040,18048,x))
valley=mix(valley,rock,fade(20512,21184,x))
# Smooth over the hand-painted zero-depth bed; untouched terrain stays intact.
zone=np.maximum(fade(970,520,lakebox),fade(1440,915,np.abs(z-center))*fade(10000,10900,x))
zone=np.maximum(zone,fade(460,180,bowl))
zone*=fade(6528,7184,x)*fade(21200,20784,x)*fade(-10960,-10352,z)*fade(-3400,-4144,z)
bed=mix(old,valley,zone)
# Keep only water supported within the new watershed.
bed=np.where((support>0)&(support<1)&(level>1),np.maximum(bed,surface+12),bed)
# Relax extreme slopes left behind by the old vertical brush and tight bends.
weight=zone*fade(27,145,bank)*fade(50,260,bed-surface)
for _ in range(14):
    avg=(np.roll(bed,1,0)+np.roll(bed,-1,0)+np.roll(bed,1,1)+np.roll(bed,-1,1))/4
    bed=mix(bed,avg,weight*.76)
assert not np.any(np.r_[surface[0],surface[-1],surface[:,0],surface[:,-1]])
# No dry land bridge at any station, including between neighbouring columns.
for i in np.flatnonzero((x[0]>=10000)&(x[0]<20800)):
    j=np.argmin(abs(u[:,i]))
    assert np.max(bed[j,i:i+2]-surface[j,i:i+2]) < -0.5, (x[0,i],z[j,0])
# Two narrow necks drain the old trapped bays. Use the same diagonal as
# the game mesh for the final connected-component check.
for cx,cz,rx,rz,angle in [(9900,-4558,293,62,-.51),(18300,-8088,173,84,-.92)]:
    sill=ellipse(cx,cz,rx,rz,angle)+grain*7
    cut=(1264 if cx<11000 else 0)+np.maximum(-8,sill*.33)
    bed=mix(bed,union(bed,cut,5),fade(148,24,sill)*fade(570,245,np.hypot(x-cx,z-cz)))
wet=bed<=surface+0.13
q=[(int((-7936+11008)/16),int((8928-6400)/16))]
wet[q[0]]=False
for j,i in q:
    for dj,di in ((-1,0),(1,0),(0,1),(0,-1),(1,-1),(-1,1)):
        a,b=j+dj,i+di
        if 0<=a<wet.shape[0] and 0<=b<wet.shape[1] and wet[a,b]:
            wet[a,b]=False
            q.append((a,b))
assert wet.sum()<48, 'Disconnected lake or estuary'
bed[wet]=surface[wet]+1.45
out=np.stack([np.rint((bed+512)*8),np.rint(surface*8)],axis=2)
assert np.isfinite(out).all() and out.min()>=0 and out.max()<65536
out.astype('<u2').tofile('fixtures/world/eastern-river.bin')
print('stage',out[:,:,1].max()/8,'west edge',np.max(surface[:,0]),'boundary',max(surface[-1].max(),surface[0].max()))
print('max steps',*[np.abs(np.diff(bed,axis=i)).max() for i in range(2)])
for i in range(0,x.shape[1],16):
    if x[0,i]<10000:continue
    j=np.argmin(abs(u[:,i]))
    wet=bed[:,i]<=surface[:,i]
    pts=np.where(~wet)[0]
    a=max(pts[pts<j],default=0);b=min(pts[pts>j],default=len(wet))
    print(int(x[0,i]),int(center[0,i]),int(level[0,i]),int(bed[j,i]-surface[j,i]),(b-a-1)*16)

