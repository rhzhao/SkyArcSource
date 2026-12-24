"""Offline preflight. The caller still owns the atomic publication barrier."""
from hashlib import sha256
import json
from pathlib import Path
from typing import NamedTuple

NAMES = ('hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night')
FIXED = ('apple','post')
A1 = '03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513'


class HoldPrevious(ValueError):
    """No same-generation fallback. Do not start encoding."""


class Selection(NamedTuple):
    branch: str
    reason: str
    primary_libraries: tuple  # immutable (filename, bytes), safe for normal lookups
    dedicated_libraries: tuple = ()  # only air_fs, with explicit function constants
    required_constants: tuple = ()  # (library stem, UInt at index 0)


class Snapshot(NamedTuple):
    generation: int
    platform: str
    hardware: bool
    camera: int
    quad: bool
    map_or_preview: bool


def digest(data):
    return sha256(data).hexdigest()


def _verify(blobs, hashes, stems):
    names = {n+'.metal' for n in stems}
    if set(blobs)!=names or set(hashes)!=names:
        raise ValueError('incomplete or mixed group')
    checked = {}
    for k in sorted(names):
        data = bytes(blobs[k])
        if digest(data)!=hashes[k]:
            raise ValueError('wrong library: '+k)
        checked[k]=data
    return checked


def _subset(checked, stems):
    return tuple((n+'.metal',checked[n+'.metal']) for n in sorted(stems))


def select(baseline, lock_digest, branch, candidates, *, generation, frame,
           ready, a1_generation, a1_ready):
    """Use one verified, immutable snapshot. A1 readiness is independent of
    candidate readiness. Each receipt is scoped to the corresponding approved
    generation and byte hashes. The caller supplies only reflected, ready PSOs.
    A failed A1 must never become the fallback for a failed candidate.
    """
    try:
        if (type(frame.generation) is not int or frame.generation<0 or
                type(a1_generation) is not int or a1_generation!=frame.generation):
            raise ValueError('stale A1')
        active={'macos':NAMES[:3], 'ios':NAMES, 'test':NAMES}[frame.platform] if frame.hardware else ()
        if frame.platform not in ('macos','ios','test'):
            raise ValueError('unknown platform')
        required=active+FIXED
        if set(a1_ready)!=set(required):
            raise ValueError('incomplete A1')
        base=Path(baseline)
        manifest=(base/'A1.sha256').read_bytes()
        if digest(manifest)!=A1:
            raise ValueError('A1 manifest drift')
        hashes={name:h for h,name in (x.split('  ',1) for x in manifest.decode().splitlines())}
        originals=_verify({k:(base/'A1'/k).read_bytes() for k in hashes},hashes,NAMES+FIXED)
        primary=_subset(originals,required)
    except (OSError, KeyError, TypeError, ValueError) as e:
        raise HoldPrevious(str(e)) from e
    if branch=='off' or not frame.hardware:
        return Selection('A','off' if branch=='off' else 'RT disabled',primary)
    try:
        if type(generation) is not int or generation!=frame.generation:
            raise ValueError('stale candidate')
        if type(branch) is not str:
            raise ValueError('invalid branch')
        if branch.startswith('lifetime/') and (frame.camera!=7 or frame.quad or frame.map_or_preview):
            raise ValueError('cockpit only')
        root=Path(__file__).resolve().parent
        raw=(root/'groups.json').read_bytes()
        if digest(raw)!=lock_digest:
            raise ValueError('release manifest drift')
        target=json.loads(raw)[branch]
        for path, expected in target['sources'].items():
            if digest((root/path).read_bytes())!=expected:
                raise ValueError('source drift: '+path)
        # night_town always uses A1. Only consume this platform's flying libraries.
        dedicated=tuple(n for n in active if n!='night')
        if set(candidates)-{n+'.metal' for n in NAMES}:
            raise ValueError('unknown file')
        required_files={n+'.metal' for n in dedicated}
        checked=_verify({k:candidates[k] for k in required_files},
                        {k:target['libraries'][k] for k in required_files},dedicated)
        if branch.startswith('profile/'):
            values=(0,) if branch=='profile/split' else (1,2,3)
            keys=tuple((n,i) for n in dedicated for i in values)
            # Reject bool/float masquerading as UInt, including True == 1.
            supplied=tuple(ready)
            if (any(type(k) is not tuple or len(k)!=2 or type(k[1]) is not int for k in supplied)
                    or set(supplied)!=set(keys)):
                raise ValueError('missing or wrong air_fs specialization')
            return Selection(branch,'complete',primary,_subset(checked,dedicated),keys)
        if set(ready)!=set(dedicated):
            raise ValueError('not all pipelines ready')
        return Selection(branch,'complete',_subset({**originals,**checked},required))
    except (OSError, KeyError, TypeError, ValueError) as e:
        return Selection('A',str(e),primary)
