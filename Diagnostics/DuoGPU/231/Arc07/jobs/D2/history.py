"""Read-only recount of archived V, VS and split-draw image evidence."""
import csv
from pathlib import Path
R=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02'); S=R/'jobs/05/Stop221'
for n in('bp07all-px07','bp21all-px21'):
    r=list(csv.DictReader(open(S/f'C04/evidence/{n}.csv')))
    print(n,'changed',len(r),'kept',sum(x['state']=='kept'for x in r),'on shortened draws',sum(int(x['trimmed_prefix'])+int(x['trimmed_suffix'])>0 for x in r),'tail-only draws',sum(int(x['trimmed_prefix'])==0 and int(x['trimmed_suffix'])>0 for x in r),'glass 32/37/63',sum(x['material']in('32','37','63')for x in r))
r=[x for x in csv.DictReader(open(S/'V1/evidence/draw_classes.csv')) if x['scope']=='07_21' and x['composition']=='all']
for x in r: print('07/21',x['change'],'A',x['a_draws'],'V',x['planned_draws'],'removed',x['removed_draws'],'shorter',x['shorter_draws'])
o=list(csv.DictReader(open(S/'V1/evidence/observed.csv')))
print('V images',len(o),'changed images',sum(int(x['changed'])>0 for x in o),'pixels',sum(int(x['changed'])for x in o))
for p in sorted(R.rglob('cut219.csv'))[:3]:
    q=list(csv.reader(open(p)));print(p,q[0],len(q)-1);[print(x)for x in q[1:12]]
