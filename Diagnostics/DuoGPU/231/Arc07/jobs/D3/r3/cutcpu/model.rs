// Generated from selected CPU-only f230 functions, no application, GPU or Metal linkage.
#![allow(dead_code,unused_variables)]
use std::{cell::{Cell,RefCell}, fs::File, io::{BufRead,BufReader,BufWriter,Read,Write},ops::Range};
use bytemuck::{Pod,Zeroable};
use flate2::read::ZlibDecoder;
use glam::{Vec3,Vec4,Quat,Mat4};
#[repr(C)]
#[derive(Pod, Zeroable, Clone, Copy)]
pub struct Vertex {
    pub p: [f32; 3],
    pub n: [f32; 3],
    pub paint: [f32; 4],
    pub part: f32,
}
pub struct Tile {
    pub center: Vec3,
    pub radius: f32,
    pub reach: f32,
    pub id: usize,
    pub far: Range<u32>,
}

#[derive(Default)]
struct Mesh {vertices:Vec<Vertex>,indices:Vec<u32>,scenery:Vec<Tile>,tiles:Vec<Tile>,casters:Range<u32>}
impl Mesh {
    fn cluster(&mut self, first: usize) {
        // Group complete city instances by projected size. Restore the
        // facade tag before the GPU sees it. Roads never use a short range.
        let mut bins = std::collections::HashMap::with_capacity(520);
        let tag = |part: f32| {
            if (3.51..=3.53).contains(&part) {
                ((part - 3.5) * 100.).round() as usize
            } else {
                0
            }
        };
        for tri in self.indices.split_off(first).chunks_exact(3) {
            let v = &self.vertices[tri[0] as usize];
            let key = (
                tag(v.part),
                (v.p[0] / 448.).floor() as i32,
                (v.p[2] / 448.).floor() as i32,
            );
            bins.entry(key)
                .or_insert_with(Vec::new)
                .extend_from_slice(tri);
        }
        let mut bins: Vec<_> = bins.into_iter().collect();
        bins.sort_unstable_by_key(|(key, _)| *key);
        for ((detail, _, _), indices) in bins {
            let start = self.indices.len();
            self.indices.extend(indices);
            self.sector(start, None, 0.);
            self.scenery.last_mut().unwrap().reach = [f32::INFINITY, 2500., 5000., 10000.][detail];
        }
        for v in &mut self.vertices {
            if tag(v.part) > 0 {
                v.part = 3.5;
            }
        }
    }
    pub fn sector(&mut self, start: usize, pivot: Option<Vec3>, padding: f32) {
        if self.indices.len() == start {
            return;
        }
        let mut lo = Vec3::splat(f32::MAX);
        let mut hi = Vec3::splat(f32::MIN);
        let mut extent = 0f32;
        for i in &self.indices[start..] {
            let p = Vec3::from(self.vertices[*i as usize].p);
            lo = lo.min(p);
            hi = hi.max(p);
            extent = extent.max(p.length_squared());
        }
        let (center, radius) = if let Some(hub) = pivot {
            (hub, extent.sqrt())
        } else {
            ((lo + hi) * 0.5, (hi - lo).length() * 0.5)
        };
        self.scenery.push(Tile {
            center,
            radius: radius + padding + 0.05,
            reach: f32::INFINITY,
            id: self.scenery.len(),
            far: start as u32..self.indices.len() as u32,
        });
    }

}
#[repr(C)]
#[derive(Clone, Copy, Pod, Zeroable)]
pub(crate) struct SurveyVertex {
    pub(crate) xyz: [f32; 3],
    pub(crate) normal_class: [i8; 4],
    pub(crate) u: f32,
    pub(crate) vw: [i16; 2],
    pub(crate) info: f32,
}
pub(crate) const SURVEY_STRIDE: u64 = std::mem::size_of::<SurveyVertex>() as u64;
const _: () = assert!(
    SURVEY_STRIDE == 28
        && std::mem::offset_of!(SurveyVertex, xyz) == 0
        && std::mem::size_of::<Vertex>() == 44
);
impl SurveyVertex {
    pub(crate) fn quantize(v: &Vertex) -> Self {
        let [nx, ny, nz] = if v.n == [0.6, -0.8, 0.] {
            [0; 3]
        } else {
            v.n.map(|k| (k * 127.).round() as i8)
        };
        let class = if v.part == 3.5 { 127 } else { v.part as i8 };
        let [u, v1, w, info] = v.paint;
        let vw = [v1, w].map(|f| (f * 1024.).round() as i16);
        Self {
            xyz: v.p,
            normal_class: [nx, ny, nz, class],
            u,
            vw,
            info,
        }
    }
}

