"""Lock the exact five phone blocks, with raw records, no identification or signing keys."""
from package_217 import *
def main():
 root=D/'jobs/FX20/seq4'
 dest=R/'Duo/Shock'
 inputs=list(csv.DictReader((root/'inputs.csv').open()))
 blocks=list(csv.DictReader((root/'blocks.csv').open()))
 assert len(blocks)==5 and all(int(x['completed'])==4 and x['heat']=='1' for x in blocks)
 assert len(inputs)==22 and len(set(r['folder'] for r in inputs))==22
 assert 'normal launch' in (P/'shock-pairs.log').read_text().splitlines()[-1]
 for r in inputs:
  p=P/r['folder']
  assert digest(p/'data/flight.csv')==r['flight_sha256']
  assert 'Duo aircraft=Arc07' in (p/'launch.log').read_text()
  assert json.loads((p/'run.json').read_text())['build']==217
  for f in (p/'data/flight.csv',p/'data/results.csv',p/'run.json'):
   cp(f,dest/'Raw'/p.name/f.relative_to(p))
 for f in list(root.iterdir())+[P/'shock-sequence.csv']+[root.parent/x for x in ['shock.py','metrics.py','test_shock.py']]:
  cp(f,dest/f.name)
 rows=[]
 for r in csv.DictReader((root/'contrasts.csv').open()):
  if r['metric']=='fps' and r['window'] in ('formal','shock','worst_1s'):
   rows.append({k:r[k] for k in ('group','id','diagnostic','order','heat','window','normal_avg','diag_avg','mean_B_A','drift_envelope','same_sign')})
 save_csv(dest/'Effects.csv',rows)
 print(len(rows),'effects, verified',len(inputs),'runs')
main()
