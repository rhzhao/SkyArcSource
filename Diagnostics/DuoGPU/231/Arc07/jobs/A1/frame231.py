"""Rebuild parent masks from the logged Arc07 pose, independently compare the
six 231 counters. The replay can never make an excluded flight eligible."""
import csv,math,numpy as np
from routes import *
from fountain import unit,A,recon
from package231 import D,SHADERS
from collections import Counter
import json,zlib
TS=[t for p in pages for t in tiles[p]]
centres=np.array([[float(t[k]) for k in ('cx','cy','cz')] for t in TS],np.float32).astype(float)
radii=np.array([t['radius'] for t in TS],np.float32).astype(float)
reach=np.array([t['reach'] for t in TS],np.float32).astype(float)
def cull(p,eye):
    f=unit(p-eye); x=unit(np.cross(f,[0,1.,0.])); y=np.cross(x,f)
    ty=math.tan(math.radians(39)/2);tx=ty*A
    sides=np.array([unit(tx*f+x),unit(tx*f-x),unit(ty*f+y),unit(ty*f-y)])
    c=centres-eye
    slack=np.minimum((c@sides.T).min(axis=1),reach-np.linalg.norm(c,axis=1))+radii
    return np.flatnonzero(slack>=0),float(np.min(abs(slack)))
def ranges(sel):
    parent=[];half=[]
    full_tri=half_tri=nh=0
    for it in sel:
        t=TS[it]
        j,p,a,b=(int(t[k]) for k in ('tile','page','first_index','end_index'))
        def push(seq):
            if seq and seq[-1][0]==p and seq[-1][2]==a:
                seq[-1]=(p,seq[-1][1],b)
            else: seq.append((p,a,b))
        push(parent);full_tri+=(b-a)//3
        if (j^(j>>3))&1==0:
            push(half);half_tri+=(b-a)//3;nh+=1
    return parent,(len(sel),full_tri,len(parent),nh,half_tri,len(half))
FIELDS=['face_tiles','face_tris','face_draws','half_face_tiles','half_face_tris','half_face_draws']
def test_matching():
    orow=list(csv.reader((D1/'poses.csv').open()))
    nr=rows(D/'runs/01-f/data/nora.csv');fl=rows(D/'runs/01-f/data/flight.csv');rr=rows(D/'runs/01-f/data/route218.csv')
    for exact in (False,True):
        diffs=[]
        for serial,(row,ref) in enumerate(zip(orow,parents.values())):
            s=int(row[0])
            p,e=recon(s) if exact else (np.array(row[3:6],float),np.array(row[6:9],float))
            mask,dist=cull(p,e)
            if ranges(mask)[0]!=parents[s]: diffs.append((s,dist))
        print('old',exact,len(diffs),diffs[:6])
        diffs=[];delta=[]
        for a,b,c in zip(nr,fl,rr):
            s=int(a['serial'])
            time=float(a['t'])
            p,e=np.array([b[k] for k in ('x','y','z')],float),np.array([a[k] for k in ('cx','cy','cz')],float)
            pp,ee=recon(round((time+2)*120)/4+1)
            delta.append(float(max(np.max(np.abs(e-ee)),np.max(np.abs(p-pp)))))
            mask,dist=cull(pp,ee) if exact else cull(p,e)
            if ranges(mask)[1]!=tuple(int(c[k]) for k in FIELDS): diffs.append((s,dist))
        print('new',exact,len(diffs),diffs[:6],'max position',max(delta))
if __name__=='__main__': test_matching()
