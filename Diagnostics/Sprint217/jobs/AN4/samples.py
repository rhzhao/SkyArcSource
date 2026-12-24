"""Repeatable sparse probes, with support geometry only. No GPU, no image."""
from geometry import *
import hashlib,json
from itertools import permutations
f=np.float32
def direct(a,o,r,lower,upper):
    # Independent plane solve and barycentric acceptance, no spatial culling.
    result=[]
    for start in range(0,len(a),8192):
        q=a[start:start+8192]
        a0=q[:,0]; u=q[:,1]-a0; v=q[:,2]-a0
        dot=lambda x,y:np.einsum('ij,ij->i',x,y)
        n=np.cross(u,v)
        det=np.einsum('ij,j->i',n,r)
        with np.errstate(divide='ignore',invalid='ignore'):
            t=dot(n,a0-o)/det
        valid=np.flatnonzero((abs(det)>1e-10)&(t>=lower)&(t<=upper))
        if len(valid)==0:continue
        w=o+t[valid,None]*r-a0[valid]
        x=dot(n[valid],np.cross(w,v[valid]))
        y=dot(n[valid],np.cross(u[valid],w))
        ok=(x>=0)&(y>=0)&(x+y<=dot(n[valid],n[valid]))
        result.extend((float(f(t[i])),start+int(i)) for i in valid[ok])
    return sorted(result)

def source(i,start,stop):
    a,ids,c,n=load(i,start,stop)
    return a,np.c_[np.full(len(ids),i),ids],c,n

