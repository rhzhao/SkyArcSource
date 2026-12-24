from scan import *
def analyze(job):
 k,n,l=job
 a=np.asarray(read(k,n,l).convert('L'))
 rows=[]
 def stat(name,x,y,w,h):
  v=a[y:y+h,x:x+w];my,mx=np.unravel_index(v.argmax(),v.shape)
  rows.append([k,n,l,name,x,y,round(v.mean(),3),round(v.std(),3),int(v.max()),mx+x,my+y,(v>=180).sum(),round(abs(np.diff(v.astype('i2'),axis=1)).mean(),3),round((v<100).mean(),4)])
 if k.startswith('Lake'):
  stat('water',0,1280,2853,727)
  stat('wave',0,1600,1200,400)
  i=n-429
  stat('twin',int(2040+4.85*i+.07*i*i),560,288,300)
  stat('reflect',int(2040+4.85*i+.07*i*i),1250,288,220)
  stat('center',1380,480,60,240)
 elif k.startswith('East'):
  i=n-489
  if i<=17:
   stat('shore',500,int(1520+14*i+0.6*i*i),760,100)
  stat('step',1400,680,40,40)
 elif k.startswith('Port'):
  stat('shadows',100,1650,490,340)
  stat('facade',1480,520,40,40)
 elif k.startswith('Dome'):
  stat('facade',1720,560,40,40)
  stat('cap',1250,1280+(n-251)*8,130,83)
 else:
  stat('side',950,1800,50,50);stat('tower',1000,1950,50,50)
 return rows
if __name__=='__main__':
 import concurrent.futures
 with open('roi.csv','w') as f,concurrent.futures.ThreadPoolExecutor(3) as pool:
  w=csv.writer(f);w.writerow('clip n l roi x y mean std peak mx my hi grad low'.split())
  for rows in pool.map(analyze,[(k,n,l) for k in groups for n in groups[k] for l in 'KL']):
   w.writerows(rows);f.flush()
