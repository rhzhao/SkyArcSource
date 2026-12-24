"""D1 local projection and positive controls. Integer top-left rasterizer in 1/512 px
units (original endpoints snap to 1/256). No Metal calls. X1 shader proxy is reused
only after independently checking the full X1 sample, perspective and derivative math."""
from replay import *
sys.path.insert(0,str(X))
import fixture as fx
F=np.float32
S=512
W,H=128,96
NS=W*H
AT=[(256,256),(128,128),(384,128),(128,384),(384,384)]
def xy(q):
    q=q.astype('f8')
    return (1+q[...,:2]*[1.,-1.]/q[...,3,None])*[768.,540.5]-[704,640]
def snap(screen):
    return 2*np.rint(screen*256.).astype(np.int64)
def cr(u,v):return u[...,0]*v[...,1]-u[...,1]*v[...,0]
def area(v):return cr(v[:,1]-v[:,0],v[:,2]-v[:,0])
def bary(v,pt,strict):
    a=area(v)
    e=np.stack([cr(v[:,j]-v[:,i],pt-v[:,i]) for i,j in ((1,2),(2,0),(0,1))],axis=1)
    if strict:
        sign=np.sign(a)[:,None,None]
        d=(v[:,[2,0,1]]-v[:,[1,2,0]])*sign
        top=(d[:,:,1]<0)|((d[:,:,1]==0)&(d[:,:,0]>0))
        z=e*sign[:,:,0]
        ok=(a!=0)&np.all((z>0)|((z==0)&top),axis=1)
        return ok,(e[ok]/a[ok,None]).astype(F)
    assert np.all(a!=0)
    return (e/a[:,None]).astype(F)
