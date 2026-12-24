import zlib,struct,sys,time
import numpy as np
A='/Volumes/SkyArcStorage/Workspace/SkyArcBattle/base/graphics/assets/'
for n,d in [('01','atlas150'),('02','atlas150'),('03','atlas152'),('04','atlas152'),('05','atlas150'),('06','atlas152'),('07','atlas150'),('08','atlas154')]:
    t=time.time()
    b=zlib.decompress(open(A+d+'/'+n+'.z','rb').read())
    f,v,i=struct.unpack_from('<III',b,8)
    o=20;off=np.empty(f,np.int64)
    for j in range(f):
        off[j]=o
        o+=6+12*b[o]+(12 if 24<=b[o+2]<=27 else 0)
    c=[]
    for w in (12,4,9):
        k,=struct.unpack_from('<I',b,o);c.append(k);o+=4+4*w*k
    print(n,len(b),f,v,'shells/lamps/trees',c,o==len(b),round(time.time()-t,1),flush=True)
