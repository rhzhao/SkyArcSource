"""Check D3CUT by predeclared regions, exact F raw triangle provenance and post edges."""
from common import *
from raw import loadraw
from analyze import variants,index,region,window,asnum
import numpy as np
from math import floor
import zlib
def color(post,x,y):
    # Direction and support for the given baseline only. This is not a hardware-identical decoder.
    reads=set()
    def sample(a,b):
        x0,y0=floor(a),floor(b);dx,dy=a-x0,b-y0
        c=np.zeros(3)
        for i,r in enumerate((1-dx,dx)):
            for j,t in enumerate((1-dy,dy)):
                if r*t>0:
                    px,py=min(max(x0+i,0),W-1),min(max(y0+j,0),H-1)
                    reads.add((px,py));c+=post[py,px]*r*t
        return c
    def lum(c):return .262*c[0]+.674*c[1]+.064*c[2]
    c=sample(x,y);m=lum(c)
    a,b,f,h=(lum(sample(x+i,y+j)) for i,j in ((-1,-1),(1,-1),(-1,1),(1,1)))
    lo=min(m,a,b,f,h);hi=max(m,a,b,f,h)
    margin=hi-lo-max(.03125,.121*hi)
    active=margin>0
    if active:
        dx,dy=f+h-a-b,a+f-b-h
        den=min(abs(dx),abs(dy))+max(.008,(a+b+f+h)*.03125)
        tx,ty=np.clip([dx/den,dy/den],-6,6)
        narrow=(sample(x-tx/6,y-ty/6)+sample(x+tx/6,y+ty/6))*.5
        broad=narrow*.5+(sample(x-tx*.5,y-ty*.5)+sample(x+tx*.5,y+ty*.5))*.25
        chosen=narrow if lum(broad)<lo or lum(broad)>hi else broad
        c=.27*c+.73*chosen
    vign=1.012-.29*(((x+.5)/W-.5)**2+((y+.5)/H-.5)**2)
    c=np.clip((c*1.12-lum(c)*.12)*vign,0,1)
    rgb=np.rint(255*np.where(c<=.0031308,12.92*c,1.055*c**(1/2.4)-.055)).astype('i2')
    return rgb,reads,active,margin
def gettap(files):
    stored=[]
    for n in ('labmac','labtap','labcut'):
        tag=sha((str(D/'work'/n)+'\n').encode())[:20]
        found=list((D/f'target/native-{tag}/release/build/sky-arc').glob('*/out/post.metal'))
        assert len(found)==1 and sha(found[0].read_bytes())=='799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9'
        files.append(found[0])
    for n in ['stage1-a','stage1-b','stage1-c']:
        for layer in ('','main','planar'):
            path=M/n/layer/'490-0000.bgra'
            files.append(path)
        stored.append([sha(p.read_bytes()) for p in files[-3:]])
    assert len(set(map(tuple,stored)))==1
    path=M/'d3cut01-f1/490-0001.bgra';files.append(path)
    orig,h=loadraw(path);assert h==stored[0][0]
    main=loadraw(M/'stage1-a/main/490-0000.bgra')[0]
    s=np.arange(256)/255.
    lut=np.where(s<=.04045,s/12.92,((s+.055)/1.055)**2.4)
    return lut[main[:,:,2::-1]],orig[:,:,2::-1].astype('i2')
