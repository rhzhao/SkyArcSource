"""Totals of a hierarchy: total.py dirs.."""
import sys;d=sys.argv[1:];sys.argv=['x']
from pick import *
for n in d:
    T=[0,0,0];lv={}
    for i in range(23):
        P=load(R+'data/'+n,i);T[0]+=len(P.t);T[1]+=len(P.c)
        for l in np.unique(P.c[:,16]): lv[int(l)]=lv.get(int(l),0)+int(P.c[P.c[:,16]==l,15].sum())
    print(n,'triangles all levels',T[0],'clusters',T[1],'by level',[lv[k] for k in sorted(lv)][:7])
