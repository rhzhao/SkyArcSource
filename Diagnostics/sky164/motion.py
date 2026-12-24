import sys,csv,numpy as np
for fn in sys.argv[1:]:
 a=np.loadtxt(fn,delimiter=',',skiprows=1)
 for view in np.unique(a[:,0]):
  m=a[a[:,0]==view]
  r=m[m[:,1]>=60];t=np.diff(r[:,3])*1000;enc=r[1:,4]
  print(fn,int(view),len(t),'spacing avg/50/95',*[round(i,3) for i in (t.mean(),*np.percentile(t,[50,95]))], 'CPU 50/95',np.round(np.percentile(enc,[50,95]),3), 'MiB first/max/last', np.round(np.array([m[1,5],m[:,5].max(),m[-1,5]])/2**20,1),'travel',round(np.linalg.norm(m[0,6:]-m[-1,6:])))
