"""Secondary reconstruction for the two 523 color-only receivers hidden by pre-alpha foliage."""
from focus5 import *
EXTRACT=r'''
pub fn run(){
    let mut meta=csv_file("stands.csv","tile,k,vertex,raw_le");
    let mut pin=csv_file("stands_buffer.csv","label,vbytes,vsha,ibytes,isha");
    let mut requested=BTreeMap::<usize,Vec<usize>>::new();
    for row in std::fs::read_to_string("trees.csv").unwrap().lines().skip(1){
        let v:Vec<usize>=row.split(',').map(|d|d.parse().unwrap()).collect();
        requested.entry(v[0]).or_default().push(v[1]);
    }
    for (id,seq)in requested{
        let m=detailed(id);writeln!(pin,"{},{},{}",id,stamp(&m.vertices),index_stamp(&m)).unwrap();
        for (k,(j,v))in m.vertices.iter().enumerate().filter(|(_,x)|x.part==2.).enumerate(){
            if seq.contains(&k){
                let payload=bytemuck::bytes_of(v).iter().map(|b|format!("{b:02x}")).collect::<String>();
                writeln!(meta,"{id},{k},{j},{payload}").unwrap();
            }
        }
    }
}
'''
def bilinear(a,uv):
    x,y=uv;left=int(np.floor(x));top=int(np.floor(y));u=x-left;v=y-top
    return ((1-v)*((1-u)*a[top%1024,left%1024]+u*a[top%1024,(left+1)%1024])+v*((1-u)*a[(top+1)%1024,left%1024]+u*a[(top+1)%1024,(left+1)%1024]))
def opacity(views,q,r,source,values,atlas):
    s,x,y=q
    t=r.t
    p=np.array(source[:3]);height=source[3];tile=source[6]
    assert source[-1]==2 and tile==r.t.tag
    d,beta,z,inside,res=geo.world_ray(views,q,r)
    p0=values[21,:3].astype('f8')+values[20,:3].astype('f8')
    assert np.isfinite(z)
    pixels=height*float(values[28,1])*.5*np.linalg.norm(values[:3,1])/max(1.,np.linalg.norm(p-p0))
    t0=min(1.,max(0.,(pixels-13)/25));w=1.-t0*t0*(3.-2.*t0)
    overhead=6<=t.first<12;close=t.first>=12
    which=tile+36*overhead
    uv=np.array([[0.,0.],[1.,0.],[1.,1.],[0.,1.]])
    if close:uv[:,1]=uv[:,1]*.79+.21
    st=beta@uv[list(t.ijk),:]
    full=np.array([which%8*128,which//8*112])+np.array([127,111])*st
    small=np.array([1.+which*14.,1009.])+np.array([12,14])*st
    a=bilinear(atlas,full);b=bilinear(atlas,small)
    return (a*(1-w)+b*w,a,b,*st,pixels,w,int(which),int(inside),res)
def run(name):
    guard();stage=A/name;watch()
    atlas=B/'assets/grove.rgba8';same=D/'work/labw2/graphics'
    assert digest(atlas)==digest(same/'assets/grove.rgba8')
    assert digest(S/'inputs.rs')==digest(same/'src/apple/inputs.rs')
    a=np.fromfile(atlas,'u1').reshape(1024,1024,4)[:,:,3].astype('f8')/255
    assert a.min()==0 and a.max()==1
    run='obs2-W';s=523
    entries=[r for r in read(stage/'formal_index.csv')if r['run']==run and int(r['serial'])==s]
    assert len({(r['mainZ'],r['globals'])for r in entries})==1
    vp=data(run,s,0,'globals');depth=data(run,s,0,'mainZ')
    assert digest(vp)==entries[0]['globals'] and digest(depth)==entries[0]['mainZ']
    values=np.fromfile(vp,'<f4').reshape(48,4)
    assert values[42,0]==0 and list(values[28,:2])==[W,H]
    z=np.fromfile(depth,'<u4').reshape(H,W)
    focus={(s,872,433),(s,873,432)}
    pts=sorted({(s,x+i,y+j)for _,x,y in focus for i in range(-5,6)for j in range(-5,6)})
    assert set(pts)<=set(lookup('pixels.csv'))
    layers,_=coverage_maps(pts)
    views=g.rays();seeds=sorted({(h.t.page,h.t.draw)for q in pts for h in layers[0,q]if h.t.kind=='wild'})
    table('trees.csv','tile k',seeds)
    code=src(Q/'attest.rs').split('pub fn run(){')[0]+EXTRACT
    cpu('stem5',exact(bytes4.generate(),'include!("'+str(Q/'attest.rs')+'");',code))
    receipt={r['label']:r for r in read('byte_check.csv')}
    for r in read('stands_buffer.csv'):
        assert all(receipt[r['label']][k]==v for k,v in r.items())
    data0={nums(r,'tile k'):struct.unpack('<11f',bytes.fromhex(r['raw_le']))for r in read('stands.csv')}
    assert set(data0)==set(seeds)
    out=[];summary=[];identities=set()
    for q in pts:
        s,x,y=q;bits=int(z[y,x]);hs=layers[0,q];first=g.first(hs)
        eligible=[];omitted=0;removed=0
        for j,h in enumerate(hs):
            if h.t.kind=='avenue':omitted+=1;continue
            if h.t.kind=='wild':
                t=h.t;v=data0[t.page,t.draw]
                line=opacity(views,q,h,v,values,a)
                out.append((*q,int(q in focus),j,geo.label(h),*line,int(line[0]<.415),h.z,bits-h.z))
                if line[0]<.415:removed+=1;continue
            eligible.append(h)
        front=g.first(eligible)
        if q in focus and front and front.t.kind=='town':identities.add(front.t.first)
        summary.append((*q,int(q in focus),geo.label(first),geo.label(front),bits,bits-first.z if first else'',bits-front.z if front else'',len(hs),removed,omitted))
    table('opacity.csv','serial x y focus rank address alpha full small u v pixels blend atlas_tile inside residual discard z_bits dz_ulp',out)
    table('opacity_summary.csv','serial x y focus oldest alpha_model mainZ_bits oldest_gap_ulp model_gap_ulp layers removed ignored_avenue',summary)
    face=[r for r in read('raw-page0.csv')if int(r['first'])in identities]
    if face:table('opacity_town.csv',' '.join(face[0]),[v.values()for v in face])
    store('opacity.sha256')
    print('tree controls',len(pts),'alpha records',len(out),'page zero',identities)
if __name__=='__main__':run(sys.argv[1])
