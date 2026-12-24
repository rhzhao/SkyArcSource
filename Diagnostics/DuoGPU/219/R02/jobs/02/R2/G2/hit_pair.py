"""Strict extra E/C check for a single glass pose after G1/M5 decoding.
Pass raw little-endian payloads *after* file header, CRC and route checks.
No RGB, D histogram, geometry guesses or tolerances participate.
"""
import struct
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json

KEYS = ('A-E', 'A-C', 'G-E', 'G-C')
EFFECTS = {'main', 'shadow', 'mirror', 'as', 'hit', 'geometry', 'materials', 'lights'}
PIXEL = struct.Struct('<II')


def compare(planes, records, expected):
    if set(planes) != set(KEYS) or set(records) != set(KEYS):
        raise ValueError('need all four A/G ID and material planes')
    required = {'width','height','camera','snapshot','published','lib','period','serial',
                'package','quality','resources','weather','shot','trace'}
    if not required <= set(expected) or any(expected[k] in (None, '', [], {}) for k in required):
        raise ValueError('missing trusted pose data')
    pub = expected['published']
    if (not EFFECTS <= set(pub) or any(token != expected['snapshot'] for token in pub.values())
            or not expected['snapshot'] or not expected['trace']):
        raise ValueError('incomplete or stale publication')
    if expected['width'] <= 0 or expected['height'] <= 0 or expected['serial'] <= 0:
        raise ValueError('bad frame dimensions or serial')
    period, lib = expected['period'], expected['lib']
    if (expected['quality'] not in (1,2) or period not in (0,1,2,3)
            or lib not in {0:(1,2),1:(1,2,3),2:(1,),3:(1,4)}[period]
            or (lib == 3 and expected['weather'] != 0)
            or (expected['quality'] == 2 and lib != 1)):
        raise ValueError('unexpected route')
    blob = Path(__file__).with_name('inputs.json').read_bytes()
    if sha256(blob).hexdigest() != '718051342594568d161511f7adcec22e26746465458429fba546115b6264037c':
        raise ValueError('untrusted diagnostics')
    entry = next(e for e in json.loads(blob)['lib'].values() if e['id']==lib)
    hashes=set()
    for k in KEYS:
        r=records[k]
        if (r.get('pose') != expected or r.get('plane') != k or r.get('sha') != entry[k]['sha']
                or len(planes[k]) != expected['width']*expected['height']*8
                or r.get('payload_sha') != sha256(planes[k]).hexdigest()):
            raise ValueError('wrong source, pose or payload in '+k)
        hashes.add(r['sha'])
    if len(hashes)!=4:
        raise ValueError('not four independent sources')
    counts=Counter()
    for pos,(ae,ac,ge,gc) in enumerate(zip(*(PIXEL.iter_unpack(planes[k]) for k in KEYS))):
        if ae!=ge or ac!=gc:
            raise ValueError(f'pixel {pos}: ID, winner, t or material mismatch {ae,ac} vs {ge,gc}')
        e,d=ae
        c,m=ac
        kind=(e>>24)&7
        if e>>27!=0x1c or c>>27!=0x18 or e^c!=0x20000000 or kind==7:
            raise ValueError(f'pixel {pos}: invalid or mispaired E/C')
        if kind < 2:
            if e&0xffffff or d or m:
                raise ValueError(f'pixel {pos}: dirty no-ray or miss')
        elif not 0 < d < 0x7f800000 or not 0 <= m < 0x4b800000:
            raise ValueError(f'pixel {pos}: invalid distance or tag')
        elif kind==6 and m not in (0x3f800000,0x40000000,0x40400000):
            raise ValueError(f'pixel {pos}: invalid terrain branch')
        elif kind==5 and m<0x3f000000:
            raise ValueError(f'pixel {pos}: rejected city material cannot win')
        counts[kind]+=1
    return dict(counts)
