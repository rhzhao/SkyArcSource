// Source fragment for the CPU probe, after R2's pinned mesh decoder and Nora functions.
use glam::{DVec3,DVec4};
const W:usize=1536;
const H:usize=1081;
const N:usize=6;
type P=DVec3;
fn output(name:&str,header:&str)->BufWriter<File> {
    let mut f=BufWriter::new(File::create_new(name).unwrap());writeln!(f,"{header}").unwrap();f
}
fn lines(path:&str)->impl Iterator<Item=Vec<usize>> {
    BufReader::new(File::open(path).unwrap()).lines().skip(1)
        .map(|l| l.unwrap().split(',').map(|x|x.parse().unwrap()).collect())
}
fn view(tick:usize)->(Pose,Vec3,Mat4) {
    let s=at(tick as f32/120.-LEAD);
    let (eye,vp)=camera(s,2853./2007.);
    (s,eye,vp)
}
fn tick_rows(tiles:&[(usize,Tile)]) {
    assert_eq!(tiles.len(),455);
    let mut w=output("ticks.csv","tick,x,y,z,cx,cy,cz,mask455_le");
    for tick in 0..=2760 {
        let (s,eye,vp)=view(tick);let absolute=s.p+eye;let cutoff=f32::INFINITY;
        let clip=planes(vp);
        @@SELECTION@@
        let mut mask=[0u8;57];
        for (i,(_,t)) in tiles.iter().enumerate(){
            if visible(&clip,t)&&range(t,1.) {mask[i/8]|=1<<(i%8)}
        }
        write!(w,"{tick}").unwrap();
        for x in [s.p,absolute].into_iter().flat_map(|v|v.to_array()) {write!(w,",{x:.9}").unwrap()}
        write!(w,",").unwrap();for v in mask{write!(w,"{v:02x}").unwrap()}
        writeln!(w).unwrap()
    }
}
#[derive(Default,Clone,Copy)]
struct Pixel {
    depth:[u32;N], id:[u32;N],
    hits:u32, second:u32, tag:i8, src:u32, face:u32, flags:u8, clipped:bool,
}
impl Pixel {
    fn write(&mut self,m:usize,z:u32,key:u32,tag:i8,src:u32,face:u32,clipped:bool){
        let old=self.depth[m];
        let win=z>old || (z==old && m!=4);
        if m==0 {
            self.hits+=1;
            if win {
                self.second=old; self.tag=tag; self.src=src; self.face=face; self.clipped=clipped;
            } else {self.second=self.second.max(z);}
        }
        if win { self.depth[m]=z;self.id[m]=key }
    }
}
#[derive(Clone,Copy)]
struct Identity { key:u32,tag:i8,src:u32,face:u32,clipped:bool }
fn plane(q:DVec4,i:usize)->f64 {
    [q.w-q.z,q.z,q.x+q.w,q.w-q.x,q.y+q.w,q.w-q.y][i]
}
fn screen(q:DVec4)->P {
    assert!(q.w>0.);P::new((1.+q.x/q.w)*768.,(1.-q.y/q.w)*540.5,q.z/q.w)
}
fn edge(a:P,b:P,c:P)->f64 {
    (b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x)
}
fn inside(a:P,b:P,w:f64)->bool {
    w>0. || (w==0. && (a.y>b.y || (a.y==b.y && a.x<b.x)))
}
fn snap(a:P)->P {
    let f=|x:f64|(x*256.).round_ties_even()/256.;
    P::new(f(a.x),f(a.y),a.z)
}
struct Frame {
    serial:usize,orig:Vec3,vp:Mat4,at:Vec<i32>,px:Vec<Pixel>,spans:Vec<Vec<(usize,usize)>>,triangles:u64,
}
impl Frame {
    fn mark(&mut self,x:usize,y:usize,flag:u8){
        let a=&mut self.at[y*W+x];
        if *a<0 {*a=self.px.len() as i32;self.px.push(Pixel::default());}
        self.px[*a as usize].flags|=flag;
    }
    fn new(s:usize,requests:&[Vec<usize>],commands:&[Vec<usize>])->Self {
        let (v,_,vp)=view((s-1)*4);
        let mut f=Self{serial:s,orig:v.p,vp,at:vec![-1;W*H],px:vec![],spans:vec![vec![];23],triangles:0};
        for r in requests.iter().filter(|a|a[0]==s) {
            let (x,y)=(r[1],r[2]);assert!(x<W && y<H);
            for yy in y.saturating_sub(4)..=(y+4).min(H-1) {
                for xx in x.saturating_sub(4)..=(x+4).min(W-1) {f.mark(xx,yy,4)}
            }
            f.mark(x,y,r[3] as u8 + 2*r[4] as u8);
        }
        if s==325 {for y in 640..736 {for x in 704..832{f.mark(x,y,8)}}}
        for q in commands.iter().filter(|a|a[0]==s){f.spans[q[1]].push((q[2],q[3]))}
        f
    }
    fn raster(&mut self,mut a:P,mut b:P,c:P,h:Identity,round:bool){
        let mut d=edge(a,b,c);
        if d==0. {return}
        if d<0. {std::mem::swap(&mut a,&mut b);d=-d;}
        let lo=a.min(b).min(c);let hi=a.max(b).max(c);
        let xl=(lo.x-0.5).ceil().max(0.) as usize;
        let yl=(lo.y-0.5).ceil().max(0.) as usize;
        let xr=((hi.x-0.5).floor()+1.).min(W as f64) as usize;
        let yr=((hi.y-0.5).floor()+1.).min(H as f64) as usize;
        if xl>=xr || yl>=yr{return}
        for y in yl..yr {for x in xl..xr {
            let idx=self.at[y*W+x];if idx<0{continue}
            let p=P::new(x as f64+0.5,y as f64+0.5,0.);
            let (u,v,w)=(edge(b,c,p),edge(c,a,p),edge(a,b,p));
            if !(inside(b,c,u)&&inside(c,a,v)&&inside(a,b,w)){continue}
            let px=&mut self.px[idx as usize];
            let z=((u*a.z+v*b.z+w*c.z)/d) as f32;
            assert!(z.is_finite() && (0.0..=1.00001).contains(&z));
            let mut commit=|slot,value|px.write(slot,value,h.key,h.tag,h.src,h.face,h.clipped);
            if round {commit(3,z.to_bits());continue}
            let t0=(u/d) as f32*a.z as f32;
            let t1=(v/d) as f32*b.z as f32;
            let t2=(w/d) as f32*c.z as f32;
            commit(0,z.to_bits());                         // wide reference, reversed Z
            commit(1,((t0+t1)+t2).to_bits());             // f32 paths with different reductions
            commit(2,(t0+(t1+t2)).to_bits());
            commit(4,z.to_bits());                         // first wins on a tie
            commit(5,(z as f64*16777215.).round_ties_even() as u32); // deliberate 24-bit stress
        }}
    }
    fn clip_triangle(&mut self,v:[DVec4;3],mut h:Identity){
        let mut q=[DVec4::ZERO;12];q[..3].copy_from_slice(&v);let mut n=3;
        for i in 0..6{
            let mut keep=0;
            for &p in &q[..n]{keep+=usize::from(plane(p,i)>=0.);}
            if keep==n{continue}
            if keep==0{return}
            h.clipped=true;
            let mut tmp=[DVec4::ZERO;12];let mut j=0;
            let mut a=q[n-1];let mut da=plane(a,i);
            for &b in &q[..n]{
                let db=plane(b,i);
                if (da<0. && db>0.)||(db<0. && da>0.) {
                    let mut p=(da*b-db*a)/(da-db);
                    match i {0=>p.w=p.z,1=>p.z=0.,2=>p.x=-p.w,3=>p.x=p.w,4=>p.y=-p.w,_=>p.y=p.w}
                    tmp[j]=p;j+=1;
                }
                if db>=0.{tmp[j]=b;j+=1}
                a=b;da=db;
            }
            n=j;q=tmp;
            if n<3{return}
        }
        let a=screen(q[0]);
        for i in 2..n {
            let b=screen(q[i-1]);let c=screen(q[i]);
            if edge(a,b,c)!=0. {
                self.raster(a,b,c,h,false);
                self.raster(snap(a),snap(b),snap(c),h,true)
            }
        }
    }
    fn page(&mut self,p:usize,m:&Mesh,faces:&[u32]){
        if self.spans[p].is_empty(){return}
        let clip:Vec<Vec4>=m.vertices.iter().map(|v| self.vp*(Vec3::from(v.p)-self.orig).extend(1.)).collect();
        for (start,end) in self.spans[p].clone(){
            assert!(start%3==0 && end%3==0 && start<end && end<=m.indices.len());
            self.triangles+=((end-start)/3) as u64;
            for i in (start..end).step_by(3) {
                let j=m.indices[i] as usize;
                let a=clip[j];let b=clip[m.indices[i+1] as usize];let c=clip[m.indices[i+2] as usize];
                let key=((p as u32)<<24)|(i as u32);
                let tag=m.vertices[j].paint[3] as i8;
                self.clip_triangle([a.as_dvec4(),b.as_dvec4(),c.as_dvec4()],
                     Identity{key,tag,src:j as u32,face:faces[j],clipped:false});
            }
        }
    }
    fn dump(&self,f:&mut BufWriter<File>){
        let mut counts=[0;6];
        for (pos,&i) in self.at.iter().enumerate() {
            if i<0{continue}
            let p=&self.px[i as usize];
            assert!(p.depth[0]>=p.second);
            write!(f,"{},{},{},{},{},{},{},{},{},{},{}",self.serial,pos%W,pos/W,p.flags,
                   p.hits,p.tag,p.src,p.face,p.clipped as u8,p.depth[0],p.second).unwrap();
            for (m,id) in p.id.iter().enumerate(){counts[m]+=usize::from(*id!=p.id[0]);write!(f,",{id}").unwrap()}
            writeln!(f,",{},{},{}",p.depth[1],p.depth[2],p.depth[3]).unwrap();
        }
        println!("{} triangles={} centers={} different owner {:?}",self.serial,self.triangles,self.px.len(),counts)
    }
}
fn main(){
    let queries:Vec<_>=lines("../queries.csv").collect();
    let commands:Vec<_>=lines("../../r2/expected_f.csv").collect();
    let mut serials:Vec<_>=queries.iter().map(|x|x[0]).collect();
    serials.push(610);serials.sort();serials.dedup();
    let mut frames:Vec<_>=serials.into_iter().map(|s|Frame::new(s,&queries,&commands)).collect();
    let mut p=0;let mut tiles=vec![];
    let mut geo=output("geometry.csv","page,layer,faces,vertices,indices,vertex_crc32,index_crc32");
    for (layer,path) in PACKS.iter().enumerate(){
        let raw=std::fs::read(path).unwrap();
        let mut face0=0u32;
        append_city(&mut Mesh::default(),true,&raw,Some(&mut |m|{
            p+=1;
            let mut owner=vec![0u32;m.vertices.len()];
            let before=face0;
            // Each source polygon owns 3 or 4 new vertices before clustering.
            // First triangle [i,i+1,i+2], optional second [i,i+2,i+3].
            for a in m.indices.chunks_exact(3) {
                let i=a[0] as usize;
                if a[1]==a[0]+1 {assert_eq!(a[2],a[0]+2);assert_eq!(owner[i],0);owner[i]=3;}
                else {assert_eq!(a[1],a[0]+2);assert_eq!(a[2],a[0]+3);assert_eq!(owner[i],3);owner[i]=4;}
            }
            let mut i=0;
            while i<owner.len(){
                let n=owner[i] as usize; assert!(n==3||n==4);
                owner[i]=face0;face0+=1;i+=n;
            }
            assert_eq!(i,m.vertices.len());
            let crc=|b:&[u8]|{let mut c=flate2::Crc::new();c.update(b);c.sum()};
            let iv=if m.vertices.len()<=65536 {
                let r:Vec<u16>=m.indices.iter().map(|&w|u16::try_from(w).unwrap()).collect();crc(bytemuck::cast_slice(&r))
            }else{crc(bytemuck::cast_slice(&m.indices))};
            assert!(FacadeVertex::supports(&m));
            let vb:Vec<_>=m.vertices.iter().map(FacadeVertex::encode).collect();
            writeln!(geo,"{p},{},{},{},{},{},{}",layer+1,face0-before,m.vertices.len(),m.indices.len(),crc(bytemuck::cast_slice(&vb)),iv).unwrap();
            for frame in &mut frames {frame.page(p,&m,&owner)}
            for t in m.scenery {tiles.push((p,t))}
        }));
        assert_eq!(face0,u32::from_le_bytes(raw_face_header(&raw)));
    }
    assert_eq!(p,22);tick_rows(&tiles);
    let mut out=output("pixels.csv","serial,x,y,flags,hits,tag,v0,face0,clipped,z,z2,id,addL,addR,snap256,tieFirst,u24,zL,zR,zsnap");
    for f in &frames{f.dump(&mut out);}
}
fn raw_face_header(raw:&[u8])->[u8;4]{
    let mut bytes=[0u8;12];ZlibDecoder::new(raw).read_exact(&mut bytes).unwrap();
    bytes[8..12].try_into().unwrap()
}
