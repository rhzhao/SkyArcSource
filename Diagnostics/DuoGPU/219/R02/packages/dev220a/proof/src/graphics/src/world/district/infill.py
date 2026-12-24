"""Compile the paired survey + Blender assignments after studio_kit.py.
Run from SkyArcEngine root. Only the compact assignment table ships.
"""
from pathlib import Path
import collections, json, math, runpy, struct, zlib

assets = Path('graphics/assets')
poses = json.loads(Path('.local/catalog/era-poses.json').read_text())
groups = json.loads((assets/'facades.json').read_text())['groups']
encode = runpy.run_path('graphics/tools/eras.py')['encode']
data = zlib.decompress((assets/'district-runtime.bin').read_bytes())
_, _, _, n, pv, pi = struct.unpack_from('<6I', data)
off = 24 + 28*pv + pi*4
ids = collections.defaultdict(list)
def normalized(record):
    return struct.pack('<12f4B', *(x or 0 for x in struct.unpack('<12f4B', record)))

for b in range(n):
    v, i, c = struct.unpack_from('<3I', data, off)
    off += 12 + v*12 + 4*i
    for j in range(c):
        ids[b, normalized(data[off:off+52])].append((b << 20) + j)
        off += 52

# Survey coordinates, metres. The 14 pocket squares already existed in 119.
old = {2: {1,10,65,26,29,50,51,59,72,74}, 6:{2,6,15,16}}
old = {(f'tower-{k}', j) for k, items in old.items() for j in items}
lots, facades, residential = {}, {}, []
index = 0
for k, rows in groups.items():
    if k.startswith('house-'):
        continue
    for j, _, _, glass, hero in rows:
        if k.startswith('tower-'):
            assert not hero
            parts = poses[k][j]
            x, _, z = parts[0][10:13]
            assert parts[0][16] == 7
            lots[k,j] = (x,z)
            facades[k,j] = (index,glass)
        if k.startswith(('gable-', 'bay-', 'strand-', 'hut-')):
            assert not hero
            residential.append(index)
        index += 1
assert index == struct.unpack_from('<I',(assets/'facades-runtime.bin').read_bytes(),16)[0]
assert old <= lots.keys()
def score(key, salt):
    return zlib.crc32(f'{salt}:{key[0]}:{key[1]}'.encode()), key

