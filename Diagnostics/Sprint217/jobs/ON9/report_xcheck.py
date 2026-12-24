"""ON9: Report.md Duo table vs Flights.csv; stage numbers vs Stages files. Read-only."""
import csv, re, sys
from pathlib import Path
N=Path(sys.argv[1]); rep=(N/'Report.md').read_text()
fl={r['folder']:r for r in csv.DictReader((N/'Flights.csv').open())}
per={'黄昏':'Dusk','白天':'Day'}; bad=0
for m in re.finditer(r'^\| (黄昏|白天) \| (\d) \| ([\d→]+) \| (\d+) \| ([\d.]+) \| ([\d.]+) / ([\d.]+) \| (\d+) \|$',rep,re.M):
    p,n,heat,fr,fps,p95,p99,w=m.groups(); r=fl[f'{per[p]}/Flight{n}']
    exp=[r['thermal'].replace('>','→'),r['frames'],f"{float(r['fps']):.2f}",f"{float(r['p95_ms']):.2f}",f"{float(r['p99_ms']):.2f}",r['worst']]
    got=[heat,fr,fps,p95,p99,w]
    if exp!=got: bad+=1; print('MISMATCH',p,n,got,exp)
print('table rows checked',len(re.findall(r'^\| (黄昏|白天) \| \d \|',rep,re.M)),'mismatch',bad)
starts=[f"{float(r['start_t']):.2f}" for r in sorted(fl.values(),key=lambda r:r['source'])]
print('start_t by capture order',starts,'id_to',[r['id_to'] for r in sorted(fl.values(),key=lambda r:r['source'])])
st=' '.join(p.read_text(errors='ignore') for p in (N/'Stages').glob('*') if p.suffix in ('.md','.csv','.txt'))
for v in ('35.98','21.32','45.45','29.57','23.14','30.88','260','289','281','310'):
    print(v,'in Stages' if v in st else 'NOT FOUND in Stages')
mac=(N/'Mac/Reflection.md').read_text()+(N/'Mac/Reflection.json').read_text()
for v in ('9349','179','497687','106379'):
    print(v,'in Mac' if v in mac.replace(',','') else 'NOT FOUND in Mac')