// Standalone Kovik faces all have part=3.5 and an integer material.
// Use the former class byte for that material. Keep every other bit and
// index in place; no vertex merging, welding or triangle reordering.
#[repr(C)]
#[derive(Clone, Copy, Pod, Zeroable)]
pub(crate) struct FacadeVertex {
    pub(crate) xyz: [f32; 3],
    pub(crate) normal_material: [i8; 4],
    pub(crate) u: f32,
    pub(crate) vw: [i16; 2],
}
pub(crate) const FACADE_STRIDE: u64 = std::mem::size_of::<FacadeVertex>() as u64;
const _: () = assert!(FACADE_STRIDE == 24);
impl FacadeVertex {
    pub(crate) fn supports(m: &Mesh) -> bool {
        !m.scenery.is_empty()
            && m.tiles.is_empty()
            && !m.vertices.is_empty()
            && m.vertices.iter().all(Self::eligible)
    }
    fn eligible(v: &Vertex) -> bool {
        let k = v.paint[3];
        v.part == 3.5 && (k as i8 as f32).to_bits() == k.to_bits()
    }
    pub(crate) fn encode(v: &Vertex) -> Self {
        let mut packed = SurveyVertex::quantize(v);
        packed.normal_class[3] = packed.info as i8;
        Self {
            xyz: packed.xyz,
            normal_material: packed.normal_class,
            u: packed.u,
            vw: packed.vw,
        }
    }
}


struct Pack<'a>(BufReader<ZlibDecoder<&'a [u8]>>);
impl<'a> Pack<'a> {
    fn open(b: &'a [u8]) -> Self {
        Self(BufReader::with_capacity(65536, ZlibDecoder::new(b)))
    }
    fn next<T: Pod>(&mut self) -> T {
        let mut v = T::zeroed();
        self.0.read_exact(bytemuck::bytes_of_mut(&mut v)).unwrap();
        v
    }
    fn append<T: Pod>(&mut self, dst: &mut Vec<T>) {
        let n = self.next::<u32>() as usize;
        let start = dst.len();
        dst.resize(start + n, T::zeroed());
        self.0
            .read_exact(bytemuck::cast_slice_mut(&mut dst[start..]))
            .unwrap();
    }
    fn slab<T: Pod>(&mut self) -> Vec<T> {
        let mut v = vec![];
        self.append(&mut v);
        v
    }
    fn done(&mut self) -> bool {
        self.0.fill_buf().unwrap().is_empty()
    }
}

fn flush(batch: &mut Mesh, emit: &mut dyn FnMut(Mesh)) {
    if batch.indices.is_empty() {
        return;
    }
    let mut page = std::mem::take(batch);
    page.cluster(0);
    page.casters = 0..page.indices.len() as u32;
    emit(page);
}