# Stratified sampling by bearing prevents clearing just one side of town.
def thin(ring, num):
    ordered = sorted(ring, key=lambda t: math.atan2(lots[t][1]+3100, lots[t][0]-2250))
    chosen = set()
    for i in range(12):
        a,b = [j*len(ring)//12 for j in (i,i+1)]
        count = math.ceil(b*num/5)-math.ceil(a*num/5)
        eligible = [key for key in ordered[a:b] if not any(m[16]==15 for m in poses[key[0]][key[1]])]
        chosen.update(sorted(eligible,key=lambda t:score(t,'parks'))[:count])
    assert len(chosen) == math.ceil(len(ring)*num/5)
    print(len(ring), 'minus', len(chosen), 'remaining',len(ring)-len(chosen))
    return chosen
active = lots.keys() - old
inner = {k for k in active if math.hypot(lots[k][0]-2250,lots[k][1]+3100)<=700}
outer = active - inner
retired = old | thin(inner,1) | thin(outer,3)
live = lots.keys() - retired
# Build 121. Group the civic gardens within the oval bounded by the
# gateway, observatory and northern boulevard. Keep the original street mesh.
def in_park(key):
    x,z = lots[key]
    return math.hypot((x-2390)/205,(z+3220)/145)<1

import random
park = {key for key in lots if in_park(key)}
assert park <= inner | old
eligible = {key for key in live if not any(m[16]==15 for m in poses[key[0]][key[1]])}
assert park - retired <= eligible
additional = park - retired
additional.update(random.Random(121).sample(sorted(eligible-park),round(len(live)/5)-len(additional)))
print('Park, newly converted, other removals:',len(park),len(park & additional),len(additional - park))
base = sorted(live)
retired.update(additional)
live -= additional
# Keep the original low-reflection assignments for every surviving building.
matte = set(random.Random(120).sample(base, round(len(base)/5))) & live
assert not matte & retired and len(live)==265
print('Live, low reflection:',len(live),len(matte))

# Station 71. Preserve the divided boulevards around the commons.
commons = {('tower-'+str(k),j) for k,j in [(0,9),(0,22),(0,23),(0,24),(0,46),(1,11),(1,12),(1,60),(10,11),(3,6),(3,14),(3,34),(3,60),(4,17),(6,30),(6,31),(7,18),(8,5)]}
works = {('tower-6',3),('tower-7',0),('tower-2',16)}
cleared = commons | works
assert len(cleared & live)==4 and not cleared & matte
retired.update(cleared)
live-=cleared
park-=cleared
shops={('strand-'+str(k),j) for k,j in [(7,55),(7,56),(7,68),(7,69),(7,70),(7,79),(0,86),(2,75),(4,113),(6,86),(6,114),(6,115),(6,116),(6,117),(6,118)]}
veneer=[]
idx=0
for k,rows in groups.items():
    if k.startswith('house-'):continue
    for j,_,_,glass,hero in rows:
        if (k,j) in shops:
            assert not hero
            veneer.append(idx)
        idx+=1
assert len(veneer)==len(shops)
residential=[i for i in residential if i not in veneer]
# Match independent roof meshes to their original shell. Match lights by
# the exact exported position and phase, never by a nearest-neighbour guess.
city = json.loads(Path('.local/catalog/city.json').read_text())
rooftop = runpy.run_path('graphics/tools/city_fronts.py')['rooftop']
revised = json.loads((assets/'eras.json').read_text())['parcels']
lights = {a:i for i,a in enumerate(struct.iter_unpack('<4f',(assets/'obstruction.bin').read_bytes()))}
offices = list(struct.iter_unpack('<7f',(assets/'civic_towers.bin').read_bytes()))
frames = { (round(x,2),round(z,2)):i for i,(x,y,z,*_) in enumerate(offices) }
found, hidden, dark, wall, garden, removed = set(), [], [], [], [], []
soft, soft_frames, greens = [], [], []
for key, (x,z) in lots.items():
    k,j = key
    parts = poses[k][j]
    for i,m in enumerate(parts):
        if key in retired or 1<=m[16]<=5:
            batch, block = encode(m)
            pos, = ids[batch,normalized(block)]
            if key in retired:
                (removed if i or key in cleared else garden).append(pos)
                if not i and key in park: greens.append(pos)
            else:
                wall.append(pos)
                if key in matte: soft.append(pos)
        if m[16] in (1,4) and m[5]>55 and abs(m[11]-m[5]/2-28.54)<.01:
            idx=frames.get((round(m[10],2),round(m[12],2)))
            if idx is not None:
                found.add(idx)
                if key in retired: hidden.append(idx)
                if key in matte: soft_frames.append(idx)
    kind = 'era' if f'{k}.{j}' in revised else k
    for lamp in rooftop(kind,parts,city['shapes'],zlib.crc32(f'{k}{j}'.encode())):
        loc=struct.unpack('<4f',struct.pack('<4f',*lamp))
        idx=lights[loc]
        if key in retired: dark.append(idx)
assert len(found)==len(offices), (found,len(offices))
print('Office frames, lights removed',len(hidden),len(dark))
# Retire the exact street triangles (including kerbs) rather than
# masking a rectangle that would also clip the bordering avenues.
import numpy as np
from scipy.spatial import cKDTree
pts=np.frombuffer(data,'<f4',7*pv,24).reshape(-1,7)
tris=np.frombuffer(data,'<u4',pi,24+28*pv).reshape(-1,3)
centers=pts[tris,:3].mean(axis=1)
grid=cKDTree(centers)
cut=set()
for kind,j,mode in [('street-0',8,26),('street-1',9,17),('street-0',83,113),('street-0',91,114),('street-0',123,134)]:
    shape=city['groups'][kind][j][2][0][0]
    v,t,_=city['shapes'][shape]
    mid=np.asarray(v).reshape(-1,3)[np.asarray(t).reshape(-1,3)].mean(1)
    if mode==26:mid=mid[mid[:,2]>-3443]
    if mode==17:mid=mid[mid[:,0]>2279]
    dist,ix=grid.query(mid)
    assert dist.max()<.005
    cut.update(map(int,ix))
print('removed road triangles',len(cut))
for k,j in sorted(shops):
    for part in city['groups'][k][j][4]:
        batch,block=encode(part)
        pos,=ids[batch,normalized(block)]
        removed.append(pos)
for k,rows in city['groups'].items():
    if not k.startswith('road-'):continue
    for x,z,_,name,parts in rows:
        in_red=(2284<x<2624 and -3445<z<min(-3110,-3230+(x-2280)*.51))
        in_green=(2257<x<2487 and -3076<z<-3040)
        if in_red or in_green:
            for part in parts:
                batch,block=encode(part)
                removed.extend(ids[batch,normalized(block)])
removed=sorted(set(removed))
print('park details',len(park),len(garden),len(veneer))
out = ['// Generated by infill.py. Positions in district-runtime and facades-runtime.']
for name,a in [('CUT',sorted(cut)),('SHOP_FRONTS',veneer),('FOUNDATIONS',garden),('GREENS',greens),('RETIRED',removed),('PARKS',[facades[t][0] for t in retired]),
               ('MATTE',[facades[t][0] for t in matte]),('WALLS',wall),('SOFT_WALLS',soft),
               ('ORDINARY',residential+[facades[t][0] for t in live]),
               ('FRAMES',hidden),('SOFT_FRAMES',soft_frames),('LIGHTS',dark)]:
    assert len(a)==len(set(a)),name
    out.append('pub(in crate::world) const '+name+': &[u32] = &'+str(sorted(a))+';')
print('Retired and matte panes',*[sum(facades[t][1] for t in a) for a in (retired,matte)])
target=Path(__file__).with_name('infill.rs')
target.write_text('\n'.join(out)+'\n')
import subprocess
subprocess.run(['rustfmt',str(target)],check=True)
if __name__=='__main__':
    import csv,sys
    if len(sys.argv)>1:
        with open(sys.argv[1],'w') as f:
            rows=csv.writer(f)
            rows.writerow(['type','index','x','z','ring','status','panes'])
            for key in sorted(lots):
                rows.writerow([*key,*lots[key],'inner' if key in inner else 'outer' if key in outer else 'existing park',
                               'construction' if key in works else 'central park' if key in commons|park else 'park' if key in retired else 'matte' if key in matte else 'retained',facades[key][1]])
