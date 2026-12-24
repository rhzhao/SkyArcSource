"""Same vertical drops as weapons.rs::registered, against the drawn triangles. Run from the 1-8 root."""
import sys;sys.path.insert(0,'/Volumes/SkyArcStorage/Diagnostics/Battle/1-8')
from rays import *
for k in('02-cec5ec348d','04-024593f054','06-f5603b1702'):
    b=out[k];c=np.array([b['center'][0],b['base']+b['body']/2,b['center'][1]]);w,t=shoot(c+[0,900,0],c,True);a,_=shoot(c+[0,900,0],c,False)
    print(ids[k],k,'triangle owner',w,'nearest of all geometry',a,'roof y',round(c[1]+900*(1-t),2))
