"""Static Atlas 127 paving census, no scene or device work. Run with python3 -B."""
from pathlib import Path
from collections import Counter
import re, hashlib, struct

D = Path(__file__).resolve().parents[2]
G = D / 'frozen/graphics'
manifest = {p.lstrip('./'):h for h,p in (l.split(maxsplit=1) for l in (D/'frozen.sha256').read_text().splitlines())}
def read(rel):
    data = (G / rel).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    assert digest == manifest['graphics/'+rel], rel
    print(rel, digest)
    return data
def f32(x):
    return struct.unpack('f',struct.pack('f',x))[0]
def center(n,j):
    return f32(n+f32((j+.5)*64/6))

assert b'map_settlements(true, bake, Some(127))' in read('src/apple/scene.rs')
assert b'super::kovik::replace_paving' in read('src/world/reflection.rs')
assert b'mask == 127 && (zone != 0 || at_bridge)' in read('src/world/kovik.rs')
rows = read('src/world/district/studio06.rs').decode().split('const PAVING:',1)[1].split('];',1)[0]
bits = {}
for i, lo, hi in re.findall(r'\((\d+),\s*(\d+),\s*(\d+)\)', rows):
    i,lo,hi = map(int,(i,lo,hi))
    assert 0 <= i < 128**2 and 0 <= lo < 1<<18 and 0 <= hi < 1<<18
    bits[i] = lo | (hi<<18)
assert bits
soil = read('assets/atlas148/soil.bin')
zones = read('assets/atlas152/zones.bin')
assert len(zones) == len(soil)*8 == 1280*1280
counts, examples, live, hit_cells = Counter(), {}, [], set()
for i,mask in bits.items():
    x,z = (i%128)*64-2048,(i//128)*64-7168
    for j in range(36):
        if not mask & (1<<j):
            continue
        counts['studio06_set'] += 1
        u,v = center(x,j%6),center(z,j//6)
        # Round-trip SubCell index exactly as city_floor does, using f32 centers.
        gx,gz=f32(f32(u+2048.)/64.),f32(f32(v+7168.)/64.)
        assert int(gx)+128*int(gz)==i
        assert int(f32((gx%1)*6))+6*int(f32((gz%1)*6))==j
        reason = 'kept'
        if -512<=x<4608 and -5632<=z< -512:
            slot = ((int(v//1)+5632)//4)*1280 + (int(u//1)+512)//4
            assert 0<=slot<len(zones)
            if zones[slot] & 127:
                reason='cleared_by_zone'
            elif soil[slot//8] & (1<<(slot%8)):
                reason='cleared_by_grass'
            elif 1728<=u<1840 and -2648<=v< -2372:
                reason='cleared_by_bridge'
        counts[reason]+=1
        if 512<=u<=4550 and -5600<=v<= -510:
            counts[reason+'_in_rect'] += 1
            examples.setdefault(reason,(i,j,u,v))
            if reason=='kept':
                hit_cells.add(i)
                live.append((i,j,u,v))
assert counts['studio06_set']==sum(counts[k] for k in ['kept','cleared_by_zone','cleared_by_grass','cleared_by_bridge'])
print('nonempty_cells_in_rect',len(hit_cells))
print('set_subcell_counts',sorted(counts.items()))
print('example_center_(cell,bit,x,z)',examples)
print('12 nearest kept centers to (2170,-2410)',sorted(live,key=lambda t:(t[2]-2170)**2+(t[3]+2410)**2)[:12])
print('World-cell center census only. No y, camera, depth, screen, or timing data.')
