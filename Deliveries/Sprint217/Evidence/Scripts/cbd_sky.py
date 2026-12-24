"""Separate the source-level nested sky branch from the <3200m scene-ray gate.
No statement about emitted instructions, overdraw, mirror, or wall-clock time.
"""
import cbd, cbd_read as decode
from overlap import *
import csv
import numpy as np
from PIL import Image
def detail(s,inv):
 a=cbd.edit(s,inv)
 gate='!((a_8.w-k_9)>0.3125) && g.optics.x>0.5 && mask_1>0.025 && k_9!=3.0'
 return once(a,'cbdMask(uint(8),'+gate,'cbdMask(uint(('+gate+')?12:8),'+gate)
def labels():
 for inv in (False, True):
  make('MixCBD3'+('R' if inv else ''),lambda s:detail(s,inv))
def check():
 folders=[D/'nora'/f'MixCBD{k}-1-1-strip-mask' for k in ['2','2R','3','3R']]
 decode.validate(folders)
 names=sorted(p.name for p in folders[0].glob('frame-*.png'))
 assert len(names)==81
 rows=[]
 for n in names:
  decode.classes=cbd.classes
  a,k,f=decode.unpack(*(decode.read(p/n) for p in folders[:2]))
  decode.classes=cbd.classes+['nested']
  b,u,v=decode.unpack(*(decode.read(p/n) for p in folders[2:]))
  repeat=np.where(b==12,8,b)
  tower=(b==8)|(b==12)
  assert not np.any((b==8)&(u!=0))
  def count(cond):return int(np.count_nonzero(cond))
  frame=int(n[6:10])
  rows.append(dict(frame=frame,t=round(frame/30,5),wall=count(tower),nested=count(b==12),nested_no_scene=count((b==12)&(u==0)),scene=count((b==12)&(u!=0)),non_nested=count(b==8),visible_change=count(a!=repeat),label_change=count((a==repeat)&(a>0)&((u!=k)|(v!=f)))))
 decode.save('cbd-sky.csv',rows)
 print(len(rows),'frames',sum(r['nested'] for r in rows),'nested',sum(r['nested_no_scene'] for r in rows),'without scene calls')
if __name__=='__main__':
 if 'check' in sys.argv:check()
 else:labels()
