# Where is the real wall on the ray through the centre of a 2-13 scar?
# Uses the 1.5 m roof grid: outermost cell in that column taller than the scar centre.
import csv,struct,statistics as st
R='/Volumes/SkyArcStorage/Workspace/SkyArcBattle/2-13/crates/sky-world/src/battle/registry/'
roofs=open(R+'roofs.bin','rb').read()
inside=float_=none=ok=0; deep=[]; sample={}
for r in csv.DictReader(open(R+'registry.csv')):
    if r['state']=='retired': continue
    hx,h,hz,rx,rz=[float(r[k]) for k in('hx','height','hz','reach_x','reach_z')]; nx,nz,o=int(r['nx']),int(r['nz']),int(r['offset'])
    roof=lambda i,j: struct.unpack_from('<H',roofs,2*(o+j*nx+i))[0]*.01
    for side in range(4):
        zside=side%2==0; sign=1 if side<2 else -1
        n=nz if zside else nx; reach=rz if zside else rx; half=hz if zside else hx; mid=(nx if zside else nz)//2
        size=2*reach/n; edge=None
        for k in (range(n-1,-1,-1) if sign>0 else range(n)):
            v=roof(mid,k) if zside else roof(k,mid)
            if v>h/2:
                edge=(k+1)*size-reach if sign>0 else reach-k*size; break
        if edge is None: none+=1; gap=None
        else:
            gap=edge-(half+.1)
            if gap>size: inside+=1; deep.append(gap)
            elif gap<-size-.5: float_+=1
            else: ok+=1
        if r['id'] in('29','74','1572','1573','1574'): sample.setdefault(r['id'],[]).append(None if gap is None else round(gap,2))
t=inside+float_+none+ok
print('sides',t,'near wall',ok,'buried more than a cell',inside,'in front of the wall by >2 m',float_,'no wall at that height',none)
print('buried median',round(st.median(deep),2) if deep else None); print(sample)
