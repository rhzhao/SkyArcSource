"""Ordered candidate runs. The full-fidelity arm and all probes use the stock 217 07."""
import subprocess,sys,os,time,json
from pathlib import Path
from run import D,ROOT
assert D!=ROOT
city='27,20,21,28'
lake='27,20,21,28,09,10,23,24'
catalog={
'components': [f'{k}:time:2:{lake}:split' for k in ('M03stable','SEA')]+[f'{k}:time:1:27,20,21,28,23,24:level2' for k in ('AA','BBXvsXBB','Checked')],
'first': [f'BBXvsXMix{k}:time:2:{city}:first' for k in ('LGL','H08','H01','MA','H03','S11','S02')]+['BBXvsXMixS13:time:2:28,14:mist0'],
'games':[f'{key}:photo:2:'+','.join(map(str,range(1,57)))+':base' for key in ('Checked',)]+['Checked:photo:1:'+','.join(map(str,range(1,57)))+':base','Checked:landing:1:1,2,3,4,5,6,7,8:base','Checked:weather:1:10,24,27:base','Checked:motion:2:27,20,21,23,24:base'],
'language':[f'BBXvsXMix{k}:photo:2:{ids}:lang' for k,ids in {'RB':'01,10,15,24,29,38,43,52','MB':'01,10,15,24,29,38,43,52','MBconst_omega':'01,10,15,24','MBsincos_swell':'01,10,15,24','RA':'07,21,27,35,49','MA':'07,21,27,35,49','H01':'07,21,27,35,49','H08':'07,21,27,35,49','H03':'07,21,27,35,49'}.items()],
'second':[f'BBXvsXMix{k}:time:2:{ids}:second' for k,ids in {'S01':'27,20,21','S03':'27,20,21','S04':'27,20,21,28','S05':'23,09,27','S06':'23,24,27','S07':'15,20,01','S08':'24,22,10','S09':'27,20,22','S10':'27,20,21','S12':'28,14,23','RA':'27,20,21','RB':'01,10,15,24','MB':'01,10,15,24'}.items()],
}
def launch(key):
 for spec in catalog[key]:
  if (D/'halt').exists():sys.exit('paused between jobs')
  path=D/'run'/'-'.join([s for i,s in enumerate(spec.split(':')) if i!=3])
  if (path/'ok').exists():continue
  print(time.strftime('%T'),key,spec,flush=True)
  code=subprocess.call([sys.executable,'-B','run.py',spec],cwd=Path(__file__).parent)
  if code:print('failure',spec,code,flush=True)
if __name__=='__main__':
 for k in sys.argv[1:]:launch(k)
