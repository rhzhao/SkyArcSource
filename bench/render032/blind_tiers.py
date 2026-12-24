"""Expose scene and engine frame number, not quality, tier or run name."""
from blind import prepare
from shotgate import BatchProof
from common import *
from native_baseline import SCHEDULE
def main():
 q=BatchProof(221);pairs=[]
 for idx,((label,a,_),group)in enumerate(zip(SCHEDULE,['nora01b','nora04','aLakeMotion','nora02','aRoofMotion']),1):
  names=[group,'nativeA'+str(idx)]
  for k,g in enumerate(names,1):
   data=q.group(g,'A');require(len(data)==2 and {r['period']for r in data}=={0,1} and all(r['quality']==k and r['motion']==f'{a}-{a+29}'for r in data),'group settings')
  pairs.append((label,'seq',[(221,g,0)for g in names]))
 prepare('04',pairs)
 put(D/'reviews'/'tiers-group.json',dict(lock=q.receipt['attest'],inputs=q.audit,scene=sorted(q.scene),labels=sha(D/'reviews'/'blind-04.csv'),index=sha(D/'images/blind/04/index.csv'),at=now()))
if __name__=='__main__':main()
