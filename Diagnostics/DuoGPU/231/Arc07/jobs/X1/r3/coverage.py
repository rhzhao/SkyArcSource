"""Reproject original F geometry into a small CPU window. No Metal or build.
Two independent checks: D1's full facade CPU archive and the old X1 proxy.
"""
from auditlib import *

CTX=np.dtype([('page','u1'),('kind','u1'),('tag','i1'),('draw1','u1'),('first','<u4'),
              ('z','<f4'),('second','<f4'),('edge','<f4'),('sfirst','<u4'),
              ('spage','u1'),('stag','i1'),('hits','<u2'),('sz','<f4')])
assert CTX.itemsize==32
FIELDS='page first tag face draw layer v0 v1 v2'.split()
def projection(p,v):
    # Exact add order of the archived CPU projection. No FMA contraction.
    return (((p[...,0,None]*v[0]+p[...,1,None]*v[1])+p[...,2,None]*v[2])+v[3])
def broad(q):
    # Conservative rejection in homogeneous coordinates; add one pixel past window.
    x,y,z,w=q.astype('<f8').transpose(2,0,1)
    visible=~((w<z).all(1)|(z<0).all(1))
    visible&=~(((x+w)*768.<(X0-1)*w).all(1)|((x+w)*768.>(X0+W+1)*w).all(1))
    visible&=~(((w-y)*540.5<(Y0-1)*w).all(1)|((w-y)*540.5>(Y0+H+1)*w).all(1))
    return visible
def geometry_all():
    cmds=rows(R/'draws.csv')
    draws=[tuple(int(r[k]) for k in ('page','first_index','end_index','index_bytes')) for r in cmds]
    proof=json.loads(read(R/'proof.json'))['data']
    layers=[150,150,152,152,150,152,150,154]
    qmeta=np.frombuffer(read(R/'camera.f32'),'<f4')
    origin,vp=qmeta[:3],qmeta[6:].reshape(4,4)
    meta=[]; clip=[]; log=[]; pg0=0; ntri=0
    for layer,atlas in enumerate(layers,1):
        # Layer seven has no F 325 draws. Walk its headers to verify page numbering.
        p=G/f'assets/atlas{atlas}/{layer:02}.z'
        data=zlib.decompress(read(p))
        magic,nf,nv,ni=struct.unpack_from('<8sIII',data)
        assert magic==b'KOVIK005'
        b=np.frombuffer(data,'u1')
        at=20; seen=0; vertices=0; indices=0
        while seen<nf:
            pg0+=1
            starts=[]
            count=0
            while count<1000000 and seen<nf:
                n=data[at]
                assert n in (3,4) and data[at+1]<4
                starts.append(at)
                at+=6+12*n+12*int(24<=data[at+2]<=27)
                count+=n
                seen+=1
            vertices+=count
            starts=np.asarray(starts,dtype='<i4')
            size=b[starts]
            per_face=(size-2).astype('<i4')
            indices+=int(3*per_face.sum())
            if not any(pg==pg0 for pg,a,e,w in draws):continue
            # Recreate the submitted stream before geometric rejection.
            detail,tag=b[starts+1],b[starts+2]
            v0=np.cumsum(size,dtype='<i4')-size
            head=b[starts[:,None]+6+np.arange(12)].view('<f4')
            cell=np.floor(head[:,[0,2]]/np.float32(448.)).astype('<i4')
            order=np.lexsort((cell[:,1],cell[:,0],detail))
            fi=np.repeat(order,per_face[order])
            vb=v0[fi]
            side=np.zeros(len(vb),'<i4')
            side[1:]=vb[1:]==vb[:-1]
            width=2 if count<=65536 else 4
            idx=np.stack((vb,vb+1+side,vb+2+side),axis=1).astype('<u2' if width==2 else '<u4')
            if layer==6:assert sha(idx.tobytes())==proof['layer6'][str(pg0)]['original_indices_sha256']
            # Gather each source vertex once, in original vertex-buffer order.
            vf=np.repeat(np.arange(len(starts),dtype='<i4'),size)
            va=starts[vf]+6+12*(np.arange(count,dtype='<i4')-v0[vf])
            pos=b[va[:,None]+np.arange(12,dtype='<i4')].view('<f4')
            q=projection(pos-origin,vp)
            del pos,va,vf
            for j,(pg,a,e,w) in enumerate(draws):
                if pg!=pg0:continue
                assert w==width and count==int(cmds[j]['page_vertex_count'])
                lo,hi=a//3,e//3
                ntri+=hi-lo
                survivors=0
                for t in range(lo,hi,65536):
                    bound=min(hi,t+65536)
                    v=q[idx[t:bound]]
                    which=np.flatnonzero(broad(v))
                    if not len(which):continue
                    ti=which+t
                    face=fi[ti]
                    item=np.empty((len(ti),9),'<i4')
                    item[:,0],item[:,1],item[:,2],item[:,3]=pg,3*ti,tag[face],face+1
                    item[:,4],item[:,5],item[:,6:9]=j,layer,idx[ti]
                    meta.append(item);clip.append(v[which])
                    survivors+=len(ti)
                log.append((j,pg,layer,a,e,w,a*w,hi-lo,survivors,sha(idx[lo:hi].tobytes())))
            del q,idx
        assert (vertices,indices)==(nv,ni)
        del b,data
    assert len(log)==36 and ntri==6341445 and pg0==22
    m=np.concatenate(meta)
    q=np.concatenate(clip)
    assert len(m)==len(q)
    k=source(m[:,0],m[:,1])
    assert np.all(k[1:]>k[:-1])
    return m,q,log

