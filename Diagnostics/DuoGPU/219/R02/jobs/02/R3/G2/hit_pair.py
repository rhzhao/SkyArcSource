"""Extra per-pose diagnostic only, downstream of G1/M5 receipt, CRC and source checks.
No RGB proxy, no variant inference from quality, and no data from an older arm.
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import re
import struct

KEYS = ('A-E', 'A-C', 'G-E', 'G-C')
EFFECTS = {'main', 'shadow', 'mirror', 'as', 'hit', 'geometry', 'materials', 'lights'}
PIXEL = struct.Struct('<II')
PLANES = '0d60f2a8e4e3d47e698d778be1fe552c133e5c49c116b7b3168454dbd926679a'


def manifest():
    blob = Path(__file__).with_name('gc3.json').read_bytes()
    if sha256(blob).hexdigest() != PLANES:
        raise ValueError('GC3 plane registry drift')
    return json.loads(blob)


def verify_pose(p):
    required = {'width','height','camera','snapshot','published','library','town',
                'period','serial','package','quality','resources','weather','shot',
                'trace','selection','build','inputs_sha256','city_triangles','terrain_triangles'}
    if not required <= set(p) or any(p[k] in (None, '', [], {}) for k in required):
        raise ValueError('missing trusted pose data')
    pub = p['published']
    if (not EFFECTS <= set(pub) or any(t != p['snapshot'] for t in pub.values())
            or not p['snapshot'] or not p['trace'] or not re.fullmatch('[0-9a-f]{64}',p['inputs_sha256'])):
        raise ValueError('incomplete or stale publication')
    for key in ('width','height','serial','library','town','quality','build','city_triangles','terrain_triangles'):
        if type(p[key]) is not int or p[key]<=0:
            raise ValueError('invalid '+key)
    if max(p['city_triangles'],p['terrain_triangles']) > 1<<24 or p['build']<220:
        raise ValueError('invalid AS size or package build')
    s = p['selection']
    if len(s)!=4 or not all(type(x) is bool for x in s):
        raise ValueError('missing actual selection')
    day, clear, night, mixed = s
    period = p['period']
    lib = 4 if night else 3 if clear else 2 if day else 1
    if (p['quality'] not in (1,2) or type(period) is not int or period not in range(4)
            or (day and period not in (0,1))
            or (clear and not (day and period==1 and p['weather']==0))
            or ((night or mixed) and period!=3) or (night and mixed)
            or p['library']!=lib or p['town']!=(5 if mixed else lib)):
        raise ValueError('route does not match actual frame and town selectors')


def compare(planes, records, expected, *, allow_empty_night=False):
    if set(planes)!=set(KEYS) or set(records)!=set(KEYS):
        raise ValueError('need A and GC3 identity and material planes')
    verify_pose(expected)
    hashes = manifest()
    runs = set()
    for k in KEYS:
        r = records[k]
        if (r.get('pose')!=expected or r.get('plane')!=k or r.get('variant')!='GC3'
                or r.get('library_sha256')!=hashes[k][str(expected['library'])]
                or r.get('town_sha256')!=hashes[k][str(expected['town'])]
                or len(planes[k])!=expected['width']*expected['height']*8
                or r.get('payload_sha')!=sha256(planes[k]).hexdigest()
                or not re.fullmatch('[A-Za-z0-9-]{1,48}',r.get('run',''))):
            raise ValueError('wrong source, pose, run or payload in '+k)
        runs.add(r['run'])
    if len(runs)!=4:
        raise ValueError('reused capture')
    counts = Counter()
    for pos,(ae,ac,ge,gc) in enumerate(zip(*(PIXEL.iter_unpack(planes[k]) for k in KEYS))):
        if ae!=ge or ac!=gc:
            raise ValueError(f'pixel {pos}: differing winner, ID, distance or material')
        e,d = ae
        c,m = ac
        kind = (e>>24)&15
        prim = e&0xffffff
        if e>>28!=14 or c>>28!=12 or e^c!=0x20000000 or kind>=7:
            raise ValueError(f'pixel {pos}: invalid or mispaired E/C')
        v,tag = struct.unpack('<ff',PIXEL.pack(d,m))
        if kind<2:
            if prim or d or m:
                raise ValueError(f'pixel {pos}: dirty no-ray or miss')
        elif not 0<v<=12600:
            raise ValueError(f'pixel {pos}: invalid winner distance')
        elif kind==6:
            if prim>=expected['terrain_triangles'] or v<6 or tag not in (1.,2.,3.):
                raise ValueError(f'pixel {pos}: invalid terrain branch')
        elif (not 65536<=tag<1<<24 or not tag.is_integer()
                or (kind<5 and int(tag)>>16!=2)
                or (kind==5 and (prim>=expected['city_triangles'] or v>=1100))):
            raise ValueError(f'pixel {pos}: invalid city or aircraft hit')
        counts[kind]+=1
    if not any(k>=2 for k in counts) and not (allow_empty_night and expected['period']==3):
        raise ValueError('no winning glass samples')
    return dict(counts)
