"""Offline only. Pin f230-equivalent D1 L0 submissions, never rendered visibility."""
from collections import defaultdict
import csv, hashlib, json
from pathlib import Path
root=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1')
parent=defaultdict(list)
widths={}
vertices={}
for r in csv.DictReader((root/'pages.csv').open()):
    widths[int(r['page'])] = int(r['width'])
    vertices[int(r['page'])] = int(r['vertices'])
for r in csv.DictReader((root/'parent.csv').open()):
    parent[int(r['serial'])].append([int(r[k]) for k in ('page','first_index','end_index')])
indices=(150,*range(228,288),429,*range(459,519),549)
def sha(i):
    return hashlib.sha256(json.dumps(parent[i+61],separators=(',',':')).encode()).hexdigest()
def emit():
    print('# Frozen D1 CPU route, advisory draw correspondence only.')
    for n in ('parent.csv','pages.csv'):
        print('#',n,hashlib.sha256((root/n).read_bytes()).hexdigest())
    print('WIDTHS232 =', [4]+[widths[i] for i in range(1,23)])
    print('CITY_V_BYTES232 =', [None]+[vertices[i]*24 for i in range(1,23)])
    print('LENGTHS232 =', [(12659018-8366240)*3]+[e for p,s,e in parent[0]])
    print('PARENTS232 = {')
    for i in indices:
        print('    %d: "%s",' % (i,sha(i)))
    print('}')
if __name__=='__main__': emit()
