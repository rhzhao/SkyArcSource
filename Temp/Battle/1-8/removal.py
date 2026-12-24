import sys;sys.path.insert(0,'graphics/tools/kovik');sys.argv=['x','../base']
import registry237 as R, numpy as np, io, contextlib, zlib, struct, collections, csv
with contextlib.redirect_stdout(io.StringIO()): old,live,keys,ids,shapes,out,cells,blob=R.measure()
b=bytes(blob);o=8;box=collections.Counter();left=collections.Counter();spill=[];rows=[]
fz=zlib.decompress(open('graphics/assets/atlas152/fused.z','rb').read());q=0
def slab(w,t='<f4'):
    global q
    n,=struct.unpack_from('<I',fz,q);a=np.frombuffer(fz,t,n*w,q+4).reshape(n,w);q+=4+4*n*w;return a
V=slab(11);I=slab(1,'<u4');FS=slab(12);SC=slab(12);FL=slab(4);TR=slab(11);LI=slab(4);assert q==len(fz)
tri=V[I[:,0].reshape(-1,3)][:,:,:3];fc=tri.mean(1).astype(float);fg=R.terrain(fc[:,[0,2]]);up=tri[:,:,1].min(1)>fg+.6
fa=np.linalg.norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]),axis=1)/2
part=V[I[:,0].reshape(-1,3)[:,0],10]
base=collections.Counter();bk=collections.Counter()
for n,f in R.PACKS:
    p=R.Pack(n,f);nf,nr,ns,nl,nb=struct.unpack_from('<5I',b,o);o+=20
    runs=np.frombuffer(b,'<u4',nr*2,o).reshape(nr,2);o+=8*nr;own=np.repeat(runs[:,1],runs[:,0]).astype(int);assert len(own)==len(p.n)==nf
    tag=np.frombuffer(b,'<u4',ns,o);o+=4*(ns+nl+nb);box.update(tag.tolist())
    m=p.p.mean(1).astype(float);g=R.terrain(m[:,[0,2]]);un=(own==0)&(p.p[:,:,1].min(1)>g+.6)
    for k in live:
        if k[:2]!=n:continue
        v=np.vstack(shapes[k]);lo,hi=v.min(0),v.max(0)
        j=np.flatnonzero(un&(m[:,0]>lo[0])&(m[:,0]<hi[0])&(m[:,2]>lo[1])&(m[:,2]<hi[1]))
        if len(j): left[k]=int((R.signed(shapes[k],m[j][:,[0,2]])<-.05).sum())
        j=np.flatnonzero(up&(fc[:,0]>lo[0])&(fc[:,0]<hi[0])&(fc[:,2]>lo[1])&(fc[:,2]<hi[1]))
        if len(j):
            j=j[R.signed(shapes[k],fc[j][:,[0,2]])<-.3];base[k]=len(j);bk.update(np.round(part[j],2).tolist())
        for s in p.shells[tag==ids[k]]:
            c=np.array([[s[0]+s[6]*u*s[3]-s[7]*w*s[5],s[2]+s[7]*u*s[3]+s[6]*w*s[5]] for u,w in((1,1),(1,-1),(-1,1),(-1,-1))],float)
            d=R.signed(shapes[k],c).max()
            if d>2.5:spill.append((k,round(float(d),1)))
    inb=[(k,) for k in live if False]
    print(n,'boxes without an owner',int((tag==0).sum()),'of',ns,[p.shells[i][[0,1,2,3,4,5]].round(0).tolist() for i in np.flatnonzero(tag==0)[:3]])
dk=[k for k in live if ids[k]<=1571]
c=[box[ids[k]] for k in dk];print('destructible',len(dk),'boxes per building',collections.Counter(c));print('no box',[k for k in dk if not box[ids[k]]][:30])
print('unowned raised faces inside a footprint',sum(left[k] for k in dk),[(k,left[k]) for k in sorted(dk,key=lambda k:-left[k])[:12]])
print('boxes spilling >2.5 m',len(spill),spill[:12])
print('fused-map triangles raised inside destructible footprints',sum(base[k] for k in dk),'in',sum(base[k]>0 for k in dk),[(k,base[k]) for k in sorted(dk,key=lambda k:-base[k])[:10]],bk.most_common(8))
for nm,S in(('fused boxes',FS),('fused screens',SC)):
    h=[(k,S[i][:6].round(1).tolist()) for k in dk for i in np.flatnonzero((np.abs(S[:,0]-out[k]['center'][0])<60)&(np.abs(S[:,2]-out[k]['center'][1])<60)) if R.signed(shapes[k],S[i][None,[0,2]].astype(float))[0]<0]
    print(nm,len(S),'centred in a footprint',len(h),h[:8])
for k in('02-b9de108f74','04-df289f8e48'):print(k,'faces',len(out[k]['faces']),'boxes',box[ids[k]],'left',left[k],'fused',base[k],'material',R.material(live[k]),live[k]['materials'],'height',live[k]['height'],out[k]['top'].__round__(1))
print('material',collections.Counter(R.material(live[k]) for k in dk))
