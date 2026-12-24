from scan import *
for k,frames in groups.items():
 a=np.array([np.asarray([np.asarray(Image.fromarray(im).convert('L')) for im in np.load(f'{k}-frame-{n:04}.npz')['thumb']]) for n in frames])
 a=a[:,:,:500,:710].reshape(30,2,50,10,71,10).mean((3,5))
 b=np.diff(a,axis=0)
 step=np.abs(b.mean((2,3)))
 pulse=(b[1:]-b[:-1])/2
 def top(m):
  idx=np.unravel_index(abs(m).argmax(),m.shape)
  return (idx[0]+min(frames)+1,idx[2]*40,idx[1]*40,round(float(m[idx]),2))
 print(k,'steps',np.round(step.max(0),3),'diff step',top(b[:,0]-b[:,1]),'diff pulse',top(pulse[:,0]-pulse[:,1]),'both',top(pulse.mean(1)))
