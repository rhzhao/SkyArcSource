"""R8 using frozen R7 parents and historical controls. No auto-refresh."""
from hashlib import sha256
from pathlib import Path
from patch import BASE as D, HERE
J=HERE.resolve()
PEERS=J/'cohort'
TAKE='705547d0595390a8920c41febf973a94f7502a8514f5fe3efc76a24d9dc4f839'
SELF='jobs/05/R8/V2/'
PARENT=D/'reviews/R7/05/input'
OPS=D/'reviews/R7/01/input'
OLD=D/'reviews/R6/05/input'
HOST=D/'reviews/R5/01/input'
HOST6=D/'reviews/R6/01/input'
COMPAT='d30bf7de3afeb47c014ab8dc6863e1809383b9eecb3df24873451bb65881e65e'
REVIEW='6ac3f3f65bf128422ad381eab3ec70d9f2d1a8a9bbdc544e410b207229e34f27'
COHORT='21ca5eb83ecd5ee2d8e93820445edb356aa29cbb1e05c94830cbb6ee9d7eb219'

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
        raise ValueError('companion drift')
    compat=read(J/'compat.sha256')
    check(J,compat)
    r7=read(PARENT.parent/'input.sha256')
    h7=read(OPS.parent/'input.sha256')
    if len(r7)!=333 or len(h7)!=191:
        raise ValueError('R7 snapshot count')
    check(PARENT,r7)
    check(OPS,h7)
    for n,h in compat.items():
        if n.startswith('receivers/') and r7[n[10:]]!=h:
            raise ValueError('wrong R7 owner '+n)
        if n.startswith('compat7/') and h7[n[8:]]!=h:
            raise ValueError('wrong R7 OPS '+n)
    a,b,c=read(OLD.parent/'input.sha256'),read(HOST.parent/'input.sha256'),read(J/'cohort.sha256')
    if (len(a),len(b),len(c))!=(228,154,17):
        raise ValueError('incomplete snapshot')
    d=read(HOST6.parent/'input.sha256')
    if len(d)!=176:
        raise ValueError('incomplete R6 host')
    for n,h in c.items():
        if n!='V3/full-vb.sha256' and a[n]!=h:
            raise ValueError('not frozen R6 '+n)
    for n,h in read(J/'cohort/V3/full-vb.sha256').items():
        if a['V3/full/VB/graphics/src/apple/'+n]!=h:
            raise ValueError('drifted VB output')
    for n,h in read(J/'source-take.sha256').items():
        if n.startswith('jobs/05/R7/'):
            key='receivers/'+n[11:]
        elif n.startswith('jobs/01/R7/'):
            key='compat7/'+n[11:]
        elif n.startswith('reviews/R6/01/input/'):
            key='compat/'+n.split('/input/')[1]
            if d[key[7:]]!=h: raise ValueError('not frozen C03')
        else:
            key='cohort/'+n.split('/input/')[1]
        if digest(J/key)!=h: raise ValueError('take mismatch '+key)
    for base,group in [(OLD,a),(HOST,b),(PEERS,c),(HOST6,d)]:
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
    entries.update({str((HOST6/n).relative_to(D)):h for n,h in d.items() if
          n.startswith(('I2/','C03/src/')) or n in ('I1/patch.py','C03/patch.py')})
    entries.update({k:h for k,h in read(J/'review-inputs.sha256').items() if k.startswith('jobs/02/R5/G1/')})
    entries.update({str((PARENT/n).relative_to(D)):r7[n] for n in
                    ['V1/full/graphics/src/apple/geometry.rs','V1/full/graphics/src/apple/scene.rs',
                     'V2/files.sha256','V1/evidence/windows.csv','V3/host_hooks.py','V1/collector.py']})
    entries.update({str((OPS/n).relative_to(D)):h7[n] for n in
                    ['C03/patch.py','I2/ledger_guard.py','I2/ledger_patch.py','I2/use_patch.py']})
    if digest(J/'take8.sha256')!=TAKE:
        raise ValueError('changed R8 intake')
    entries[SELF+'take8.sha256']=TAKE
    owners=read(J/'take8.sha256')
    if set(owners)!={'jobs/05/R8/V1/collector.py','jobs/05/R8/V3/host_hooks.py',
                     'jobs/05/R8/V3/collector.patch','jobs/05/R8/V3/c03-r7/collector.patch'}:
        raise ValueError('wrong R8 collector set')
    for name,h in owners.items():
        key='owners8/'+name[11:]
        if digest(J/key)!=h: raise ValueError('changed '+key)
        entries[SELF+key]=h
    return entries

def verify():
    entries=expected()
    if read(J/'partners.sha256')!=entries:
        raise ValueError('partner list differs from pinned R6/R7 cohort')
    check(D,{k:h for k,h in entries.items() if not k.startswith(SELF)})
    check(J,{k[len(SELF):]:h for k,h in entries.items() if k.startswith(SELF)})
    print('R7 05 333, R7 01 191, R6 05 228, R6 01 176, R5 01 154, R6 cohort 17 and partners',len(entries),'verified')
    return entries
