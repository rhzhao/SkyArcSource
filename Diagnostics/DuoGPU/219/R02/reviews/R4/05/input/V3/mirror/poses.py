"""Use V1's CPU-only fixture, redirect its scratch directory here, require every join."""
from pathlib import Path
import hashlib,sys
HOME=Path(__file__).resolve().parent.parent
mirror=HOME.parent/'V1/mirror'
script=mirror/'check.py'
text=script.read_text()
old="dir=HERE.parent/'tmp'"
assert text.count(old)==1 and "cwd=folder" in text
pins={str(path):sha for sha,path in (line.split(None,1) for line in (HOME/'partners.sha256').read_text().splitlines())}
for path in mirror.glob('*'):
    if path.is_file() and str(path) in pins:assert hashlib.sha256(path.read_bytes()).hexdigest()==pins[str(path)]
assert hashlib.sha256(script.read_bytes()).hexdigest()==pins[str(script)]
print('V1 CPU mirror fixture',hashlib.sha256(script.read_bytes()).hexdigest())
out=HOME/'tmp'
code=text.replace(old,'dir=Path('+repr(str(out))+')')
scope={'__file__':str(script),'__name__':'__main__'}
exec(compile(code,str(script),'exec'),scope)
path=scope['folder']/'mirror.csv'
import csv
rows=list(csv.DictReader(path.open()))
assert len(rows)==60 and all(int(r['original_runs'])==int(r['kept_runs'])+int(r['proposed_draws']) for r in rows)
print('V3 whole-run structural check, no Metal samples',len(rows),'poses')
