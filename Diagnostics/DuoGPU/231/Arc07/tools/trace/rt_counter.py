"""Stream the exported xctrace table. Retain all samples and test every id/reference before use."""
from metalio import *
from array import array
import math,re,numpy as np,sys
a=list(xml('gpu-counter-info'))
assert len(a)==1 and a[0]['name']=='RT Unit Active' and a[0]['type']=='Percentage' and int(a[0]['counter-id'])==0
n=7469905
dest=M/'rt';dest.mkdir()
p=M/'gpu-counter-value.xml'
t=np.empty(n,dtype=np.int64);v=np.empty(n,dtype=np.float64)
ids=np.full(16954765,np.nan,dtype=np.float64)
def parse(j,row):
 x=xt.fromstring(row)
 z=[]
 for cell in x:
  if 'ref'in cell.attrib:
   val=ids[int(cell.get('ref'))]
   assert math.isfinite(val)
  else:
   val=float(cell.text)
   i=int(cell.get('id'));assert math.isnan(ids[i])
   ids[i]=val
  z.append(val)
 stamp,k,value,dev,serial,ring=z
 assert k==ring==0 and dev==int(a[0]['accelerator-id']) and serial==j and 0<=value<=100 and stamp==int(stamp),(j,z)
 t[j]=int(stamp);v[j]=value
with p.open('rb') as f:
 j=0
 for line in f:
  if b'<row>' not in line:continue
  parse(j,line[line.index(b'<row>'):]);j+=1
assert j==n
delta=np.diff(t)
print(len(t),t[0],t[-1],v.min(),v.max(),v.mean(),np.percentile(delta,[0,5,50,95,100]),np.sum(delta>3000))
np.save(dest/'time_ns.npy',t)
np.save(dest/'pct.npy',v)
