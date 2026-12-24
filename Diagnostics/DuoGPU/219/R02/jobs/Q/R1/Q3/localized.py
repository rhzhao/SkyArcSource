from audit import *
def components(xs,ys):
 active=set(zip(map(int,xs),map(int,ys)))
 sizes=[]
 while active:
  visit=[active.pop()]
  for x,y in visit:
   for i in [x-1,x,x+1]:
    for j in [y-1,y,y+1]:
     if (i,j) in active: active.remove((i,j));visit.append((i,j))
  sizes.append(len(visit))
 return (len(sizes),max(sizes,default=0))
def main():
 out=[]
 for (g,f),items in itertools.groupby(csv.DictReader(open('pairs.csv')),key=lambda r:(r['group'],r['file'])):
  if not g.startswith('Nora'):continue
  p=max(items,key=lambda r:int(r['different']))
  l,r=p['left'],p['right']
  u,v=[np.asarray(Image.open(b/g/i/f)) for i in (l,r)]
  y,x=np.nonzero(np.any(u!=v,axis=2))
  dv=np.abs(u[y,x].astype(np.int16)-v[y,x]).max(axis=1)
  m=dv>8
  hits,mx=components(x[m],y[m])
  ax,ay=int(p['x']),int(p['y'])
  local=(x>=ax-16)&(x<ax+16)&(y>=ay-16)&(y<ay+16)
  out.append([g,f,l+r,len(x),int(m.sum()),hits,mx,ax,ay,dv.max(),local.sum(),(m&local).sum(),round(dv[local].sum()/1024,3)])
 write('localized.csv','group file pair diff gt8 components8 largestComp8 x y max localDiff localGt8 localMeanMax',out)
if __name__=='__main__':main()
