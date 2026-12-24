"""R4 is an immutable reference. Never refresh a pin during acceptance."""
from hashlib import sha256
from pathlib import Path
from patch import BASE as D, HERE as J

ROOT = D / 'reviews/R4/05'
PEERS = ROOT / 'input'
REVIEW = '7709364d90e0cbfae232a070b9cb447d7a1966ec5cd49912973c2e385c66b917'
STALE = {
    'V3/v3_close.rs': 'b714991a5ec14da0cc445b6a4dd81c2dab2ba04ed29e801cb0a13803774e5c33',
    'V3/minimal-vb.patch': 'df8b965184dd9f10da22b3ef49c679d0ee3639e35a9d53e4f6a82880dde95f11',
}

def digest(path):
    if not path.is_file() or path.resolve(strict=True) != path:
        raise ValueError(f'missing or linked input {path}')
    return sha256(path.read_bytes()).hexdigest()

def read(path):
    result = {}
    for row in path.read_text().splitlines():
        h, name = row.split('  ', 1)
        if name in result or Path(name).is_absolute() or '..' in Path(name).parts or str(Path(name)) != name:
            raise ValueError(f'duplicate or unsafe pin {name}')
        result[name] = h
    return result

def check(base, entries):
    for n, h in entries.items():
        if digest(base/n) != h:
            raise ValueError(f'drift {n}')

def expected():
    if digest(J/'review-inputs.sha256') != REVIEW:
        raise ValueError('review root changed')
    check(D, read(J/'review-inputs.sha256'))
    table = read(ROOT/'input.sha256')
    if len(table) != 177:
        raise ValueError('incomplete R4 review')
    check(PEERS, table)
    old = read(PEERS/'V2/partners.sha256')
    updated, stale = {}, {}
    for n, h in old.items():
        if n.startswith('jobs/05/R4/'):
            k = n.removeprefix('jobs/05/R4/')
            if h != table[k]:
                stale[k] = h
            h = table[k]
            if k.startswith('V2/'):
                n = 'jobs/05/R5/' + k
        elif n.startswith('jobs/05/R3/'):
            continue  # no 221 package comparison
        updated[n] = h
    if stale != STALE:
        raise ValueError('unexpected change in old cohort')
    for k in ['V1/full/graphics/src/apple/c04b219.rs','C04/src/c04mirror219.rs',
              'V1/mirror/c04mirror219.rs','V3/full/VB/graphics/src/apple/geometry.rs']:
        updated['jobs/05/R4/'+k] = table[k]
    for copies in [('C04/src/c04b219.rs','V1/c04b219.rs','V1/full/graphics/src/apple/c04b219.rs'),
                   ('C04/src/c04mirror219.rs','V1/mirror/c04mirror219.rs')]:
        if len({table[k] for k in copies}) != 1:
            raise ValueError('mixed C04 sources')
    for n in ['interface.sha256','minimal.patch']:
        if digest(J/n) != table['V2/'+n]:
            raise ValueError(f'changed interface {n}')
    check(J, read(J/'interface.sha256'))
    return updated

def verify():
    entries = expected()
    if read(J/'partners.sha256') != entries:
        raise ValueError('partner list differs from pinned cohort')
    check(D,entries)
    print('R4 review 177 and partner files',len(entries),'verified; corrected',*STALE)
    return entries
