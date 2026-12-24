from compare import *
import sys,contextlib
sets=['dev','apple','raster','control','parity']
if len(sys.argv)>1:sets=sys.argv[1:]
for part in sets:
 for p in ['day','dusk']:
  versions={'dev':[('Dev233','full','Dev235','verify4')], 'apple':[('A1234','full','A1236','verify4')],'raster':[('raster234','full','raster236','verify4')], 'control':[(a,'ctrl4','repeated','ctrl4') for a in ['noBoat','noHorizon','oldRange']], 'parity':[('repeated','ctrl4','A1236','verify4')], 'first':[(a,'ctrl1','repeated','ctrl1') for a in ['noBoat','noHorizon','oldRange']]}
  for k,l,o,m in versions[part]:
   a=f'{k}-{p}-{l}';b=f'{o}-{p}-{m}';out=D/'checks'/f'{a}_vs_{b}.csv'
   with open(D/'logs'/f'{a}_vs_{b}.txt','w') as f,contextlib.redirect_stdout(f):
    compare(a,b,out)
   q=rows(out);print(a,'→',b,len(q),stat(a),stat(b),flush=True)
   if len(q)!=21 and part!='first':raise ValueError(a)
