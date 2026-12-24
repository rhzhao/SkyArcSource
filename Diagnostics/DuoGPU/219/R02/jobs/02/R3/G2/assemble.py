"""Regenerate immutable standalone sources in this job, never an app or an arm."""
from difflib import unified_diff
from pathlib import Path
from hashlib import sha256
import patch


def delta(a, b, old, new):
    return ''.join(unified_diff(a.splitlines(True),b.splitlines(True),old,new,n=2))


def programs():
    root = patch.BASE/'baseline/A1'
    pairs = set()
    for name in ('hardware','daylight','clear_dusk','nocturnal','night'):
        base = (root/(name+'.metal')).read_bytes().decode()
        for src in (base,patch.glass_source(base)):
            pairs.add((patch.replay_source(src,'off'),patch.replay_source(src,'on')))
    if len(pairs)!=1:
        raise ValueError('replay programs differ across A/GC3 or libraries')
    a,b = pairs.pop()
    return {'full/A.metal':a,'full/G-B.metal':b,
            'replay.diff':delta(a,b,'full/A.metal','full/G-B.metal')}


if __name__ == '__main__':
    for name,src in programs().items():
        path = Path(__file__).resolve().parent/name
        path.parent.mkdir(exist_ok=True)
        if path.exists():
            if path.read_bytes()!=src.encode():
                raise ValueError('unexpected existing output '+name)
        else:
            with path.open('xb') as out:
                out.write(src.encode())
        print(name,sha256(src.encode()).hexdigest())
