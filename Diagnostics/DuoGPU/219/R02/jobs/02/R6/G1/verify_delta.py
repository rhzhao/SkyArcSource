"""Replay just this two-file unified diff in memory against the frozen R5 texts."""
from pathlib import Path
import csv
import hashlib
import re

HERE=Path(__file__).resolve().parent
PARENT=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/reviews/R5/02/input/G1')


def require(ok,where):
    if not ok:
        raise ValueError('delta mismatch at '+where)


def main():
    digests={name:digest for digest,name in
             (row.split(None,1) for row in (PARENT/'delivery.sha256').read_text().splitlines())}
    lines=(HERE/'r5-to-r6.patch').read_bytes().splitlines(True)
    for name in ('decode.py','pair.py','gp219.rs','patch.py','host_hooks.py','selector_policy.py',
                 'gc3_sources.py','gc3.json','gc3_deltas.json','gc3_production.json',
                 'fingerprints.json','faults.csv'):
        src=(PARENT/name).read_bytes()
        require(hashlib.sha256(src).hexdigest()==digests[name],name)
        action='IDENTICAL'
        if name in ('decode.py','pair.py'):
            require(lines.pop(0)==f'--- a/{name}\n'.encode() and
                    lines.pop(0)==f'+++ b/{name}\n'.encode(),name)
            old=src.splitlines(True)
            result=[]
            pos=hunks=0
            while lines and lines[0].startswith(b'@@'):
                start,count,dest,size=map(int,re.fullmatch(
                    rb'@@ -(\d+),(\d+) \+(\d+),(\d+) @@\n',lines.pop(0)).groups())
                require(pos<=start-1,name)
                result.extend(old[pos:start-1])
                pos=start-1
                require(len(result)==dest-1,name)
                while lines and not lines[0].startswith((b'@@',b'--- a/')):
                    line=lines.pop(0)
                    require(line[:1] in (b' ',b'-',b'+'),name)
                    if line[:1]!=b'+':
                        require(old[pos]==line[1:],name)
                        pos+=1
                    if line[:1]!=b'-':
                        result.append(line[1:])
                require(pos==start-1+count and len(result)==dest-1+size,name)
                hunks+=1
            require(hunks>0,name)
            src=b''.join(result+old[pos:])
            action=f'PATCH OK ({hunks} hunks)'
        require(src==(HERE/name).read_bytes(),name)
        print(action,hashlib.sha256(src).hexdigest(),name)
    require(not lines,'trailing patch data')
    with (HERE/'impact.csv').open() as f:
        rows=list(csv.reader(f))
    require(len(rows)==54 and all(len(row)==7 for row in rows) and
            all(row[0]==f'GP219-{i:02}' for i,row in enumerate(rows[1:],1)),'impact.csv')


if __name__=='__main__':
    main()
