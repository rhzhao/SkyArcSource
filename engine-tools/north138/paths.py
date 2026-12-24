from pathlib import Path
import json,math,heapq,functools
import numpy as np
D=Path(__file__).parent
a,w=[np.fromfile(D/n,'<f4').reshape(3073,-1) for n in ('base','water')]
@functools.lru_cache(None)
def course(start,end):
    def dist(x,y):return math.hypot(x-end[0],y-end[1])
    cost={start:0}
    prev={}
    queue=[(0,0,start)]
    while queue:
        _,g,p=heapq.heappop(queue)
        if p==end:break
        if g>cost[p]:continue
        for i in (-1,0,1):
            for j in (-1,0,1):
                x,y=p[0]+i,p[1]+j
                if not (1480<=x<=1850 and 1205<=y<=1575 and a[y,x]<0):continue
                new=g+math.hypot(i,j)*(1+0.4/(.5-float(a[y,x])))
                if new>=cost.get((x,y),math.inf):continue
                cost[x,y]=new
                prev[x,y]=p
                heapq.heappush(queue,(new+dist(x,y),new,(x,y)))
    pts=[end]
    while pts[-1]!=start:pts.append(prev[pts[-1]])
    pts.reverse()
    steps=[pts[0]]
    i=0
    while i<len(pts)-1:
        for j in range(len(pts)-1,i,-1):
            x,y=np.rint(np.linspace(pts[i],pts[j],1024)).astype(int).T
            if j==i+1 or np.all(a[y,x]<0):
                steps.append(pts[j]);i=j;break
    return steps
def fix_routes(q):
    for period in q['periods']:
        for m in period['regional']['industries']:
            if (m['x'],m['y'])==(1825,2860):m.update(x=1820)
            if (m['x'],m['y'])==(1915,355):m.update(x=1919,y=347)
        for r in period['local']['ferries']:
            start,end=map(tuple,(r['pts'][0],r['pts'][-1]))
            if start==(1636,1536):start=(1645,1556)
            if end==(1550,1430):end=(1548,1432)
            r['pts']=course(start,end)
        for marker in period["local"]["markers"]:
            x,y=marker['x'],marker['y']
            assert a[y,x]>w[y,x],marker
        for bridge in period['local']['bridges']:
            assert all(a[y,x]>w[y,x] for x,y in bridge['pts']),bridge
    print('Verified land markers and bridge abutments across all 14 periods,',course.cache_info().currsize,'ferry routes')