def selection():
    # The selected cohort may contain quads whose second half misses the crop.
    s=sample()
    face=np.frombuffer(read(R/'faces.bin'),'<u4').reshape(T,8)
    key=source(face[:,0],face[:,1])
    tri,origin,eye,vp=geometry()
    q=projection(tri[:,:,3:6],vp.reshape(4,4))
    assert q.tobytes()==tri[:,:,6:].tobytes()
    return key,q,s

def screen(q):
    pts=q.astype('<f8')
    x,y,z,w=pts.transpose(2,0,1)
    assert (w>0).all()
    return np.stack(((1.+x/w)*768.,(1.-y/w)*540.5,z/w),axis=2)
def edge(a,b,c):
    return (b[:,0]-a[:,0])*(c[:,1]-a[:,1])-(b[:,1]-a[:,1])*(c[:,0]-a[:,0])
def positive(e,a,b):
    left=(b[:,1]<a[:,1])|((b[:,1]==a[:,1])&(b[:,0]>a[:,0]))
    return (e>0)|((e==0)&left)

def raster(q,snap):
    x,y,z,w=q.transpose(2,0,1)
    clipped=((np.abs(x)>w)|(np.abs(y)>w)|(z>w)|(z<0)).any(1)
    # The broad-phase survivors for this fixed ROI should be wholly in-frustum.
    assert not clipped.any(),int(clipped.sum())
    sc=screen(q)
    if snap:sc[:,:,:2]=np.rint(sc[:,:,:2]*256.)/256.
    area=edge(sc[:,0],sc[:,1],sc[:,2])
    rev=area<0
    sc[rev]=sc[rev][:,[1,0,2]]
    lo=np.maximum(np.ceil(sc[:,:,:2].min(1)-.5).astype('i4'),[X0,Y0])
    hi=np.minimum(np.floor(sc[:,:,:2].max(1)-.5).astype('i4'),[X0+W-1,Y0+H-1])
    size=np.maximum(hi-lo+1,0)
    n=size.prod(axis=1)
    n[area==0]=0
    t=np.repeat(np.arange(len(q),dtype='i4'),n)
    j=np.arange(len(t))-(np.cumsum(n)-n)[t]
    px,py=lo[t,0]+j%size[t,0],lo[t,1]+j//size[t,0]
    p=np.stack((px+.5,py+.5),axis=1)
    a,b,c=sc[t,0],sc[t,1],sc[t,2]
    u,v,w=edge(b,c,p),edge(c,a,p),edge(a,b,p)
    inside=positive(u,b,c)&positive(v,c,a)&positive(w,a,b)
    it=t[inside]
    z=(((u*a[:,2]+v*b[:,2])+w*c[:,2])[inside]/np.abs(area[it])).astype('<f4')
    pixel=((py-Y0)*W+(px-X0))[inside]
    return it,pixel,z

