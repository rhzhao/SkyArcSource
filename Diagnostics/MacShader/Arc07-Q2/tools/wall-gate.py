from audit import *
# Compare final images; alpha and every channel retained. Count every deviation
# separately; a diagnostic color on the CPU alone never validates material ids.
def bybatch(n):
 b=batch(n,verify=0)
 assert b and b[0]['tag']=='F'
 tagged={}
 for d in b:
  if d['tag']=='F' and tagged:continue
  tagged[d['tag']]=d
 return tagged
def inspect(n):
 d=bybatch(n)
 pp=[('F','e_F'),('F','a_R2N'),('F','a_R2C'),('F','a_R2W'),('F','a_R2P'),('F','a_P1'),('F','a_W1'),
     ('a_R2C','a_R2K'),('a_R2C','a_R2Kpos'),('a_R2C','a_R2D'),('a_R2C','a_R2Dpos'),('F','a_R2E'),('F','a_R2Eneg'),
     ('a_W1','a_W1K'),('a_W1','a_W1Kpos'),('a_W1','a_W1D'),('a_W1','a_W1Dpos')]
 rr=[]
 for j,k in pp:
  if j not in d or k not in d:continue
  for x in d[j]['formal']:
   a=read(frame(d[j],x));q=read(frame(d[k],x))
   idx=a.view('<u4')[...,0]!=q.view('<u4')[...,0]
   changed=int(idx.sum());diff=np.abs(a[idx].astype(np.int16)-q[idx]);peak=int(diff.max(initial=0))
   b,g,r,m=q[idx].T.astype(np.int16)
   count=lambda a:int(np.sum(a))
   rr.append(dict(series=n,first=j,second=k,serial=x['serial'],diff=changed,peak=peak,magenta=count((r>g+80)&(b>g+80)),green=count((g>r+80)&(g>b+80)),cyan=count((b>r+80)&(g>r+80)),yellow=count((r>b+80)&(g>b+80))))
 outcsv(A/(n+'-arms.csv'),rr)
 for j,k in pp:
  a=[z for z in rr if z['first']==j and z['second']==k]
  if not a:continue
  print(j,k,*(sum(y[t] for y in a) for t in ('diff','magenta','green','cyan','yellow')),max(y['peak'] for y in a))
if __name__=='__main__':
 for n in sys.argv[1:]:inspect(n)
