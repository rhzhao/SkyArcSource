"""Minimal decoded-record negative controls, not a capture or production verifier.
Callers must authenticate package, source, binding and readback separately.
"""
from math import isfinite
from struct import pack,unpack
from patch import require

IDENTITY=('package','library','period','quality','view','frame','snapshot','inputs','pixel','ray')
HIT=('issued','kind','primitive','distance_bits','material_bits','weight_bits')
EFFECTS=('main','shadow','mirror','as','hit','materials','lights')


def number(word):
    require(type(word) is int and 0<=word<=0xffffffff,'bad binary32')
    return unpack('<f',pack('<I',word))[0]


def compare(a,b):
    """Same-ray audit. All records count, including zero-weight rays and misses."""
    for record in (a,b):
        if any(k not in record or record[k] is None for k in (*IDENTITY,*HIT,'published')):
            return 'MISSING_EVIDENCE'
        p=record['published']
        if not isinstance(p,dict) or any(k not in p for k in EFFECTS):
            return 'MISSING_EVIDENCE'
        if not record['snapshot'] or any(x!=record['snapshot'] for x in p.values()):
            return 'REJECT_STALE'
        if type(record['issued']) is not bool or record['kind'] not in ('none','miss','city','air0','air1','air2','terrain'):
            return 'REJECT_MALFORMED'
        if record['issued']!=(record['kind']!='none'):
            return 'REJECT_MALFORMED'
        for key in ('distance_bits','material_bits','weight_bits'):
            try:
                if not isfinite(number(record[key])):
                    return 'REJECT_MALFORMED'
            except ValueError:
                return 'REJECT_MALFORMED'
        if record['kind'] in ('none','miss'):
            if any(record[k]!=0 for k in HIT[2:]):
                return 'REJECT_MALFORMED'
        elif (type(record['primitive']) is not int or not 0<=record['primitive']<1<<24
              or not 0<number(record['distance_bits'])<=12600 or not 0<=number(record['weight_bits'])<=1):
            return 'REJECT_MALFORMED'
    if any(a[k]!=b[k] for k in (*IDENTITY,'published')):
        return 'REJECT_UNPAIRED'
    for k in HIT:
        if a[k]!=b[k]:
            return 'REJECT_'+k.upper()
    return 'MATCH_ONLY'


def controls():
    a=dict(package='SYNTHETIC',library=3,period=1,quality=1,view='main',frame=266,
           snapshot='g12',inputs='fixture',pixel=[15,20],ray=0,issued=True,kind='city',
           primitive=2,distance_bits=0x40c00000,material_bits=0x47800000,weight_bits=0,
           rgb=[17,29,43],published={k:'g12' for k in EFFECTS})
    tests=[
        ('identical',{},'MATCH_ONLY'),
        ('same_rgb_different_id',dict(primitive=4),'REJECT_PRIMITIVE'),
        ('same_rgb_different_t',dict(distance_bits=0x40c00001),'REJECT_DISTANCE_BITS'),
        ('same_rgb_different_material',dict(material_bits=0x47800080),'REJECT_MATERIAL_BITS'),
        ('same_rgb_different_kind',dict(kind='air0',material_bits=0x48000000),'REJECT_KIND'),
        ('zero_weight_hit_omitted',dict(issued=False,kind='none',primitive=0,distance_bits=0,material_bits=0),'REJECT_ISSUED'),
        ('missing_weight',dict(weight_bits=None),'MISSING_EVIDENCE'),
        ('main_vs_mirror',dict(view='mirror'),'REJECT_UNPAIRED'),
        ('wrong_pose',dict(frame=267),'REJECT_UNPAIRED'),
        ('old_as',dict(published={**a['published'],'as':'g11'}),'REJECT_STALE'),
        ('old_light',dict(published={**a['published'],'lights':'g11'}),'REJECT_STALE'),
        ('missing_publish',dict(published={}), 'MISSING_EVIDENCE'),
        ('nan_t',dict(distance_bits=0x7fc00000),'REJECT_MALFORMED'),
    ]
    result={}
    for name,delta,expected in tests:
        right={**a,**delta}
        actual=compare(a,right)
        require(actual==expected and compare(right,a)==expected,name)
        result[name]=actual
    return result
