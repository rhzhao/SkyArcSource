from scan import *
def peaks(ar,n):
 # 8x8 blocks
 a=ar[:,:328,:472].reshape(len(ar),41,8,59,8).mean((2,4))
 l=[]
 for j in range(n):
  f,y,x=np.unravel_index(a.argmax(),a.shape);l.append('%04d@%d,%d=%.1f'%(fs[f+30-len(ar)],x*48+24,y*48+24,a[f,y,x]));a[:,max(0,y-2):y+3,max(0,x-2):x+3]=0
 return ' '.join(l)
for s,fs in groups.items():
 if not Path(idd(s)+'.npy').exists():continue
 x=np.load(idd(s)+'.npy').astype('float32')
 d=np.abs(x[:,0]-x[:,1]).mean(3)
 a=np.abs(np.diff(x,axis=0)).mean((2,3,4))
 print(s,'avg',np.round(d.mean(),2),'max',peaks(d,6))
 print('motion',np.round(a.mean(1),1),'KL maxdev %.2f'%(np.max(abs(a[:,0]-a[:,1]))))
 print('delta',peaks(abs(np.diff(d,axis=0)),4))
