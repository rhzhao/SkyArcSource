import csv,itertools
from collections import defaultdict
C=defaultdict(dict)
for r in list(csv.reader(open('pixels.csv')))[1:]:
 s,d,n,a,b,x,y,v1,v2,m=r; C[s,d,n][int(x),int(y)]=(int(m),v1,v2)
with open('clusters.csv','w') as f,open('scales.csv','w') as fs,open('overlap.csv','w') as fo:
 w=csv.writer(f);w.writerow(['series','period','file','min_delta','size','x0','y0','x1','y1','peak','peakX','peakY','rgbaA','rgbaB'])
 v=csv.writer(fs);v.writerow(['series','period','file','min_delta','changed','components','largest','max_width','max_height'])
 o=csv.writer(fo);o.writerow(['series','day_file','dusk_file','in_both','day_only','dusk_only'])
 for k,values in C.items():
  s,d,n=k
  if d=='Day':
   dn=n if s=='Nora' else '%02d.png'%(int(n[:2])+14)
   p1=set(values);p2=set(C.get((s,'Dusk',dn),{}));o.writerow([s,n,dn,len(p1&p2),len(p1-p2),len(p2-p1)])
  for threshold in [1,8,16,32]:
   points={p for p,m in values.items() if m[0]>=threshold}; size=len(points); components=[]
   while points:
    pos=min(points,key=lambda p:(p[1],p[0])); todo=[pos]; points.remove(pos); comp=[]
    while todo:
     x,y=todo.pop();comp.append((x,y))
     for u in range(x-1,x+2):
      for h in range(y-1,y+2):
       if (u,h) in points:
        todo.append((u,h));points.remove((u,h))
    xx,yy=zip(*comp); best=min(comp,key=lambda p:(-values[p][0],p[1],p[0]))
    m,v1,v2=values[best]; w.writerow([*k,threshold,len(comp),min(xx),min(yy),max(xx),max(yy),m,*best,v1,v2])
    components.append((len(comp),max(xx)-min(xx)+1,max(yy)-min(yy)+1))
   v.writerow([*k,threshold,size,len(components),*[max(c) for c in zip(*components or [(0,0,0)])]])