def inspect(groups,tests):
    data=[source(*g) for g in groups]
    a,ids,c,n=[np.concatenate(rows) for rows in zip(*data)]
    del data
    trace=tracer(a)
    def key(j):
        layer,face,tri,k=ids[j]
        # All selected faces precede the first 1,000,000 vertex flush; detail 0.
        return (int(layer),int(a[j,0,0]//448),int(a[j,0,2]//448),int(face),int(tri))
    for leg,i,face,tri in tests:
        j,=np.flatnonzero(np.all(ids[:,:3]==[i,face,tri],axis=1))
        eye,uv=setup(leg)
        p,v,d,o,r,reach,hits=shoot(eye,uv,a,ids,n,trace,j)
        assert d<3200 and ids[j,3] in (32,37,63)
        assert max(abs(uv(p)[:2]))<1 and uv(p)[2]>.55
        primary_hits=direct(a,eye,v,.55,d-.002)
        assert primary_hits==trace(eye,v,.55,d-.002)
        assert hits and hits==direct(a,o,r,.11,reach)
        hits=sorted(hits,key=lambda p:(p[0], key(p[1])))
        def info(hit):
            t,h=hit
            return dict(t=t,layer_face_tri_material=ids[h].tolist(),rgb8=c[h].tolist(),xyz=a[h].tolist(),
                        point_ndc_depth=uv(o+r*t).tolist(),triangle_x_ndc=uv(a[h])[:,0].tolist())
        pair=f'{leg+14:02d}/{leg:02d}'
        result=dict(pair=pair,scope=groups,retained_triangles=len(a),receiver=ids[j].tolist(),
                    receiver_xyz=a[j].tolist(),eye=eye.tolist(),receiver_ndc_depth=uv(p).tolist(),
                    eye_distance=d,reach=reach,origin=o.tolist(),direction=r.tolist(),
                    primary_blockers_in_subset=[(t,ids[h].tolist()) for t,h in primary_hits],
                    candidate_hits=list(map(info,hits)),B_narrow=sum(t<=float(f(f(hits[0][0])+f(.002))) for t,h in hits),
                    RQR_full=len(hits))
        if leg==6:
            assert ids[hits[0][1],:3].tolist()==[7,143312,1] and max(uv(a[hits[0][1]])[:,0]) < -1
            assert not primary_hits
        if leg==13:
            assert not primary_hits and [ids[h,:3].tolist() for t,h in hits]==[[5,26020,1],[5,25808,0],[5,18767,1]]
            assert uv(o+r*hits[-1][0])[0]<-1
        if leg==7 and face==23361:
            assert primary_hits and uv(o+r*hits[0][0])[0]<-1
        if leg==7 and face==70054: assert not primary_hits
        print(pair,ids[j].tolist(),'primary blockers',len(primary_hits),'subset B narrow / full',result['B_narrow'],len(hits), 't, NDC x',[(round(t,6),round(uv(o+r*t)[0].item(),5)) for t,h in hits])
        # Follow the same surface point at the frozen motion offsets. No
        # raster pixel correspondence or temporal accumulation is assumed.
        frames=[]
        for offset in range(-8,8):
            ey,project=setup(leg,offset/30)
            pt,view,d0,orig,ray,cap,hh=shoot(ey,project,a,ids,n,trace,j)
            hh.sort(key=lambda pair:(pair[0],key(pair[1])))
            blocks=trace(ey,view,.55,d0-.002)
            screen=project(pt)
            assert np.max(np.abs(screen[:2]))<1 and screen[2]>.55
            assert d0<3200
            frames.append(dict(frame_offset=offset,near_blockers=len(blocks),
                primary_ndc=screen.tolist(),full=len(hh),cap=cap,ray_y=float(ray[1]),
                candidates=[(t,key(k)) for t,k in hh],
                narrow=sum(t<=float(f(f(hh[0][0])+f(.002))) for t,k in hh),
                winner=ids[hh[0][1]].tolist() if hh else None,
                winner_ndc=project(orig+ray*hh[0][0]).tolist() if hh else None,
                t=hh[0][0] if hh else None))
        result['static_surface_motion']=frames
        usable=[i for i in frames if i['near_blockers']==0]
        outside=[i for i in usable if i['winner'] and abs(i['winner_ndc'][0])>1]
        print('  frames without nearer subset primary / outside first candidates',len(usable),len(outside))
        yield result

def tie():
    # The order derives from layer, detail, page, spatial bin and source order.
    pair=[(j,k,list(rgb),np.array(p).reshape(3,3)) for j,k,rgb,p in scan(7,52770,52804) if j in (52770,52803)]
    a=np.array([item[-1] for item in pair])
    assert len(a)==2 and sorted(map(tuple,a[0]))==sorted(map(tuple,a[1]))
    assert np.array_equal(np.floor(a[0,0,[0,2]]/448),np.floor(a[1,0,[0,2]]/448))
    n=unit(np.cross(a[:,1]-a[:,0],a[:,2]-a[:,0]))
    assert np.all(n==[0.,1.,0.]) and [item[1] for item in pair]==[0,6]
    # Constructed ray into the real shared interior. Both arithmetic paths use
    # finite f32. There is no claim that Metal uses either particular formula.
    h=f(a[0,0,1]); dy=f(.12); y=f(85.)
    d0=(y-h)/dy; dq=(y-h)*(f(1)/dy)
    assert np.nextafter(d0,f(np.inf))==dq
    r=np.array([-np.sqrt(f(1)-dy*dy),-dy,f(0)])
    o=np.array([f(1959.82)-r[0]*d0,y,f(-2126)])
    eye,uv=setup(6)
    assert max(abs(uv(o)[:2]))<1 and (uv(a[0])[:,0]<-1).all()
    assert direct(a,o.astype(float),r.astype(float),.11,500)==[(float(d0),0),(float(d0),1)]
    bseed=(float(d0),52803)
    q=[(float(dq),52770),(float(dq),52803)]
    assert all(min([bseed]+list(u))==bseed and min(u)==q[0] for u in permutations(q))
    assert all(min([q[1]]+list(u))==q[0] and min(u)==q[0] for u in permutations(q))
    # Encode +Y in the two low octahedral bytes, both valid. Evaluate only
    # the roof branch of building_light in real arithmetic at f32 inputs.
    x=128*.007843138-1.; ny=255*.007843138-1.
    norm=unit(np.array([1-abs(ny),1-abs(x),1-abs(x)-abs(ny)]))
    assert norm[1]>.5
    def shade(i,t,w,sun):
        rgb=(np.array(pair[i][2])/255.)**2
        nl=max(0.,unit(np.array(sun))@norm)
        color=(1-w)*np.array([1.,.592,.303])+w*np.array([1.05,.959,.833])
        horizon=(1-w)*np.array([.49,.339,.241])+w*np.array([.399,.528,.682])
        wall=rgb*(np.array([.135,.167,.215])+.95*nl*color)
        roof=.49*wall+.51*np.array([.21,.236,.247])*(.29+.69*nl)
        haze=math.exp(-t*.00075)
        return horizon*(1-haze)+roof*haze
    delta={}
    for name,w,sun in [('day',1.,[.63,.92,.42]),('dusk',.24,[-.46,.162,-1.])]:
        x=shade(1,d0.item(),w,sun); yq=shade(0,dq.item(),w,sun)
        delta[name]=dict(B=x.tolist(),RQR=yq.tolist(),max_abs=float(max(abs(x-yq))))
    print('Constructed ray, frozen same-depth pair. B',bseed,'RQR',q[0],'max |building_light delta|',{x:delta[x]['max_abs'] for x in delta})
    return dict(faces=[dict(source=j,k=k,rgb8=c,xyz=p.tolist()) for j,k,c,p in pair],
                synthetic_origin=o.tolist(),synthetic_direction=r.tolist(),origin_ndc=uv(o).tolist(),
                contact_ndc=uv(o+r*d0).tolist(),direct_division=float(d0),reciprocal_multiply=float(dq),
                cpu_only_conditional_B=bseed,cpu_only_conditional_RQR=q[0],conditional_building_light=delta)
if __name__=='__main__':
    rows=list(inspect([(5,0,81170),(7,0,145000)],[(13,5,26354,0),(6,5,3890,1)]))
    rows.extend(inspect([(4,0,110000),(3,0,68273)],[(7,4,70054,0),(7,4,23361,0)]))
    digests={}
    for i,atlas in [(3,152),(4,152),(5,150),(7,150)]:
        path=F/f'graphics/assets/atlas{atlas}/{i:02d}.z'
        digests[str(path.relative_to(F))]=hashlib.sha256(path.read_bytes()).hexdigest()
    Path(__file__).with_name('samples.json').write_text(json.dumps(dict(assets=digests,probes=rows,tie=tie()),indent=2,allow_nan=False)+'\n')
