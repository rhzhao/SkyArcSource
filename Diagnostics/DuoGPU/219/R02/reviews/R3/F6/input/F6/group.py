"""Offline, fail-closed preflight for one complete F6 set. No file writes."""
from hashlib import sha256
import json
from pathlib import Path
from typing import NamedTuple

NAMES = ('hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night')
A1 = '03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513'


class Selection(NamedTuple):
    branch: str
    reason: str
    libraries: tuple  # immutable (filename, bytes) pairs


def digest(data):
    return sha256(data).hexdigest()


def _verify(blobs, hashes):
    names = {n+'.metal' for n in NAMES}
    if set(blobs)!=names or set(hashes)!=names:
        raise ValueError('incomplete or mixed group')
    ready = []
    for k in sorted(names):
        data = bytes(blobs[k])
        if digest(data)!=hashes[k]:
            raise ValueError('wrong library: '+k)
        ready.append((k,data))
    return tuple(ready)


def select(baseline, lock_digest, branch, candidates, *, generation, current, ready):
    """C03 must also guard generation at publication. Neither mode compiles PSOs.

    ready is the complete set of successful PSO/reflection checks including the
    requested function constants. Pass an empty set on any failure. 'current'
    comes from the immutable frame snapshot, never the async task.
    """
    base=Path(baseline)
    manifest=(base/'A1.sha256').read_bytes()
    if digest(manifest)!=A1:
        raise ValueError('A1 manifest drift: hold previous complete frame')
    hashes={name:h for h,name in (x.split('  ',1) for x in manifest.decode().splitlines())}
    originals={n+'.metal':(base/'A1'/(n+'.metal')).read_bytes() for n in NAMES}
    original=_verify(originals,{k:hashes[k] for k in originals})
    if branch=='off':
        return Selection('A','off',original)
    try:
        root=Path(__file__).resolve().parent
        raw=(root/'groups.json').read_bytes()
        if digest(raw)!=lock_digest:
            raise ValueError('release manifest drift')
        target=json.loads(raw)[branch]
        if generation!=current:
            raise ValueError('stale candidate')
        if set(ready)!=set(NAMES):
            raise ValueError('not all pipelines ready')
        for path, expected in target['sources'].items():
            if digest((root/path).read_bytes())!=expected:
                raise ValueError('source drift: '+path)
        return Selection(branch,'complete',_verify(candidates,target['libraries']))
    except (OSError, KeyError, TypeError, ValueError) as e:
        return Selection('A',str(e),original)
