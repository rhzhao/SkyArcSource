"""Optional intake only. Read published outputs as bytes, never execute other jobs."""
from hashlib import sha256
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent
G3 = ROOT.parent / 'G3'
BASE = ROOT.parents[3] / 'baseline/A1'
NAMES = ('hardware','daylight','clear_dusk','nocturnal','night')
PATCH = 'a8d0bdc563be49d842976eba214eb89d2ebdbc89d834718cb3a935012917f9c2'


def check(file, expected):
    raw = file.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError('upstream drift: '+str(file))
    return raw.decode()


def save(file, raw):
    out = ROOT / file
    if out.exists():
        if out.read_bytes() != raw:
            raise ValueError('frozen G2 file already exists with different bytes')
    else:
        with out.open('xb') as f:
            f.write(raw)
    print(file, sha256(raw).hexdigest())


def production():
    check(G3/'patch.py', PATCH)
    manifest = json.loads(check(G3/'gc3_production.json','6051415c853f9450020ff33f1b0b50eeff86a43e77433033720fccdd48c1f9b6'))
    if manifest['patch'] != PATCH:
        raise ValueError('unexpected author')
    m = manifest['production']
    data = dict(patch=PATCH, targets={}, insert={})
    for i, name in enumerate(NAMES, 1):
        key = str(i)
        a = check(BASE/(name+'.metal'), m['A'][key])
        b = check(G3/'full/GC3'/(name+'.metal'), m['GC3'][key])
        lines = [v for v in a.splitlines(True) if 'Bounce _e41 = scene_ray(o_3,' in v]
        if len(lines) != 1:
            raise ValueError('ambiguous glass call')
        pre, post = a.split(lines[0])
        if not b.startswith(pre) or not b.endswith(post):
            raise ValueError('non-glass change')
        fragment = b[len(pre):-len(post)]
        if ('g3City = true;' not in fragment or fragment.count('flying(') != 1 or
                fragment.count('city_ray(') != 1 or fragment.count('reliefHit(') != 1):
            raise ValueError('unexpected GC3 parent')
        digest = sha256(fragment.encode()).hexdigest()
        data['insert'][digest] = fragment
        data['targets'][m['A'][key]] = dict(library=i, sha=m['GC3'][key],
                                           old=lines[0], block=digest)
    save('parent.json', (json.dumps(data, indent=2, sort_keys=True)+'\n').encode())


def diagnostics():
    check(G3/'probe.py','8cceaeb3cdcbb1e464d8523fc5ff75eb90eee4103bbdcb37ea2d7528789d1a2b')
    raw = check(G3/'gc3.json','0d60f2a8e4e3d47e698d778be1fe552c133e5c49c116b7b3168454dbd926679a').encode()
    manifest = json.loads(raw)
    if set(manifest) != {'A-E','A-C','G-E','G-C'}:
        raise ValueError('four planes required')
    for i, name in enumerate(NAMES, 1):
        hashes = set()
        for k in manifest:
            expected = manifest[k][str(i)]
            check(G3/'diagnostic/GC3'/k/(name+'.metal'), expected)
            hashes.add(expected)
        if len(hashes) != 4:
            raise ValueError('duplicate diagnostic')
    save('gc3.json', raw)


if __name__ == '__main__':
    production()
    diagnostics()
