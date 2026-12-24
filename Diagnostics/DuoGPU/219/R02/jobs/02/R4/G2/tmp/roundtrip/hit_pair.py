"""Extra per-pose diagnostic only, downstream of G1/M5 receipt, CRC and source checks.
No RGB proxy, no variant inference from quality, and no data from an older arm.
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import math
import re
import struct

KEYS = ('A-E', 'A-C', 'G-E', 'G-C')
EFFECTS = {'main', 'shadow', 'mirror', 'as', 'hit', 'geometry', 'materials', 'lights'}
SIZES = {1: (1536, 1081), 2: (2853, 2007)}
PIXEL = struct.Struct('<II')
PLANES = '0d60f2a8e4e3d47e698d778be1fe552c133e5c49c116b7b3168454dbd926679a'


def manifest():
    blob = Path(__file__).with_name('gc3.json').read_bytes()
    if sha256(blob).hexdigest() != PLANES:
        raise ValueError('GC3 plane registry drift')
    return json.loads(blob)


def night_library(libs):
    """Normalize the two independently sealed lab.libs loaded states."""
    try:
        full, town = (libs[k]['loaded'] for k in ('nocturnal', 'night'))
    except (KeyError, TypeError) as exc:
        raise ValueError('missing night loads') from exc
    if type(full) is not bool or type(town) is not bool or full == town:
        raise ValueError('ambiguous night loads')
    return 4 if full else 5


def verify_pose(p):
    sizes = ('city_triangles', 'terrain_triangles', 'vehicle_triangles')
    positive = ('width', 'height', 'serial', 'library', 'town', 'quality', 'build',
                'shot', 'loaded_night', *sizes)
    required = {'camera', 'snapshot', 'published', 'period', 'package', 'resources',
                'weather', 'nora', 'trace', 'selection', 'inputs_sha256', *positive}
    if type(p) is not dict or not required <= p.keys():
        raise ValueError('missing trusted pose data')
    for key in positive:
        if type(p[key]) is not int or p[key] <= 0:
            raise ValueError('invalid '+key)
    if max(p[k] for k in sizes) > 1 << 24 or p['build'] < 221:
        raise ValueError('invalid AS size or package build')
    if SIZES.get(p['quality']) != (p['width'], p['height']):
        raise ValueError('wrong quality or dimensions')
    camera = p['camera']
    if (type(camera) is not list or len(camera) != 3
            or any(type(x) not in (float, int) or not -math.inf < x < math.inf for x in camera)):
        raise ValueError('missing finite camera coordinates')
    pub = p['published']
    if (type(pub) is not dict or not EFFECTS <= pub.keys()
            or any(type(t) is not type(p['snapshot']) or t != p['snapshot'] for t in pub.values())
            or any(not ((type(p[k]) is str and p[k].strip()) or (type(p[k]) is int and p[k] > 0))
                   for k in ('snapshot','trace','package','resources'))
            or type(p['inputs_sha256']) is not str
            or not re.fullmatch('[0-9a-f]{64}', p['inputs_sha256'])):
        raise ValueError('incomplete or stale publication')
    period, shot = p['period'], p['shot']
    if (type(period) is not int or period not in range(4) or type(p['nora']) is not bool
            or type(p['weather']) is not int or p['weather'] != 0
            or (p['nora'] and (period > 1 or shot > 5))
            or (not p['nora'] and (shot > 56 or (shot-1)//14 != period))):
        raise ValueError('wrong capture mode, shot, weather or period')
    s = p['selection']
    if type(s) is not list or len(s) != 4 or not all(type(x) is bool for x in s):
        raise ValueError('missing actual selection')
    day, clear, night, mixed = s
    lib = 4 if night else 3 if clear else 2 if day else 1
    if (p['loaded_night'] not in (4, 5)
            or (night and p['loaded_night'] != 4) or (mixed and p['loaded_night'] != 5)
            or (day and period not in (0,1))
            or (clear and not (day and period==1 and p['weather']==0))
            or ((night or mixed) and period!=3) or (night and mixed)
            or p['library']!=lib or p['town']!=(5 if mixed else lib)):
        raise ValueError('route does not match actual frame and town selectors')


def compare(planes, records, expected, *, allow_empty_night=False):
    if type(allow_empty_night) is not bool:
        raise ValueError('explicit boolean night policy required')
    if (not isinstance(planes, dict) or not isinstance(records, dict)
            or set(planes)!=set(KEYS) or set(records)!=set(KEYS)):
        raise ValueError('need A and GC3 identity and material planes')
    verify_pose(expected)
    hashes = manifest()
    runs = set()
    for k in KEYS:
        r = records[k]
        if not isinstance(r, dict) or type(planes[k]) is not bytes or type(r.get('run')) is not str:
            raise ValueError('invalid capture record, payload or run in '+k)
        verify_pose(r.get('pose'))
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
                or (kind<5 and (int(tag)>>16!=2 or prim>=expected['vehicle_triangles']))
                or (kind==5 and (prim>=expected['city_triangles'] or v>=1100))):
            raise ValueError(f'pixel {pos}: invalid city or aircraft hit')
        counts[kind]+=1
    control = (allow_empty_night and not expected['nora'] and expected['period']==3
               and expected['shot'] in (46,49) and counts[1]==0
               and counts[0]==expected['width']*expected['height'])
    if not any(k>=2 for k in counts) and not control:
        raise ValueError('no winning glass samples')
    return dict(counts)
