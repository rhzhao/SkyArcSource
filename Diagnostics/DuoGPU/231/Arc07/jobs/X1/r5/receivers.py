"""CPU diagnostics for the two W arms. No assumption that hardware barycentrics were logged."""
from relief import *
from pages import source_pages, pack
from events import Capture
def origin(data):
    a=np.frombuffer(data,'<f4')
    assert len(a)==192
    return a[84:87],a[80:83],a[:16].reshape(4,4)

def normalize(d):
    return d/np.sqrt(np.sum(d*d))

def inverse(row,cam):
    # The normal is oriented toward the reflected ray; this absorbs the
    # sign choice in city_reflection's origin offset. Valid only for the
    # non-grazing cases below; fit neither colour nor recorded hit distance.
    o=vec(row,'start')
    direction=vec(row,'dir')
    v=normalize(direction)
    ref,eye,vp=cam
    eyeWorld=ref.astype('f8')+eye.astype('f8')
    p=o
    for _ in range(8):
        n=normalize(v-normalize(p-eyeWorld))
        p=o-.11*n
    assert np.dot(n,v)>.05
    q=F(p);nn=F(n)
    start=q+F(.11)*nn
    i=normalize((q-ref)-eye)
    out=i-F(2)*np.sum(i*nn)*nn
    offset_delta=start.view('<u4').astype('i8')-F(o).view('<u4').astype('i8')
    err=np.max(np.abs(direction-out))
    return q,n,int(np.max(np.abs(offset_delta))),float(err)

def fwords(v):
    return ' '.join(hx(i) for i in F(v).view('<u4').flat)
def source_table(wanted):
    pages,_,_=fixed()
    sources={};parts=[]
    for pg,layer,b,starts,fi,tag,size,v0,idx in source_pages(pages):
        onpage=[(k,k&MASK) for k in wanted if (k>>SH)==pg]
        if not onpage:continue
        packed=pack(b,starts,size,tag,v0,pages[pg]['vertices'])
        assert sha(packed)==pages[pg]['vertex_sha']
        for k,t in sorted(onpage):
            v=packed[idx[t]]
            f=int(fi[t])
            sources[k]=v['p'].copy(),int(tag[f]),f+1
            parts.append(dict(key_low24=f'{k:06x}',page=pg,tri0=t,first_index=3*t,layer=layer,face1=f+1,
                      face_vertices=size[f],index_bytes=idx.dtype.itemsize,i0=idx[t,0],i1=idx[t,1],i2=idx[t,2],
                      tag=int(tag[f]),raw_normal=' '.join(map(str,v['nt'][0,:3])),vertices_le=v.tobytes().hex(),
                      vertices_sha=sha(v.tobytes())))
            assert np.all(v['nt'][:,3]==tag[f])
            assert not np.any(v['nt'][:,:3])
    assert len(sources)==len(wanted)
    return sources,parts
def project(p,cam,pt,tag):
    ref,eye,v=cam
    rel=p-ref
    clip=(((rel[:,0,None]*v[0]+rel[:,1,None]*v[1])+rel[:,2,None]*v[2])+v[3]).astype('f8')
    assert np.all(clip[:,3]>.55)
    screen=(1.+clip[:,:2]/clip[:,3:4]*[1.,-1.])*[768.,540.5]
    ax=screen[1]-screen[0]
    bx=screen[2]-screen[0]
    def det(a,b):return a[0]*b[1]-a[1]*b[0]
    area=det(ax,bx)
    def bary(q):return np.array([det(screen[j]-q,screen[k]-q)/area for j,k in [(1,2),(2,0),(0,1)]])
    weights=bary(pt)
    z32=F(np.sum(weights*clip[:,2]/clip[:,3]))
    def interpolate(pos):
        q=F(bary(pos))/F(clip[:,3])
        a,b,c=(rel-eye)*q[:,None]
        return ((a+b)+c)/((q[0]+q[1])+q[2])
    x,y=[int(z) for z in pt]
    sx=1 if x%2==0 else -1
    sy=1 if y%2==0 else -1
    local=interpolate(pt)
    dx=(interpolate(pt+[sx,0])-local)*F(sx)
    dy=(interpolate(pt+[0,sy])-local)*F(sy)
    n=normalize(np.cross(dy,dx))
    if np.dot(n,local)>0:n=-n
    fp=np.sqrt(np.sum((np.abs(dx)+np.abs(dy))**2))
    pos=local+(ref+eye)
    w1=F(weights)/F(clip[:,3]);wa=w1*F(tag)
    raw=((wa[0]+wa[1])+wa[2])/((w1[0]+w1[1])+w1[2])
    return weights,z32,n,pos,fp,raw,abs(area)*.5
def records():
    groups=defaultdict(list)
    for name in ['formal','repeat']:
        for row in csvrows(R/(name+'-records.csv')):
            if row['group'].endswith('-W') and row['glass']=='1':
                groups[row['group'],int(row['serial']),int(row['x']),int(row['y'])].append(row)
    assert len(groups)==51
    return groups