fn append_city(
    scene: &mut Mesh,
    instance: bool,
    bytes: &[u8],
    mut emit: Option<&mut dyn FnMut(Mesh)>,
) {
    let mut city = Pack::open(bytes);
    assert_eq!(&city.next::<[u8; 8]>(), b"KOVIK005");
    let [faces, nv, ni] = city.next::<[u32; 3]>();
    let mut batch = Mesh::default();
    let mut counts = (0, 0);
    #[cfg(test)]
    let clay = std::env::var_os("ATLAS_CLAY").is_some();
    for _ in 0..faces {
        let m = if let Some(push) = emit.as_deref_mut() {
            if batch.vertices.len() >= 1_000_000 {
                flush(&mut batch, push);
            }
            &mut batch
        } else {
            &mut *scene
        };
        let [n, detail, k, r, g, b] = city.next::<[u8; 6]>();
        let mut q = [[0f32; 3]; 4];
        let points = &mut q[..n as usize];
        city.0.read_exact(bytemuck::cast_slice_mut(points)).unwrap();
        assert!((3..=4).contains(&n) && detail <= 3);
        counts.0 += u32::from(n);
        counts.1 += (u32::from(n) - 2) * 3;
        let ribbon = (24..=27).contains(&k);
        #[cfg(test)]
        let (k, r, g, b) = if clay && !ribbon {
            (0, 184, 184, 184)
        } else {
            (k, r, g, b)
        };
        let [s, t, w] = if ribbon {
            city.next::<[f32; 3]>()
        } else {
            [0.; 3]
        };
        let [r, g, b] = [r, g, b].map(|c| (c as f32 / 255.).powi(2));
        let part = [3.5, 3.51, 3.52, 3.53][detail as usize];
        let i = m.vertices.len() as u32;
        // Window courses use a world-space tangent. Pixel derivatives of
        // the view-relative position jitter too much on distant façades.
        let mut normal = [0.6, -0.8, 0.];
        if (54..=60).contains(&k) {
            let a = Vec3::from(points[0]);
            let ab = Vec3::from(points[1]) - a;
            let ac = Vec3::from(points[2]) - a;
            if let Some(unit) = ab.cross(ac).try_normalize() {
                normal = unit.to_array();
            }
        }
        for (j, &p) in points.iter().enumerate() {
            let paint = if ribbon {
                [[s, s, t, t][j], [-0.5, 0.5, 0.5, -0.5][j] * w, w, k as f32]
            } else {
                [r, g, b, k as f32]
            };
            m.vertices.push(Vertex {
                p,
                n: normal,
                paint,
                part,
            });
        }
        m.indices.extend([i, i + 1, i + 2]);
        if n == 4 {
            m.indices.extend([i, i + 2, i + 3]);
        }
    }
    assert_eq!(counts, (nv, ni));
    if let Some(push) = emit {
        flush(&mut batch, push);
    }

    // The metadata tail is read and checked for shape but not rendered.
    let _=city.slab::<[f32;12]>();
    let _=city.slab::<[f32;4]>();
    let _=city.slab::<[f32;9]>();
    assert!(city.done());
}
#[derive(Clone, Copy)]
pub struct Pose {
    pub p: Vec3,
    pub v: Vec3,
    pub q: Quat,
    pub bank: f32,
    pub pitch: f32,
    pub yaw: f32,
}
pub const LEAD: f32 = 2.;
pub const DURATION: f32 = 21.;
pub const PHOTOS: [usize; 5] = [150, 264, 429, 504, 549]; // 30 Hz, excluding lead
pub const LABELS: [&str; 5] = [
    "Nora-01 港铁",
    "Nora-02 绿穹顶",
    "Nora-03 湖心",
    "Nora-04 东岸越顶",
    "Nora-05 高楼越顶",
];
pub fn frame_time(index: usize) -> f32 {
    (index as f32 - LEAD * 30.) / 30.
}

