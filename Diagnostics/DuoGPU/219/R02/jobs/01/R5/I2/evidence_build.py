"""Build evidence and minimal patches from the frozen sources, with no package access."""
import csv
import hashlib
from pathlib import Path
import re
import snapshot
import patch
import map_patch

D=patch.D
HERE=patch.HERE
REV=D/'reviews/R4/01'
P=D/'jobs/01/R4/I2'
J=D/'jobs'
E=HERE/'evidence'
W=Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine')
MANUAL=Path('/Volumes/SkyArcStorage/SideChat/2026-12-20-Duo-GPU/SkyArc-Duo-A20Pro-9h.md')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    inputs=[W/n for n in ('AGENTS.md','Architecture/DevelopmentCycle.md','Architecture/DynamicWorldCache.md',
                         'bench/render032/CONTRACT.md')]+[MANUAL,REV/'decision.md',REV/'input.sha256']
    contract=inputs[3].read_text()
    for path in (D/'baseline/A1.sha256',D/'baseline/218.sha256',MANUAL):
        assert sha(path) in contract
        inputs.append(path)
    for line in (D/'baseline/A1.sha256').read_text().splitlines():
        value,name=line.split()
        path=D/'baseline/A1'/name
        assert sha(path)==value
        inputs.append(path)
    print('Contract, manual, 218 manifest, seven A1 files match')
    for review in ('N01','J01'):
        src=J/'01/R4'/review/'report.md'
        inputs.append(src)
        assert str(src)+' '+sha(src) in (REV/'decision.md').read_text()
        assert (HERE/'originals'/(review+'.md')).read_bytes()==src.read_bytes()
        print('Verbatim',review,sha(src))
    count=0
    for line in (REV/'input.sha256').read_text().splitlines():
        value,name=line.split(None,1)
        if name.startswith('I2/'):
            frozen=REV/'input'/name
            path=P/name[3:]
            assert sha(frozen)==sha(path)==value
            count+=1
    assert count
    print('R4 reviewed I2 inputs unchanged',count)
    for key in set(patch.SHA)|set(map_patch.FILES[:-1]):
        path=snapshot.S/key
        assert sha(path)+'  '+key in (D/'baseline/218.sha256').read_text().splitlines()
        inputs.append(path)
    for item in ('01/R5/I1/api.md','01/R5/I1/patch.py','01/R5/C03/api.md','01/R5/C03/patch.py',
                 '01/R5/C03/report.md','02/R4/G1/patch.py','02/R4/G1/host_hooks.py',
                 '05/R5/V1/patch.py','05/R5/V1/api.md','05/R5/V1/v219.rs','05/R5/V1/collector.py',
                 '05/R5/V3/api.md','05/R5/V3/v3.rs','05/R5/V3/host_hooks.py','05/R5/V3/patch.py',
                 '05/R5/V3/verify.py','05/R5/V3/merge_probe.py','01/R4/I2/evidence/r4.log'):
        inputs.append(J/item)
    inputs.extend(p for p in (J/'01/R5/C03/src').rglob('*') if p.is_file())
    inputs.extend(Path('/Volumes/SkyArcStorage/Diagnostics/Metal217/duo-now/runs/dSta11/data')/f
                  for f in ['flight.csv','nora.csv','route218.csv','stages.csv'])
    for name in ['changes.patch','motion/changes.patch','duo-nora.py','duo-meter-export.py','probe.rs','entry_diag.py']:
        assert sha(HERE/name)==sha(P/name)
        inputs.append(P/name)
    for folder,output in [('full',None),('motion/full',None),('opt-in','map-r4-to-r5.diff'),
                           ('ledger/full','ledger-r4-to-r5.diff')]:
        names=lambda d:sorted(str(p.relative_to(d)) for p in d.rglob('*') if p.is_file())
        files=names(HERE/folder)
        assert files==names(P/folder)
        changes=[]
        for name in files:
            old=P/folder/name
            inputs.append(old)
            src=HERE/folder/name
            if not output:
                assert old.read_bytes()==src.read_bytes()
            if old.read_bytes()!=src.read_bytes():
                changes.append(snapshot.diff(name,old.read_text(),src.read_text()))
        if output:
            assert changes
            (HERE/output).write_text(''.join(changes))
        print(folder,'changed',len(changes),'of',len(files))
    delta=[]
    for name in ('map_cut219.rs','map_patch.py','duo-map-cut.py','map_replay.py',
                 'ledger_guard.py','ledger_patch.py','binding.py'):
        old=P/name
        if old.is_file():
            inputs.append(old)
        delta.append(snapshot.diff(name,old.read_text() if old.is_file() else None,(HERE/name).read_text()))
    (HERE/'r4-to-r5.diff').write_text(''.join(delta))
    pin=re.search("I2_SHA='([a-f0-9]{64})'",(J/'05/R5/V3/verify.py').read_text())[1]
    print('V3 verifier requires',pin,'I2 source here',sha(HERE/'duo-nora.py'),'match',pin==sha(HERE/'duo-nora.py'))
    for name in ('V1','V3'):
        source=(J/'05/R5'/name/'patch.py').read_text()
        print(name,'patch.py public registrations',len(re.findall(r'\bclose_part(?:_artifacts)?\s*\(',source)))
    with (HERE/'impact.csv').open(newline='') as f:
        rows=list(csv.reader(f))
    assert all(len(r)==7 for r in rows)
    print('Object impact rows',len(rows)-1)
    (E/'inputs.sha256').write_text(''.join(f'{sha(p)}  {p}\n' for p in sorted(set(inputs))))


if __name__=='__main__':
    main()
