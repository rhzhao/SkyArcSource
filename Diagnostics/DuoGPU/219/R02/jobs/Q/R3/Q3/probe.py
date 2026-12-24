from landmarks import *
def img(s,t,f):
 return np.array(Image.open(pairs[s,t][f]['K']).convert('RGB'),np.int16)
def col(a,x,y,X,Y):
 q=a[y:Y,x:X].mean(2)
 return abs(q[:,2:]-q[:,:-2]).mean(0)
if __name__=='__main__':
 for t in ['Day','Dusk']:
  for s,ids in [('Port',[186,200,215]),('Lake',[429,443,458]),('East',[489,496,503,507])]:
   for f in ids:
    a=img(s,t,f)
    if s=='East':
     v=a[1400:,2060:2100].mean(1)
     print(s,t,f,'G-B',[(int(q[0]+1400),int(q[-1]+1400)) for q in runs(v[:,1]-v[:,2]>10) if q.size>=10][-4:],'end',v[-1].astype(int))
     continue
    if s=='Port':
     x=1952-2*(f-186); y=648+2*(f-186); w=48; h=52
    else:
     x=2320+round(9.5*(f-429)+.1*(f-429)**2); y=1320; w=88; h=96
    print(s,t,f,x,y,np.round(col(a,x-w,y,x+w+2,y+h).reshape(-1,4).mean(1),1))
