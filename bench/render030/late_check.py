"""Repeat 24 with switched slots and recompute S11 while keeping test families separate."""
import os,sys,time,subprocess
from stock_flights import regular,J,D,step
from fog_confirm import issue
def within():
 return time.time()<1797726300 and not (D/'halt').exists()
for q in [2,1]:
 for pair,ids in [('BBXvsXBB','24,10,38,52'),('BBXvsXAA','52,38,10,24'),('Checked','24,52,10,38')]:
  if not within():sys.exit('end')
  issue(pair,'photo',q,ids,'water24')
for i in range(3):
 for pair in [('BXvsXB','BXvsXMixS11'),('BXvsXMixS11','BXvsXB')][i%2]:
  if not within():sys.exit('end')
  regular(pair,i,'27,21,23,28',int(pair=='BXvsXMixS11'),mark='fogfly')
 step(J/'analyze.py','--tag','fogfly'+str(i),*sorted((J/'runs').glob('*-fogfly*-time')))