def archive():
    full=np.frombuffer(zlib.decompress(read(D1/'context-325.z')),CTX).reshape(1081,1536)
    return full[Y0:Y0+H,X0:X0+W].copy().reshape(NS)

def visible(index,pixel,z):
    # Reverse Z, equal depth chooses later primitive. Preserve no-hit slots as -1.
    best=np.zeros(NS,'<f4')
    np.maximum.at(best,pixel,z)
    ok=best[pixel]==z
    win=np.full(NS,-1,'<i4')
    np.maximum.at(win,pixel[ok],index[ok])
    return win,best

def counts(a):
    return {int(x):int(n) for x,n in zip(*np.unique(a,return_counts=True))}
def group_by_pixel(t,p,z):
    # All hit rows sorted front-to-back, later primitive first at equal depth.
    order=np.lexsort((-t,-z,p))
    groups=np.bincount(p,minlength=NS)
    start=np.cumsum(groups)-groups
    rank=np.arange(len(t))-start[p[order]]
    return order,groups,start,rank
def xys(i):
    return dict(x=int(i%W+X0),y=int(i//W+Y0))
def point(m,index,depth):
    if index<0:return None
    return dict(**{k:int(a) for k,a in zip(FIELDS,m[index])},depth_bits=f'{np.float32(depth).view("u4"):08x}',
                view_w_approx=float(np.float32(.55)/depth))
def select_stats(m,t,p,z,win):
    # Unique original face identity is page + source face index, not a building.
    face=m[:,0].astype('i8')*1000001+m[:,3]
    triple=np.unique(p.astype('i8')*100000000+face[t])
    nf=np.bincount(triple//100000000,minlength=NS)
    pages=np.unique((triple//100000000)*256+(triple%100000000)//1000001)
    npage=np.bincount(pages//256,minlength=NS)
    top=win[p]
    assert (top>=0).all()
    same=(m[t,0]==m[top,0])&(face[t]!=face[top])
    same_tag=same&(m[t,2]==m[top,2])
    tie=(np.bincount(p,minlength=NS)>nf)
    return dict(submitted_fragment_rows=len(t),covered_pixels=int((nf>0).sum()),contributing_triangles=len(np.unique(t)),
                winning_triangles=len(np.unique(win[win>=0])),max_distinct_faces=int(nf.max()),distinct_face_counts=counts(nf),
                pixels_with_multiple_original_faces=int((nf>=2).sum()),
                pixels_with_face_covering_twice=int(tie.sum()),
                any_page_contains_multiple_distinct_faces=int((nf>npage).sum()),
                visible_page_includes_another_face=len(np.unique(p[same])),
                visible_page_includes_another_face_same_tag=len(np.unique(p[same_tag])),
                pixels_with_more_than_one_page=int((npage>=2).sum())),nf,npage

def analyze(snap,m,q,key,selected,qs,s,ref,proxy,hardware,branch):
    t,p,z=raster(q,snap)
    win,depth=visible(t,p,z)
    assert (win>=0).all()
    full=key[win]
    pref='s' if snap else ''
    assert np.array_equal(full,source(ref[pref+'page'],ref[pref+'first']))
    assert np.array_equal(m[win,2],ref[pref+'tag'])
    assert depth.tobytes()==ref[pref+'z'].tobytes()
    order,ng,at,rank=group_by_pixel(t,p,z)
    assert np.array_equal(t[order[at]],win)
    second=np.full(NS,-1,'i4')
    runner=np.zeros(NS,'<f4')
    more=ng>1
    second[more]=t[order[at[more]+1]]
    runner[more]=z[order[at[more]+1]]
    if not snap:
        assert runner.tobytes()==ref['second'].tobytes()
        assert np.array_equal(m[win,4]+1,ref['draw1'])
        assert np.array_equal(ng,ref['hits'])
    keep=np.isin(key,selected)
    take=keep[t]
    sw,sd=visible(t[take],p[take],z[take])
    sub=np.where(sw>=0,key[sw],0)
    # Independently rasterize every selected source triangle including any unfiltered quad half.
    ts,ps,zs=raster(qs,snap)
    assert np.array_equal(selected[ts],key[t[take]])
    assert np.array_equal(ps,p[take]) and zs.tobytes()==z[take].tobytes()
    chosen=np.bincount(ps,minlength=NS)
    others=ng-chosen
    missed=~keep[win]
    hole=(sw<0)
    hidden=missed&~hole
    same=hidden&(m[win,0]==m[sw,0])
    cross=hidden&~same
    assert np.array_equal(missed,full!=sub) and (depth[~missed]==sd[~missed]).all()
    assert np.all(depth>=sd)
    assert not (np.isin(m[win,2],[0,33,40,43,44])&missed).any()
    full_stats,nf,npages=select_stats(m,t,p,z,win)
    sub_stats,snf,snpages=select_stats(m,t[take],p[take],z[take],sw)
    flags=np.select([hole,same,cross],[1,2,3],default=0)
    assert np.array_equal(flags!=0,missed)
    tags={}
    for tag in np.unique(m[win,2][missed]):
        ind=m[win,2]==tag
        tags[int(tag)]=dict(total=int(ind.sum()),empty=int((ind&hole).sum()),wrong_behind=int((ind&hidden).sum()),
                            same_page_behind=int((ind&same).sum()),different_page_behind=int((ind&cross).sum()))
    def witness(i):
        return dict(**xys(i),all_facades=point(m,win[i],depth[i]),selected=point(m,sw[i],sd[i]),
                    next_facade=point(m,second[i],runner[i]),row_count=int(ng[i]),face_count=int(nf[i]),page_count=int(npages[i]))
    examples={k:witness(np.flatnonzero(mask)[0]) for k,mask in [('empty',hole),('same',same),('cross',cross)] if mask.any()}
    examples['most_faces']=witness(nf.argmax())
    for name,(x,y) in [('r2_counterexample',(748,642)),('split_left',(806,650)),('split_right',(807,650))]:
        i=(y-Y0)*W+x-X0
        examples[name]=witness(i)
        assert full[i]==sub[i]==hardware[i]
    def diff(a,b):
        return dict(key_changes=int((a!=b).sum()),coverage_changes=int(((a==0)!=(b==0)).sum()))
    # Count wrong page ownership separately from same page ownership and missed tags.
    summary=dict(full=full_stats,selected=sub_stats,all_vs_D1_mismatch=dict(key=0,depth=0,tag=0),
                 coverage_rows_outside_selection=int((~take).sum()),pixels_with_any_omission=int((others>0).sum()),
                 pixels_with_omitted_behind_kept_winner=int(((others>0)&~missed).sum()),
                 all_winner_in_selection=int((~missed).sum()),omitted_front=int(missed.sum()),uncovered=int(hole.sum()),
                 wrong_behind=int(hidden.sum()),wrong_behind_same_page=int(same.sum()),wrong_behind_cross_page=int(cross.sum()),
                 top_depth_ties=int((depth==runner).sum()),hidden_equal_depth=int((hidden&(depth==sd)).sum()),
                 all_front_pages=counts(m[win,0]),all_front_tags=counts(m[win,2]),omitted_front_tags=tags,
                 missing_front_by_page=counts(m[win[missed],0]),missing_front_triangles=len(np.unique(full[missed])),
                 original_proxy_cpu_vs_selected=diff(proxy,sub),r2_hardware_proxy_vs_selected=diff(hardware,sub),
                 r2_hardware_proxy_vs_all=diff(hardware,full),
                 branch_counterexample_on_matching_full_source=int((branch&(full==hardware)).sum()),
                 branch_counterexample_on_nonmatching_full_source=int((branch&(full!=hardware)).sum()),examples=examples)
    records=dict(win=win,depth=depth,sub=sub,full=full,sw=sw,sd=sd,runner=runner,second=second,ng=ng,chosen=chosen,
                 others=others,nf=nf,npages=npages,snf=snf,snpages=snpages,flags=flags,hits=np.bincount(t,minlength=len(m)),
                 wins=np.bincount(win,minlength=len(m)),subwins=np.bincount(sw[sw>=0],minlength=len(m)))
    if not snap:
        def stacks():
            for i,r in zip(order,rank):
                j=p[i]
                yield (j%W+X0,j//W+Y0,int(r),f'{key[t[i]]:08x}',f'{z[i].view("u4"):08x}',int(take[i]))
        put('stack.csv.gz',csvdata('x y rank0 key_hex depth_hex selected',stacks(),True))
    return summary,records

def tables(reg,snap,key,m,selected,proxy,hardware,branch):
    def pixels():
        for i in range(NS):
            row=[i%W+X0,i//W+Y0]
            for a in (reg,snap):
                win,sub,runner=a['win'][i],a['sw'][i],a['second'][i]
                row.extend([int(a['flags'][i]),f'{key[win]:08x}',int(m[win,2]),f'{a["depth"][i].view("u4"):08x}',
                            f'{a["sub"][i]:08x}',int(m[sub,2]) if sub>=0 else '',f'{a["sd"][i].view("u4"):08x}',
                            f'{key[runner]:08x}' if runner>=0 else '00000000',f'{a["runner"][i].view("u4"):08x}'])
                row.extend(int(a[k][i]) for k in ('ng','chosen','others','nf','npages','snf','snpages'))
            row.extend([f'{proxy[i]:08x}',f'{hardware[i]:08x}',int(branch[i])])
            yield row
    common='status all_key_hex all_tag all_z_hex selected_key_hex selected_tag selected_z_hex runner_key_hex runner_z_hex hits selected_hits other_hits faces pages selected_faces selected_pages'
    header='x y '+common+' '+' '.join('snap_'+k for k in common.split())+' r1_cpu_hex r2_hardware_hex r2_branch_changed'
    put('pixels.csv.gz',csvdata(header,pixels(),True))
    keep=np.isin(key,selected)
    def candidates():
        for i in np.flatnonzero((reg['hits']+snap['hits'])>0):
            yield (f'{key[i]:08x}',*m[i].tolist(),int(keep[i]),*(int(a[k][i]) for a in (reg,snap) for k in ('hits','wins','subwins')))
    put('sources.csv.gz',csvdata('key_hex page first_index tag face1 draw0 layer i0 i1 i2 selected hits winners selected_winners snap_hits snap_winners snap_selected_winners',candidates(),True))

def run():
    m,q,log=geometry_all()
    key=source(m[:,0],m[:,1])
    selected,qs,s=selection()
    matches=np.isin(key,selected)
    tid=np.searchsorted(selected,key[matches])
    assert qs[tid].tobytes()==q[matches].tobytes()
    assert np.array_equal(s['face'][tid+1],m[matches,3]) and np.array_equal(s['tag'][tid+1],m[matches,2])
    assert np.array_equal(s['vertex'][tid+1],m[matches,6:9])
    archive325=archive()
    h=readback('direct0','record')[:,0]
    changed=readback('direct0','detail')[:,2]!=readback('bc3','detail')[:,2]
    assert changed.sum()==1287 and np.count_nonzero(h)==9781
    r1,_=visible(s['tid'],s['y']*W+s['x'],s['z'])
    proxy=np.where(r1>=0,np.r_[np.uint32(0),selected][r1],0)
    stats=dict(registered_window=[X0,Y0,X0+W,Y0+H],original_commands=len(log),
               triangles_before_culling=sum(r[7] for r in log),broad_candidates=len(key),broad_pages=counts(m[:,0]),
               selected_count=len(selected),selected_outside_broad=int((~np.isin(selected,key)).sum()),
               r1_vs_r2_proxy_source=int((proxy!=h).sum()))
    for snap,prefix in [(False,'unsnapped'),(True,'snap256')]:
        summary,tableset=analyze(snap,m,q,key,selected,qs,s,archive325,proxy,h,changed)
        stats[prefix]=summary
        if snap:sn=tableset
        else:re=tableset
    stats['raster_sensitivity']={name:int((re[k]!=sn[k]).sum()) for k,name in [('full','all_key'),('sub','selected_key'),('flags','omission_class'),('depth','all_depth'),('sd','selected_depth'),('ng','total_hits')]}
    for k in ('full','sub','flags'):
        stats['raster_sensitivity'][k+'_examples']=triplet(re[k]!=sn[k])
    tables(re,sn,key,m,selected,proxy,h,changed)
    put('draw_indices.csv',csvdata('draw0 page layer first_index end_index index_bytes first_byte triangles broad_candidates draw_index_sha256',log))
    done('coverage.json',stats)
if __name__=='__main__':run()
