# Port of column() emission/centroid only: what moves when one of two cells burns out.
import math
def puffs(roots,time):
    first=min(r[2] for r in roots);k=math.floor((time-first)/1.2);out=[]
    for i in range(40):
        idx=k-i
        if idx<0:break
        born=first+idx*1.2;t=time-born;a=[r for r in roots if r[2]<=born]
        fade=min(max(t/2.5,0),1)*min(max((48-t)/19,0),1)
        if a and fade>0:out.append((round(born,3),sum(r[0] for r in a)/len(a),sum(r[1] for r in a)/len(a)))
    return out
A=(4,4,0.);B=(36,36,17.5)
for name,r in(('both alight',[A,B]),('first cell out',[B])):
    p=puffs(r,200.);print(name,len(p),p[:2])
