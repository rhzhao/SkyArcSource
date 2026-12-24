import csv,numpy as np,os
from pathlib import Path
from PIL import Image
root=Path(os.environ['BLIND'])
n=0
for r in csv.DictReader(open('records.csv')):
 if r['same_file']=='1':continue
 a,b=[np.asarray(Image.open(root/r[s+'_file'])) for s in 'ab']
 diff=np.abs(np.subtract(a,b,dtype='int16'))
 assert not diff[:,:,3].any()
 d=diff.max(2)
 assert (np.count_nonzero(d),d.max(),diff.sum(),*(np.count_nonzero(d>=k) for k in (2,8,32)))==tuple(int(r[s]) for s in ['rgba_changed','maxRGB','sumAbsRGB','ge2','ge8','ge32'])
 n+=1
print('numpy verified',n)