def raster(g,at):
    v=g['v']
    lo=np.maximum((v.min(1)-at+(S-1))//S,0)
    hi=np.minimum((v.max(1)-at)//S,[W-1,H-1])
    ext=np.maximum(hi+1-lo,0)
    n=ext.prod(1)
    t=np.repeat(np.arange(len(n),dtype=np.int32),n)
    j=np.arange(len(t))-(np.cumsum(n)-n)[t]
    x=lo[t,0]+j%ext[t,0]
    y=lo[t,1]+j//ext[t,0]
    ok,b=bary(v[t],np.stack([x,y],1)*S+at,True)
    t=t[ok]
    x=x[ok].astype(np.int32);y=y[ok].astype(np.int32)
    z=b*(F(.55)/g['w'][t])
    z=(z[:,0]+z[:,1])+z[:,2]
    return t,x,y,b,z
def perspective(b,w,v):
    q=b/w
    den=(q[:,0]+q[:,1])+q[:,2]
    assert np.all(den>0)
    r=q[:,:,None]*v
    return ((r[:,0]+r[:,1])+r[:,2])/den[:,None]
def branch(raw):
    # Material domain validated before the call. 100 = default wall, -1 = fallback.
    assert np.isfinite(raw).all() and np.isin(np.rint(raw),[0,33,40,43,44]).all()
    return np.select([raw==0,raw==33,raw==40,raw==43,raw==44,(raw>=38)&(raw<=45)],
                     [0,33,40,43,44,100],default=-1).astype(np.int32)
def attrs(g,t,x,y,b,z):
    Wt=g['w'][t]
    P=g['p'][t]-g['eye']
    local=perspective(b,Wt,P)
    def adj(ax,ay):
        pt=np.stack([ax,ay],1)*S+AT[0]
        return perspective(bary(g['v'][t],pt,False),Wt,P)
    dx=(adj(x^1,y)-local)*np.where(x&1,F(-1),F(1))[:,None]
    dy=(adj(x,y^1)-local)*np.where(y&1,F(-1),F(1))[:,None]
    n=np.cross(dy,dx)
    n=n/np.sqrt(np.maximum(F(1e-18),np.sum(n*n,1)))[:,None]
    n=np.where((np.sum(n*local,1)>0)[:,None],-n,n)
    width=np.abs(dx)+np.abs(dy)
    fp=np.maximum(F(.01),np.sqrt(np.sum(width*width,1)))
    paint=perspective(b,Wt,g['paint'][t])
    return dict(p=local+(g['eye']+g['origin']),dx=dx,dy=dy,n=n,base=paint[:,:3],raw=paint[:,3],
                fp=fp,depth=z,id=g['src'][t],tag=g['tag'][t],branch=branch(paint[:,3]))
def raster_result(g,at=AT[0],audit=None):
    t,x,y,b,z=raster(g,at)
    q=y*W+x
    # Integer priority key chooses largest positive finite depth, breaking ties
    # by last submission. It is compared against X1's sequential array oracle.
    assert (z>0).all() and np.isfinite(z).all()
    key=(z.view('u4').astype('u8')<<32)+np.arange(1,len(q)+1,dtype='u8')
    top=np.zeros(NS,'u8')
    np.maximum.at(top,q,key)
    live=np.flatnonzero(top)
    j=(top[live]&0xffffffff).astype('i8')-1
    assert np.array_equal(q[j],live)
    src=g['src'][t]
    def canvas(a):
        out=np.zeros((NS,*a.shape[1:]),a.dtype);out[live]=a;return out
    d=dict(id=canvas(src[j]),depth=canvas(z[j]),count=len(q),key=src.astype('i8')*NS+q)
    if at!=AT[0]:return d
    a=attrs(g,t[j],x[j],y[j],b[j],z[j])
    if audit is not None:
        full=attrs(g,t,x,y,b,z)
        ref=fx.attrs(audit,np.arange(len(q)))
        for name,v in zip(('tid','x','y','bc','z'),(src,x,y,b,z)):
            assert np.array_equal(audit[name],v),name
        for name,v in full.items():assert np.array_equal(ref[name],v),name
        assert np.array_equal(fx.vis(audit).ravel()[live],j)
    d.update({k:canvas(v)for k,v in a.items()})
    d['rgba']=canvas(fx.shade(a))
    if audit is not None:
        for k,v in fx.reference(audit).items():
            if k!='vis':assert np.array_equal(v.reshape(d[k].shape),d[k]),k
    return d
def geometry(s):
    q=np.fromfile('sample-vp.f32','<f4')
    origin=q[:3];eye=q[3:6];vp=q[6:22]
    view=next(r for r in read(D2/'views.csv')if r['serial']=='325')
    assert ''.join('%08x'%b for b in vp.view('u4'))==view['vp_f32_hex']
    for r in read(D/'maclab/fmobile01/observed.csv'):
        if r['serial']=='325':
            assert np.array_equal(np.r_[origin,eye],np.array([r[k]for k in ('px','py','pz','eye_x','eye_y','eye_z')],F))
    snapdata=q[22:].reshape(-1,4,10)
    tri=snapdata[:,:3]
    assert np.array_equal(tri[:,:,:3]-s['origin'],s['p'][1:])
    assert np.array_equal(tri[:,:,:3]-origin,tri[:,:,3:6])
    assert np.all(s['paint']==s['paint'][:,:1])
    src=np.arange(1,len(s['tag']),dtype=np.int32)
    proxy=dict(v=snap(s['xy'][1:]),p=s['p'][1:],w=s['w'][1:],eye=s['eye'],origin=s['origin'],
                paint=s['paint'][1:],tag=s['tag'][1:],src=src)
    screen=xy(tri[:,:,6:])
    real={**proxy,'v':snap(screen),'p':tri[:,:,3:6],'w':tri[:,:,9],'eye':eye,'origin':origin}
    a=np.flatnonzero((s['page'][1:-1]==s['page'][2:])&(s['face'][1:-1]==s['face'][2:]))
    assert len(a)==21823 and np.all(s['first'][a+1]+3==s['first'][a+2])
    assert np.array_equal(s['vertex'][a+1,:][:,[0,2]],s['vertex'][a+2,:][:,:2])
    assert np.array_equal(real['v'][a,:][:,[0,2]],real['v'][a+1,:][:,:2])
    m=snapdata[a,3]
    assert np.array_equal(m[:,:3],(tri[a,0,:3]+tri[a,2,:3])*F(.5))
    qa=tri[a,0,6:].astype('f8');qc=tri[a,2,6:].astype('f8')
    harmonic=(2./(1./qa[:,3]+1./qc[:,3])).astype(F)
    pw=((tri[a,0,3:6].astype('f8')/qa[:,3,None]+tri[a,2,3:6].astype('f8')/qc[:,3,None])/
        (1./qa[:,3,None]+1./qc[:,3,None])).astype(F)
    mids={'Exact':((real['v'][a,0]+real['v'][a,2])//2,pw,harmonic),
          'Clip':(snap(xy((qa+qc)*.5)),((tri[a,0,3:6].astype('f8')+tri[a,2,3:6])*.5).astype(F),((qa[:,3]+qc[:,3])*.5).astype(F)),
          'World':(snap(xy(m[:,6:])),m[:,3:6],m[:,9])}
    def displacement(A,C,M):
        length=np.linalg.norm(C-A,axis=1)
        ok=length>0
        return np.abs(cr((C-A)[ok],(M-A)[ok])/length[ok])
    def measures(z):return dict(n=len(z),gt1e_8=int((z>1e-8).sum()),median=float(np.median(z)),p99=float(np.quantile(z,.99)),max=float(z.max()))
    pen={name:measures(displacement(real['v'][a,0]/S,real['v'][a,2]/S,M[0]/S))for name,M in mids.items()}
    pen['WorldUnsnapped']=measures(displacement(screen[a,0],screen[a,2],xy(m[:,6:])))
    pen['ClipUnsnapped']=measures(displacement(screen[a,0],screen[a,2],xy((qa+qc)*.5)))
    projection=dict(origin=origin.tolist(),eye=eye.tolist(),vp_f32_hex=view['vp_f32_hex'],
        X1_origin=s['origin'].tolist(),X1_eye=s['eye'].tolist(),quad_pairs=len(a),triangles=len(src),
        xyz_reencode_matches=int(np.all(tri[:,:,:3]-s['origin']==s['p'][1:],2).sum()),
        changed_vertex_occurrences=int((real['v']!=proxy['v']).any(2).sum()),
        max_abs_xy_delta=float(np.max(abs(screen-s['xy'][1:]))),edge_deviation_px=pen)
    if Path('projection.json').exists():assert json.loads(Path('projection.json').read_text())==projection
    else:dump('projection.json',projection)
    return proxy,real,a,mids
def subdivide(g,a,mid,both):
    # F order ABC, ACD. Insert M on diagonal AC, retaining parent and winding.
    # Left: ABM MBC. Right: AMD MCD. The second member may remain unsplit.
    n=len(g['src'])
    mark=np.zeros(n,np.int32)
    mark[a]=1
    if both:mark[a+1]=1
    old=np.repeat(np.arange(n),1+mark)
    base=np.cumsum(1+mark)-1-mark
    out={**g,'tag':g['tag'][old],'src':g['src'][old]}
    for k,m in zip(('v','p','w'),mid):
        v=g[k][old].copy()
        v[base[a],2]=m;v[base[a]+1,0]=m
        if both:
            v[base[a+1],1]=m;v[base[a+1]+1,0]=m
        out[k]=v
    out['paint']=g['paint'][old]
    assert np.all(np.diff(out['src'])>=0)
    return out
def command_geometry(s,g,arm):
    rows=read(Path('325-'+arm+'.csv'))
    source=s['page'][1:];first=s['first'][1:]
    local=np.zeros_like(first);par=np.zeros_like(first);order=np.zeros_like(first)
    picked=[]
    f=read(Path('325-F.csv'))
    for r in rows:
        p,lo,hi,j,k=[int(r[x])for x in ('page','first_index','end_index','draw0','f_draw0')]
        i=np.flatnonzero((source==p)&(lo<=first)&(first<hi))
        local[i]=(first[i]-lo)//3;par[i]=(first[i]-int(f[k]['first_index']))//3;order[i]=j
        picked.append(i)
        assert np.all(first[i]==lo+3*local[i])
    idx=np.concatenate(picked)
    assert np.array_equal(idx,np.arange(len(first)))
    return {key:(v[idx] if key in ('v','p','w','tag','paint','src') else v)for key,v in g.items()},local,par,order
def aa_gain(k,fp):
    # Hold baseline branch fixed and replace only fp. This isolates the F wall
    # fade/clarity term; it does not evaluate scene textures or RT.
    wood=(k==43)|(k==44)
    s=np.select([k==40,k==43,k==44],[F(.132),F(.169),F(.208)],default=F(.68))
    lo=np.where(wood,F(.17),F(.23));hi=np.where(wood,F(.87),F(.98))
    u=np.clip((fp/s-lo)/(hi-lo),F(0),F(1))
    return F(1)-u*u*(F(3)-F(2)*u)
def curb0(world_y,fp):
    # F/daylight.metal:3094. Freeze position to identify only the anti-aliasing
    # response (not evaluated by X1's reduced color proxy for material zero).
    u=world_y*F(.193)
    d=np.abs(u-np.floor(u)-F(.5))
    half=F(.036)
    r=np.maximum(F(.012),fp*F(.193)*F(.5))
    a=half-r
    x=np.clip((d-a)/((half+r)-a),F(0),F(1))
    return (F(1)-x*x*(F(3)-F(2)*x))*np.minimum(F(1),half/r)
def differences(left,right,case,s,examples,trans):
    a,b=left,right
    ia=a['id'];ib=b['id'];both=(ia>0)&(ib>0);same=both&(ia==ib)
    def n(mask):return int(np.count_nonzero(mask))
    def delta(k):return a[k]!=b[k]
    moved=ia!=ib
    raw=same&delta('raw')
    branch=same&delta('branch')
    fp=same&delta('fp')
    wall=same&np.isin(a['branch'],[40,43,44,100])
    gain=abs(aa_gain(a['branch'],a['fp'])-aa_gain(a['branch'],b['fp']))
    isolate=wall&~branch&(gain>0)
    k0=same&(a['tag']==0)&~branch
    curb_delta=abs(curb0(a['p'][:,1],a['fp'])-curb0(a['p'][:,1],b['fp']))
    curb=k0&(curb_delta>0)
    rgba=np.max(abs(b['rgba'].astype('i2')-a['rgba']),1)
    stats=[case,n(ib),b['count'],n((ia==0)!=(ib==0)),n(moved),n(delta('depth')),n(same),
           n(raw),n(branch),n(branch&(a['tag']==33)),n(branch&(a['tag']==40)),n(branch&(a['tag']==43)),
           n(fp),n(wall&~branch),n(isolate),float(gain[isolate].max(initial=0)),n(rgba),
           n((rgba>0)&same&~branch),int(rgba.max()),n(same&np.any(delta('n'),1)),n(k0),n(curb),float(curb_delta[curb].max(initial=0))]
    for key in sorted(set(zip(a['branch'][branch],b['branch'][branch]))):
        src,dst=key
        e=branch&(a['branch']==src)&(b['branch']==dst)
        trans.append((case,src,dst,n(e),n(e&(rgba>0)),int(rgba[e].max())))
    for typ,mask,weight in [('owner',moved,rgba),('identity33',branch&(a['tag']==33),rgba),
                             ('brick40',branch&(a['tag']==40),rgba),('wood43',branch&(a['tag']==43),rgba),
                             ('aa_fixed_path',isolate,gain),('aa_curb0',curb,curb_delta),('unchanged_branch_color',same&~branch&(rgba>0),rgba)]:
        sel=np.flatnonzero(mask)
        if not len(sel):continue
        j=sel[int(weight[sel].argmax())]
        def fields(q):
            t=q['id'][j]
            return [s['page'][t],s['first'][t],q['tag'][j],f'{q["depth"][j].view("u4"):08x}',
                    format(float(q['raw'][j]),'.10g'),f'{q["raw"][j].view("u4"):08x}',q['branch'][j],
                    format(float(q['fp'][j]),'.10g'),' '.join(map(str,q['rgba'][j]))]
        examples.append([case,typ,704+j%W,640+j//W,*fields(a),*fields(b),float(gain[j]) if wall[j] else '',float(curb_delta[j]) if k0[j] else '',rgba[j]])
    return stats
def coherent(cand,a):
    # Only count convex local shared diagonals (the two opposite vertices lie
    # on opposite sides), excluding zero/reversed children in either stream.
    src=cand['src']-1
    valid=np.ones(len(a),bool)
    signs=np.sign(area(cand['v']))
    lo=np.searchsorted(src,a)
    hi=np.searchsorted(src,a+1,side='right')
    for j in range(4):
        x=np.minimum(lo+j,hi-1)
        valid&=(signs[x]==signs[lo])&(signs[x]!=0)
    return valid
def edge_stats(left,right,s,a,valid,case,ix,ex):
    # Each observation is a (source quad, sampled pixel). A local missing event
    # can be hidden by unrelated geometry. Compare source-specific multiplicity.
    ma=np.zeros(len(s['tag']),np.int64)
    j=a[valid]+1
    ma[j]=j;ma[j+1]=j
    def multiplicity(d):
        tid,pix=divmod(d['key'],NS)
        face=ma[tid]
        inner=face>0
        v,k=np.unique((face[inner]*NS+pix[inner]),return_counts=True)
        return v,k
    u,w=multiplicity(left);v,k=multiplicity(right)
    assert (w==1).all()
    assert np.all(k<=2)
    lost=np.setdiff1d(u,v,assume_unique=True)
    gain=np.setdiff1d(v,u,assume_unique=True)
    twice=v[k>1]
    for typ,events in [('gap',lost),('extra',gain),('overlap',twice)]:
        if len(events):
            face,pix=divmod(events[0],NS)
            def ids(m):
                src,p=divmod(m['key'],NS)
                return ' '.join(map(str,s['first'][src[(p==pix)&(ma[src]==face)]]))
            ex.append((case,ix,typ,704+pix%W+AT[ix][0]/S,640+pix//W+AT[ix][1]/S,
                       s['page'][face],s['first'][face],s['first'][face+1],ids(left),ids(right)))
    return [case,ix,AT[ix][0]/S,AT[ix][1]/S,int(valid.sum()),len(u),len(v),len(lost),len(gain),len(twice),
            int(np.count_nonzero((left['id']==0)!=(right['id']==0))),int(np.count_nonzero(left['id']!=right['id']))]
def perform():
    assert Path.cwd().parent==K
    pins=verify()
    assert pins==Path('inputs.sha256').read_text()
    s=fx.load()
    proxy,base,a,mids=geometry(s)
    old=raster_result(proxy,audit=s)
    reference=[raster_result(base,p)for p in AT]
    ref=reference[0]
    summary=[];witness=[];branches=[];edge=[];edgeex=[];order=[]
    def test(g,name,formal=False):
        coh=coherent(base,a)&coherent(g,a)
        for i,at in enumerate(AT):
            cand=raster_result(g,at)
            prev=reference[i]
            if formal:
                for key in prev:
                    assert np.array_equal(prev[key],cand[key]),('STOP',name,i,key)
            edge.append(edge_stats(prev,cand,s,a,coh,name,i,edgeex))
            if i==0:summary.append(differences(ref,cand,name,s,witness,branches))
    for arm in ['F','S1','S10','ST','SQ','W0']:
        current,local,par,ordinal=command_geometry(s,base,arm)
        test(current,'F2' if arm=='F'else arm,True)
        active=ref['id'][ref['id']>0]-1
        changes=local!=par
        order.append([arm,len(local),int(changes.sum()),int(changes[active].sum()),
                      int(len(local)-len(np.unique(local))),int(len(local)-len(set(zip(ordinal,local))))])
    summary.append(differences(old,ref,'X1_to_VP',s,witness,branches))
    cyc={**base}
    for key in ('v','p','w','paint'):cyc[key]=base[key][:,[1,2,0]]
    test(cyc,'Cyclic')
    for name,mid in mids.items():
        for both in [False,True]:
            test(subdivide(base,a,mid,both),name+('Both' if both else 'One'))
    assert all(r[7]==r[8]==r[9]==0 for r in edge if r[0].startswith('Exact'))
    assert any(r[7]>0 for r in edge if r[0]=='WorldOne')
    assert any(r[9]>0 for r in edge if r[0]=='WorldOne')
    assert all(r[7]==r[8]==r[9]==0 for r in edge if r[0].endswith('Both'))
    by={r[0]:r for r in summary}
    assert by['Cyclic'][8]>0 and by['ExactBoth'][8]>0
    assert by['WorldBoth'][8]>0 and by['WorldBoth'][21]>0
    table('local.csv','case,occupied,hits,coverage_diff,source_winner_diff,z_diff,same_source,raw_diff,branch_diff,metal33,brick40,wood43,fp_diff,wall_stable_path,wall_aa_diff,max_aa_delta,proxy_rgba_diff,proxy_diff_same_source_and_path,max_proxy_channel,normal_diff,stable_tag0,tag0_aa_diff,max_curb_delta',summary)
    fields='page,first,tag,z_hex,raw,raw_hex,branch,fp,proxy_rgba'.split(',')
    table('local-witness.csv','case,kind,x,y,'+','.join(k+'_'+m for m in ('before','after')for k in fields)+',fixed_branch_gain_delta,fixed_p_curb0_delta,proxy_delta',witness)
    table('local-id.csv','arm,source_triangles,changed_local_id,changed_local_id_at_occupied_centers,duplicate_local_id_intervals,duplicate_draw_and_local_pairs',order)
    table('transitions.csv','case,from,to,count,proxy_diff,max_channel',branches)
    table('edges.csv','case,sample,u,v,coherent_pairs,base_quad_samples,new_quad_samples,gap,extra,overlap,scene_coverage_diff,scene_source_winner_diff',edge)
    table('edge-witness.csv','case,sample,event,x,y,page,first_left,first_right,old_hits,new_hits',edgeex)
    print('PASS X1 all 50257 hits, vp source parity and separate controls, 6 x 5 command/sampling cases exact, 7 x 5 geometry stress cases.')
    assert verify()==pins
if __name__=='__main__':perform()
