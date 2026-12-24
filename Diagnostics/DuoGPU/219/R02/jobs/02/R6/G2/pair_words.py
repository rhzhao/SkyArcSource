"""Offline handoff fixture only. Exact value.._inspect excerpt of the
R5 G1 pair.py text after G1-pair.diff. Four planes cannot check D events.
No imports from the renderer, G1 host or any live diagnostic path.
"""
import struct


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def value(bits):
    return struct.unpack('<f',struct.pack('<I',bits))[0]


def bounds(limits):
    check(type(limits) in (tuple,list) and len(limits)==3 and
          all(type(n) is int and 0<n<=1<<24 for n in limits),'missing or invalid AS limits')


def inspect(words,limits):
    bounds(limits)
    return _inspect(words,limits)


def _inspect(words,limits):
    """Use raw words, preserving every integer bit and both FP32 encodings."""
    (ae,d),(ge,gd),(ac,m),(gc,gm)=words
    if ae>>28!=14 or ge>>28!=14 or ac>>28!=12 or gc>>28!=12:
        raise ValueError('wrong payload cookie')
    if ae!=ge or ac!=gc or ae^ac!=0x20000000:
        raise ValueError('receiver, winner or primitive mismatch')
    if gd!=d or gm!=m:
        raise ValueError('distance or material bits differ')
    kind=(ae>>24)&15
    if kind>=7:
        raise ValueError('overflow, non-glass or invalid winner')
    if kind<=1:
        if ae&0xffffff or d or m:
            raise ValueError('dirty no-ray/miss')
    else:
        v,tag=value(d),value(m)
        primitive=ae&0xffffff
        if not 0<v<=12600:
            raise ValueError('invalid winner distance')
        if kind==6:
            if primitive>=limits[1] or v<6 or tag not in (1.,2.,3.):
                raise ValueError('terrain ID, distance or branch out of range')
        else:
            if not (65536<=tag<2**24 and tag.is_integer()):
                raise ValueError('invalid packed surface')
            # Positive finite FP32 words. 0.11f rounds below binary64 0.11.
            if kind==5 and d < 0x3de147ae:
                raise ValueError('city distance below FP32 bias')
            if kind<5 and d < 0x3d0f5c29:
                raise ValueError('aircraft distance below FP32 bias')
            if kind==5 and (primitive>=limits[0] or v>=1100):
                raise ValueError('city ID or reach out of range')
            if kind<5 and (int(tag)>>16!=2 or primitive>=limits[2]):
                raise ValueError('invalid aircraft primitive or finish')
    return kind
