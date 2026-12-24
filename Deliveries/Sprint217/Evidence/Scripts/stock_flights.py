"""Balanced serial original-jet trials. Keep GPU timing inside fly.py/nora.py locks."""
from pathlib import Path
import sys, time, subprocess,os, json
from run import ROOT,D
assert D==ROOT/'stock'
J=ROOT/'jobs/FX03'
orders=('ABBA','BAAB')
CITY='27,20,21,28,16,17,18,19,26,23,24'
DAY='13,06,07,14,02,03,04,05,12,09,10'
def step(*args):
 print(time.strftime('%F %T'),*(str(x) for x in args[:4]),flush=True)
 subprocess.run([sys.executable,'-Bu',*args],check=True)
def regular(pair,i,legs=CITY,start=0,probe=False,mark='flight'):
 order=orders[(i+start)%2]
 spec=f'{pair}:{order}:{legs}:{mark}{i}'
 sys.path.insert(0,str(J))
 import fly
 out=J/'runs'/fly.parse(spec,probe)['block']
 if not (out/'ok').exists():
  step(J/'fly.py',spec,*(['--probe'] if probe else []))
def nora(pair,i,start=0,mark='nf'):
 a,b=pair
 order=orders[(i+start)%2]
 params=[]
 for s,arm in enumerate(order):
  spec=f'{a if arm=="A" else b}:1:2:time:{mark}{pair}{i}s{s}'
  path=D/'nora'/spec.replace(':','-')
  params.append(str(path))
  if not (path/'ok').exists():
   step(Path(__file__).with_name('nora.py'),spec)
 return ['--nora',order,*params]
if __name__=='__main__':
 for what in sys.argv[1:]:
  if what.startswith('city'):
   i=int(what[4:])
   for pair in (('AA','B') if i%2==0 else ('B','AA')):
    regular(pair,i,start=int(pair=='B'))
   step(J/'analyze.py','--tag',f'city{i}')
  elif what=='onboard':
   regular('B',0,probe=True)
   regular('B',0,DAY)
  elif what=='Nora':
   args=[]
   for i in range(4):
    for pair in (('AA','AB') if i%2==0 else ('AB','AA')):
     args.extend(nora(pair,i,int(pair=='AB')))
    step(J/'analyze.py','--tag',f'Nora{i}',*args)
  elif what=='takeout':
   for i in range(3):
    for pair in ('BXvsXB','BXvsXSEA','BXvsXM03stable'):
     regular(pair,i,'23,24,09,10',int(pair=='BXvsXM03stable'),mark='remove')
   step(J/'analyze.py','--tag','removed')
  else: raise KeyError(what)