def run():
    files=[J/'cutsupport.py',J/'extend.py',J/'cutcpu/pixels.csv',J/'cut_queries.csv',J/'cut_points.csv',J/'cut_regions.csv',J/'cpu/pixels.csv',
           J/'points.csv',S/'sources.csv',S/'registry.csv',J/'D3CUT.csv',R/'expected_f.csv',R/'expected_tile.csv',C/'context-490.z',J/'cpu/model.rs']
    post,orig=gettap(files)
    pix=index(asnum(rows(J/'cutcpu/pixels.csv')))
    ref=index(asnum(rows(J/'cpu/pixels.csv')))
    new={(490,int(d['x']),int(d['y'])) for d in rows(J/'cut_points.csv') if d['class']=='cut_only'}
    # Old neighbors that became query centers have the center flag added. All actual measurements must match.
    assert all(pix[k]==dict(v,flags=v['flags']|int(k in new)) for k,v in ref.items() if k[0]==490)
    baseline=zlib.decompress((C/'context-490.z').read_bytes())
    for (s,x,y),v in pix.items():
        p,_,tag,_,a,z,z2,_,sf,sp,_,hits,zs=struct.unpack_from('<BBBBIIIfIBBHI',baseline,(y*W+x)*32)
        assert (v['id'],v['snap256'],v['tag'],v['z'],v['z2'],v['hits'],v['zsnap'])==((p<<24)|a,(sp<<24)|sf,tag,z,z2,hits,zs)
    points=rows(J/'cut_points.csv')
    assert len(points)==len({(r['x'],r['y']) for r in points})
    f=groups(R/'expected_f.csv')[490];t=groups(R/'expected_tile.csv')[490];cut=only490()
    base=defaultdict(list)
    for r in rows(S/'sources.csv'):base[int(r['page'])].append(r)
    reg={r['id']:r for r in rows(S/'registry.csv')}
    def get(cmd,p,a):
        rows_=[d for d in cmd if d['page']==p and d['first_index']<=a<a+3<=d['end_index']]
        assert len(rows_)==1
        q=rows_[0];return q['draw0'],(a-q['first_index'])//3,q['tile_first0']
    out=[];regions=[];boundary=[];needs={}
    def label(k):
        return region(k>>24,k&0xffffff)
    def physical(k):return (k>>24)==7 and (k&0xffffff)>=379401
    for r in points:
        x,y,p=map(int,(r['x'],r['y'],r['page']));v=pix[490,x,y];key=v['id'];i=key&0xffffff
        assert key>>24==p and str(i if p else '')==r['first'] and label(key)==r['region']
        fdraw=fd=tdraw=td=cdraw=cd=tile=obj=style=''
        if p:
            fdraw,fd,_=get(f,p,i);tdraw,td,tile=get(t,p,i);cdraw,cd,_=get(cut,p,i)
            assert (fd!=cd)==physical(key)
            if r['region']=='focus':assert cd==td and fd!=td
            if r['region']=='head':assert fd==cd
            if r['region']=='tail':assert fd!=cd and cd!=td
            cand=[g for g in base[p] if int(g['first_index'])<=i<int(g['end_index'])]
            assert len(cand)==1;src=cand[0];obj=src['id'];style=src['style']
            assert int(src['tile'])==tile
            if obj!='?':
                z=reg[obj];assert int(z['face0'])<=v['face0']<int(z['face1'])
            if p==7:assert needs.setdefault(v['face0'],(v['v0'],v['tag']))==(v['v0'],v['tag'])
        model,reads,aa,margin=color(post,x,y)
        err=max(abs(model-orig[y,x]))
        assert all(max(abs(x-u),abs(y-w))<=4 for u,w in reads)
        support=[(u,w,pix[490,u,w]) for _,u,w in window(490,x,y,4)]
        ids=lambda d:{d[k] for k in ('id','addL','addR','snap256','tieFirst')}
        allkeys={k for _,_,d in support for k in ids(d)}
        reset=[(max(abs(u-x),abs(w-y)),u,w,d['id']&0xffffff,d['tag']) for u,w,d in support if physical(d['id'])]
        footprint=[(u,w,pix[490,u,w]) for u,w in reads]
        aa_cut=[(u,w,d['id']&0xffffff,d['tag']) for u,w,d in footprint if physical(d['id'])]
        near=min(reset) if reset else ('','','','','')
        common=dict(x=x,y=y,region=r['region'],class_=r['class'],page=p,first=i if p else '',tile0=tile,
                    object=obj,face0=v['face0'] if p else '',tag=v['tag'] if p else '',Fdraw=fdraw,Tdraw=tdraw,Cdraw=cdraw,
                    F_local=fd,T_local=td,C_local=cd,changed_local=int(physical(key)),same_T_local=int(bool(p) and td==cd),
                    hits=v['hits'],gap=v['z']-v['z2'] if v['z2'] else '',variant=' '.join(variants(v,True)),
                    different_depth32=int(bool(variants(v))),different_depth32_r4=int(any(variants(d) for _,_,d in support)),
                    all_same_region_r4=int(all(label(k)==r['region'] for k in allkeys)),
                    all_cut_reset_r4=int(all(physical(k) for k in allkeys)),any_cut_reset_r4=int(any(physical(k) for k in allkeys)),
                    any_cut_reset_post=int(bool(aa_cut)),all_cut_reset_post=int(len(aa_cut)==len(footprint)),
                    same_region_post=int(all(label(d['id'])==r['region'] for _,_,d in footprint)),
                    nearest_base_reset=near[0],nearest_x=near[1],nearest_y=near[2],nearest_first=near[3],nearest_tag=near[4],
                    aa=int(aa),aa_margin=f'{margin:.8g}',reads=len(reads),F_model_max_error=int(err))
        out.append(common)
        if r['region']=='head' and r['class']!='tile_only':
            for u,w,d in sorted(footprint,key=lambda q:(q[1],q[0])):
                k=d['id']
                boundary.append((x,y,u,w,k>>24,k&0xffffff,d['tag'],label(k),int(physical(k))))
    def idsout(name,ds):
        table(name,','.join(ds[0]),[list(z.values()) for z in ds])
    idsout('cut_context.csv',out)
    table('head_neighbors.csv','x,y,tap_x,tap_y,page,first,tag,region,changed_local',boundary)
    for key in ('all','head','focus','tail','before_page','after_page','none'):
        for cls in ['cut','tile','same_signed','cut_only','tile_only']:
            allowed={'cut':{'cut_only','same_signed','different_signed'},'tile':{'tile_only','same_signed','different_signed'}}.get(cls,{cls})
            z=[v for v in out if (v['region']==key or key=='all') and v['class_'] in allowed]
            if not z: continue
            regions.append(dict(region=key,group=cls,n=len(z),
              **{field:sum(int(r[field]) for r in z) for field in ('changed_local','same_T_local','different_depth32','different_depth32_r4','all_same_region_r4','all_cut_reset_r4','any_cut_reset_r4','any_cut_reset_post','all_cut_reset_post','same_region_post','aa')},
              stress_u24=sum('u24' in r['variant'] for r in z),tag32=sum(r['tag']==32 for r in z),post_approx_exact=sum(r['F_model_max_error']==0 for r in z),post_approx_peak=max(r['F_model_max_error'] for r in z)))
    idsout('cut_summary.csv',regions)
    files.append(B/'assets/atlas152/04.z')
    data=zlib.decompress(files[-1].read_bytes());offset=20;page=5;v0=0;rec=[]
    for k in range(struct.unpack_from('<I',data,8)[0]):
        if v0>=1000000:v0=0;page+=1
        n=data[offset];mat=data[offset+2];end=offset+6+n*12+int(24<=mat<=27)*12
        if k in needs:
            assert page==7 and needs[k]==(v0,mat)
            rec.append([k,v0,n,mat,sha(data[offset:end])])
        v0+=n;offset=end
    assert len(rec)==len(needs)
    table('cut_faces.csv','layer4_face0,page7_v0,n,tag,raw_sha256',rec)
    owners=np.frombuffer(baseline,dtype=[('page','u1'),('kind','u1'),('tag','u1'),('draw','u1'),('first','<u4'),('rest','V24')])
    tiles=[]
    for d in t:
        if d['page']!=7:continue
        a,b=d['first_index'],d['end_index']
        k=d['tile_first0']; n=np.count_nonzero((owners['page']==7)&(owners['first']>=a)&(owners['first']<b))
        vals=Counter(v['class_'] for v in out if v['page']==7 and v['tile0']==k)
        tiles.append([k,a,b,n,0,379401 if a>=379401 else 0,a,vals['same_signed'],vals['cut_only'],vals['tile_only']])
    table('cut_tiles.csv','tile0,first,end,cpu_facade_centers,F_start,C_start,T_start,same_signed,cut_only,tile_only',tiles)
    listed(files,'support_inputs.sha256')
    print((J/'cut_summary.csv').read_text());print((J/'head_neighbors.csv').read_text())
if __name__=='__main__':run()