type Knot = (f64, [f64; 3], [f64; 3], [f64; 3], f64, f64);
const PATH: [Knot; 8] = [
    (
        -2.,
        [-825., 534., -2490.],
        [149., -18., -23.],
        [3., -1., 0.],
        0.,
        14.,
    ),
    (
        5.,
        [304., 371., -2703.],
        [175., -27., -38.],
        [6., -2., -4.3],
        -24.,
        15.8,
    ),
    (
        8.8,
        [1015., 263., -2867.],
        [199., -29., -45.],
        [6., 3., 4.5],
        31.,
        13.6,
    ),
    (
        11.1,
        [1484., 209., -2975.],
        [210., -17., -48.],
        [5., 2., 0.],
        10.,
        12.,
    ),
    (
        14.3,
        [2187., 167.6, -3122.],
        [227., -10., -47.],
        [5., 1., 0.],
        1.,
        10.65,
    ),
    (
        16.8,
        [2769., 152.6, -3238.],
        [241., 15., -44.],
        [2., 33., 1.],
        0.,
        7.8,
    ),
    (
        18.3,
        [3123., 207., -3300.],
        [231., 48., -40.],
        [-3., 0., 2.],
        0.,
        -1.,
    ),
    (
        21.,
        [3739., 321., -3398.],
        [226., 34., -33.],
        [-1., -4., 2.],
        6.,
        -1.,
    ),
];
pub fn at(t: f32) -> Pose {
    let t = (t as f64).clamp(PATH[0].0, DURATION as f64);
    let i = PATH[1..].partition_point(|k| k.0 < t);
    let (a, b) = (PATH[i], PATH[i + 1]);
    let h = b.0 - a.0;
    let u = (t - a.0) / h;
    let mut p = Vec3::ZERO;
    let mut v = Vec3::ZERO;
    for j in 0..3 {
        let (c0, c1, c2) = (a.1[j], h * a.2[j], 0.5 * h * h * a.3[j]);
        let (d, e, f) = (
            b.1[j] - c0 - c1 - c2,
            h * b.2[j] - c1 - 2. * c2,
            h * h * b.3[j] - 2. * c2,
        );
        let (c3, c4, c5) = (
            10. * d - 4. * e + 0.5 * f,
            -15. * d + 7. * e - f,
            6. * d - 3. * e + 0.5 * f,
        );
        p[j] = (c0 + u * (c1 + u * (c2 + u * (c3 + u * (c4 + u * c5))))) as f32;
        v[j] = ((c1 + u * (2. * c2 + u * (3. * c3 + u * (4. * c4 + u * 5. * c5)))) / h) as f32;
    }
    let ease = u * u * u * (10. + u * (-15. + 6. * u));
    let bank = (a.4 + ease * (b.4 - a.4)) as f32;
    let pitch = (a.5 + ease * (b.5 - a.5)) as f32;
    // Smooth chase heading offset for the harbour and dome, independent
    // of the aircraft velocity vector. No camera cuts at the markers.
    let pan = [0., -3.2, 2.15, 1., 1.5, 2.25, 0., 0.];
    let offset = (pan[i] + ease * (pan[i + 1] - pan[i])) as f32;
    let heading = v.x.atan2(-v.z);
    let q = Quat::from_rotation_y(-heading)
        * Quat::from_rotation_x((v.y / v.length()).asin())
        * Quat::from_rotation_z(-bank.to_radians());
    Pose {
        p,
        v,
        q,
        bank,
        yaw: heading.to_degrees() + offset,
        pitch,
    }
}
pub fn camera(p: Pose, aspect: f32) -> (Vec3, Mat4) {
    let rot =
        Quat::from_rotation_y(-p.yaw.to_radians()) * Quat::from_rotation_x(-p.pitch.to_radians());
    let eye = rot * Vec3::Z * 30.5;
    let proj = Mat4::perspective_infinite_reverse_rh(39f32.to_radians(), aspect, 0.55);
    (eye, proj * Mat4::look_at_rh(eye, Vec3::ZERO, Vec3::Y))
}
fn planes(vp: Mat4) -> [Vec4; 4] {
    let m = vp.transpose();
    let w = m.w_axis;
    [w + m.x_axis, w - m.x_axis, w + m.y_axis, w - m.y_axis]
        .map(|p| p / p.truncate().length().max(1e-5))
}

const PACKS:[&str;8]=["../../../../../../228/F406/work/f230/graphics/assets/atlas150/01.z","../../../../../../228/F406/work/f230/graphics/assets/atlas150/02.z","../../../../../../228/F406/work/f230/graphics/assets/atlas152/03.z","../../../../../../228/F406/work/f230/graphics/assets/atlas152/04.z","../../../../../../228/F406/work/f230/graphics/assets/atlas150/05.z","../../../../../../228/F406/work/f230/graphics/assets/atlas152/06.z","../../../../../../228/F406/work/f230/graphics/assets/atlas150/07.z","../../../../../../228/F406/work/f230/graphics/assets/atlas154/08.z"];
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
                let visible = |sides: &[Vec4; 4], tile: &Tile| {
            let c = tile.center - s.p;
            (c - eye).length_squared() <= (cutoff + tile.radius).powi(2)
                && sides
                    .iter()
                    .all(|side| side.dot(c.extend(1.)) >= -tile.radius)
        };
        let range = |tile: &Tile, ratio: f32| {
            tile.center.distance_squared(absolute) <= (tile.reach * ratio + tile.radius).powi(2)
        };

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
    let queries:Vec<_>=lines("../cut_queries.csv").collect();
    let commands:Vec<_>=lines("../../r2/expected_f.csv").collect();
    let mut serials:Vec<_>=queries.iter().map(|x|x[0]).collect();
    assert!(serials.iter().all(|&x|x==490));serials.sort();serials.dedup();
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
