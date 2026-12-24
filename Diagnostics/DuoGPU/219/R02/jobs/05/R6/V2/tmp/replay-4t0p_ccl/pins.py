"""Immutable 05/01 R5 reviews + explicitly taken R6 finalizers. No auto-refresh."""
from hashlib import sha256
from pathlib import Path
from patch import BASE as D, HERE
J=HERE.resolve()
PEERS=J/'cohort'
SELF='jobs/05/R6/V2/'
OLD=D/'reviews/R5/05/input'
HOST=D/'reviews/R5/01/input'
COMPAT='9e01550729fddfb27a8ebf06735dca71507af87aa6d56892a646756e63ce42c1'
REVIEW='defb809031e7832f1e4559ad3f335eab33d46ddbe4a922da95f61ba87f503443'
COHORT='fc965722a836d529a614ada18145e884bf1f248a5b190b6d0dca78e7ef8270f2'

def digest(p):
    if not p.is_file() or p.resolve(strict=True)!=p:
        raise ValueError('missing or linked '+str(p))
    return sha256(p.read_bytes()).hexdigest()

def read(path):
    out={}
    for line in path.read_text().splitlines():
        h,n=line.split('  ',1)
        if n in out or not n or Path(n).is_absolute() or '..' in Path(n).parts or str(Path(n))!=n:
            raise ValueError('bad or duplicate pin '+n)
        out[n]=h
    return out

def check(base,entries):
    for n,h in entries.items():
        if digest(base/n)!=h:
            raise ValueError('changed '+n)

def expected():
    if digest(J/'review-inputs.sha256')!=REVIEW or digest(J/'cohort.sha256')!=COHORT:
        raise ValueError('review or cohort digest drift')
    check(D,read(J/'review-inputs.sha256'))
    if digest(J/'compat.sha256')!=COMPAT:
        raise ValueError('C03 R6 static reference drift')
    compat=read(J/'compat.sha256')
    check(J,compat)
    a,b,c=read(OLD.parent/'input.sha256'),read(HOST.parent/'input.sha256'),read(J/'cohort.sha256')
    if (len(a),len(b),len(c))!=(179,154,15):
        raise ValueError('incomplete snapshot')
    for base,group in [(OLD,a),(HOST,b),(PEERS,c)]:
        check(base,group)
    for group in [('C04/src/c04b219.rs','V1/c04b219.rs','V1/full/graphics/src/apple/c04b219.rs'),
                  ('C04/src/c04mirror219.rs','V1/mirror/c04mirror219.rs')]:
        if len({a[k] for k in group})!=1:
            raise ValueError('mixed C04')
    if a['C04/src/c04b219.rs']!=c['V1/c04b219.rs']:
        raise ValueError('wrong main table')
    # Relate both copies of the CPU ABI to the actual V3 modules, not a historical name.
    for local,remote in [('ref_core.rs','V3/v3_core.rs'),('ref_indirect.rs','V3/indirect.rs')]:
        if digest(J/local)!=c[remote] or a[remote]!=c[remote]:
            raise ValueError('mixed CPU reference '+local)
    if digest(J/'interface.sha256')!=a['V2/interface.sha256']:
        raise ValueError('V2 contract drift')
    interfaces=read(J/'interface.sha256')
    check(J,interfaces)
    entries={str((HOST/n).relative_to(D)):h for n,h in b.items() if
             n in ('C03/patch.py','I1/patch.py','I2/patch.py','I2/probe.rs','I2/ledger_patch.py',
                   'I2/ledger_guard.py','I2/duo-nora.py','I2/map_patch.py','I2/map_cut219.rs',
                   'I2/motion_patch.py','I2/full/graphics/src/apple/trial.rs') or n.startswith('C03/src/')}
    entries.update({str((OLD/n).relative_to(D)):a[n] for n in
        ['V3/host_hooks.py','V3/patch.py','V1/patch.py','C04/src/c04b219.rs','C04/src/c04mirror219.rs']})
    entries.update({SELF+'cohort/'+n:h for n,h in c.items()})
    entries.update({SELF+n:h for n,h in {**interfaces,**compat}.items()})
    entries.update({k:h for k,h in read(OLD/'V2/partners.sha256').items() if k.startswith('jobs/02/R3/G1/')})
    return entries

def verify():
    entries=expected()
    if read(J/'partners.sha256')!=entries:
        raise ValueError('partner list differs from pinned R5/R6 cohort')
    check(D,{k:h for k,h in entries.items() if not k.startswith(SELF)})
    check(J,{k[len(SELF):]:h for k,h in entries.items() if k.startswith(SELF)})
    print('R5 05 179, R5 01 154, R6 cohort 15 and partners',len(entries),'verified')
    return entries
