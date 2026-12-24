from geometry import *
for group in [(5,0,81170),(4,0,110000),(7,0,145000),(4,300000,400000)]:
 a,ids,c,n=load(*group)
 # Canonicalize triangle by position lexicographically.
 idx=np.lexsort((a[:,:,2],a[:,:,1],a[:,:,0]),axis=1)
 z=np.take_along_axis(a,idx[:,:,None],axis=1).reshape(-1,9)
 si=np.lexsort(z.T)
 same=np.flatnonzero((z[si[1:]]==z[si[:-1]]).all(axis=1))
 diff=[(si[i],si[i+1]) for i in same if ids[si[i],2]!=ids[si[i+1],2] or (c[si[i]]!=c[si[i+1]]).any()]
 print(group,len(same),len(diff))
 for i,j in diff[:2]:
    print(ids[i],c[i],ids[j],c[j],a[i])