def run():
    rec=records()
    wanted={int(rows[0]['key'],16)&GEO for rows in rec.values()}
    src,attrs=source_table(wanted)
    caps={'obs2-W':Capture('formal'),'obs4-W':Capture('repeat')}
    cameras={}
    projected=[];fit=[];result=[]
    for (g,s,x,y),rows in rec.items():
        cap=caps[g]
        if (g,s) not in cameras:
            cameras[g,s]=origin(cap.raw(g,s,0,'globals'))
        cam=cameras[g,s]
        assert all(a['key']==rows[0]['key'] and a['mainZ']==rows[0]['mainZ'] and a['exposure']==rows[0]['exposure'] and a['bound']==rows[0]['bound'] for a in rows)
        k=int(rows[0]['key'],16);p,t=search_key(k)
        cmd,=[(j,(3*t-lo)//3) for j,(pg,lo,hi,w) in enumerate(cap.cmd[s]) if pg==p and lo<=3*t<hi]
        verts,tag,face1=src[k&GEO]
        assert tag==32 and all((q['mat'],q['glass'])==('32','1') for q in rows)
        weights,z,n,pt,fp,raw,area=project(verts,cam,np.array([x+.5,y+.5]),tag)
        assert raw==F(32.)
        nominal=(vkey(p,t),*F(weights).view('<u4').tolist())
        changed=int(len({q['bgra'] for q in rows})>1)
        label=dict(group=g,serial=s,x=x,y=y,changed=changed,receiver_key=hx(k))
        projected.append(dict(**label,draw0=cmd[0],prim0=cmd[1],face1=face1,tag=tag,
                  CPU_record16_words=' '.join(hx(w) for w in nominal),CPU_depth=hx(z.view('<u4')),
                  mainZ=rows[0]['mainZ'],CPU_minus_saved=int(z.view('<u4'))-int(rows[0]['mainZ'],16),
                  min_weight=decimal(weights.min()),area=decimal(area),CPU_position=vec_str(pt),CPU_normal=vec_str(n),
                  CPU_footprint=decimal(fp),CPU_mat_bits=hx(raw.view('<u4'))))
        cases=[]
        for a in rows:
            q,ns,steps,err=inverse(a,cam)
            delta=float(np.linalg.norm(q.astype('f8')-pt.astype('f8')))
            dist=float(np.linalg.norm((q-cam[0])-cam[1]))
            ry=fval(a,'dir_y')
            # Conditional reconstruction of the geometric side of the gates.
            props=(int(ry>.025),int(ry<0),int(abs(ns[0])>abs(ns[2])),int(dist>=3200.),int(ry<=.78))
            cases.append((q,ns,steps,err,props))
            fit.append(dict(**label,rep=a['rep'],inferred_position_words=fwords(q),n_star=vec_str(ns),
                               forward_start_max_abs_F32_steps=steps,forward_dir_max_abs=decimal(err),
                               inferred_distance=decimal(dist),from_CPU_pos_m=decimal(delta),ray_y=decimal(ry),
                               y_above_025=props[0],y_negative=props[1],select_z=props[2],
                               beyond_3200=props[3],below_078=props[4]))
        other=next(j for j,b in enumerate(rows) if b['dir_x']!=rows[0]['dir_x'] or b['dir_y']!=rows[0]['dir_y'] or b['dir_z']!=rows[0]['dir_z'])
        a=cases[0];b=cases[other]
        ang=np.degrees(np.arctan2(np.linalg.norm(np.cross(a[1],b[1])),np.dot(a[1],b[1])))
        dy=fval(rows[other],'start_y')-fval(rows[0],'start_y')
        dn=.11*(b[1][1]-a[1][1])
        result.append(dict(**label,other=other,FP32_position_equal=int(len({q.tobytes() for q,n,v,e,p in cases})==1),
               max_abs_start_steps=max(v[2] for v in cases),max_abs_dir=decimal(max(v[3] for v in cases)),gate_variation=int(len({v[4] for v in cases})!=1),
               n_star_angle_deg=decimal(ang),observed_start_y_delta=decimal(dy),offset_y_delta=decimal(dn),
               implied_y_residual=decimal(dy-dn)))
    summary={}
    for s in sorted(set(p['serial'] for p in result)):
        g=[r for r in result if r['serial']==s]
        h=[r for r in projected if r['serial']==s]
        summary[s]=dict(positions=len(g),position_equal=sum(r['FP32_position_equal'] for r in g),
              gate_variation=sum(r['gate_variation'] for r in g),max_abs_start_steps=max(r['max_abs_start_steps'] for r in g),
              max_abs_dir=max(float(r['max_abs_dir']) for r in g),
              max_abs_CPU_depth=max(abs(r['CPU_minus_saved']) for r in h),outside_cpu=sum(float(r['min_weight'])<0 for r in h))
    print(summary)
    if '--trial' in sys.argv:return
    publish('receiver_sources.csv',attrs)
    publish('receiver_CPU.csv',projected)
    publish('receiver_inverse.csv',fit)
    publish('receiver_delta.csv',result)
    finish('receivers.json',summary)
if __name__=='__main__':run()
