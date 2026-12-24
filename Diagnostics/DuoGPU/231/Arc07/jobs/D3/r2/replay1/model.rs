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

const PACKS:[&str;8]=["/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/atlas150/01.z","/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/atlas150/02.z","/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/atlas152/03.z","/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/atlas152/04.z","/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/atlas150/05.z","/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/atlas152/06.z","/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/atlas150/07.z","/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/atlas154/08.z"];
const SERIALS:[usize;123]=[211, 289, 290, 291, 292, 293, 294, 295, 296, 297, 298, 299, 300, 301, 302, 303, 304, 305, 306, 307, 308, 309, 310, 311, 312, 313, 314, 315, 316, 317, 318, 319, 320, 321, 322, 323, 324, 325, 326, 327, 328, 329, 330, 331, 332, 333, 334, 335, 336, 337, 338, 339, 340, 341, 342, 343, 344, 345, 346, 347, 348, 490, 520, 521, 522, 523, 524, 525, 526, 527, 528, 529, 530, 531, 532, 533, 534, 535, 536, 537, 538, 539, 540, 541, 542, 543, 544, 545, 546, 547, 548, 549, 550, 551, 552, 553, 554, 555, 556, 557, 558, 559, 560, 561, 562, 563, 564, 565, 566, 567, 568, 569, 570, 571, 572, 573, 574, 575, 576, 577, 578, 579, 610];
mod lab218 {
    use super::*;
    thread_local!(pub static FAULT:Cell<u8>=const{Cell::new(0)});
    #[derive(Clone,Copy,PartialEq,Eq)]
    pub enum Arm { F, A }
    pub fn arm()->Arm { if FAULT.get()==16 {Arm::A} else {Arm::F} }
    pub fn actual_for(id:u8)->&'static str {
        if id==2 && FAULT.get()!=17 {"F"} else {"A!compile"}
    }
    pub fn lib_sha(id:u8)->&'static str {
        if id==2 && FAULT.get()!=18 {"d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378"} else {"wrong"}
    }
}
mod v3 {
    pub fn observe_draw<T>(_:&T,_:u64,_:&std::ops::Range<u32>){}
}
mod simulation {
    use super::*;
    use super::lab218::Arm;
    #[derive(PartialEq,Eq,Debug,Clone,Copy)]
    enum MTLIndexType { UInt16,UInt32 }
    #[derive(PartialEq,Eq,Debug)]
    enum MTLPrimitiveType { Triangle }
    #[derive(Clone,Copy)]
    struct Buf { page:usize, bytes:u64 }
    struct Geometry { v:Buf,i:Buf,index_type:MTLIndexType,scenery:Vec<Tile>,facade:bool }
    #[derive(PartialEq,Eq,Debug,Clone)]
    struct Cmd {page:usize,lo:u32,hi:u32,width:u64,byte_offset:u64}
    #[derive(Default,PartialEq,Eq,Debug)]
    struct RenderCommandEncoderRef {
        bindings:RefCell<Vec<usize>>, psos:RefCell<Vec<u8>>, draws:RefCell<Vec<Cmd>>,
    }
    type Encoder=RenderCommandEncoderRef;
    impl Encoder {
        fn set_render_pipeline_state(&self,v:&u8){self.psos.borrow_mut().push(*v);}
        fn set_vertex_buffer(&self,slot:u64,b:Option<&Buf>,off:u64){
            assert_eq!((slot,off),(0,0)); self.bindings.borrow_mut().push(b.unwrap().page);
        }
        fn draw_indexed_primitives(&self,ty:MTLPrimitiveType,n:u64,it:MTLIndexType,b:&Buf,offset:u64) {
            let w=if it==MTLIndexType::UInt16{2}else{4};
            assert_eq!(ty,MTLPrimitiveType::Triangle);
            assert!(n>0 && n%3==0 && offset%w==0 && (offset/w)%3==0);
            assert!(n.checked_mul(w).and_then(|size|offset.checked_add(size)).is_some_and(|end|end<=b.bytes));
            assert_eq!(self.psos.borrow().last(),Some(if b.page==0 {&0}else{&1}));
            assert_eq!(self.bindings.borrow().last(),Some(&b.page));
            assert_eq!(self.bindings.borrow().len(),self.draws.borrow().len()+1);
            let lo=u32::try_from(offset/w).unwrap();
            let hi=lo.checked_add(u32::try_from(n).unwrap()).unwrap();
            self.draws.borrow_mut().push(Cmd{page:b.page,lo,hi,width:w,byte_offset:offset});
        }
    }
    impl Geometry {
    pub fn draw(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>) {
        if ix.is_empty() {
            return;
        }
        let width = match self.index_type {
            MTLIndexType::UInt16 => 2,
            MTLIndexType::UInt32 => 4,
        };
        enc.set_vertex_buffer(0, Some(&self.v), 0);
        enc.draw_indexed_primitives(
            MTLPrimitiveType::Triangle,
            ix.len() as u64,
            self.index_type,
            &self.i,
            u64::from(ix.start) * width,
        );
        super::v3::observe_draw(self,width,&ix);
    }

    }
fn subset<'a>(
    m: &Geometry,
    e: &Encoder,
    tiles: &'a [Tile],
    mut visible: impl FnMut(&'a Tile) -> bool,
) {
    let mut ix: Range<u32> = 0..0;
    for t in tiles.iter().filter(|t| visible(t)) {
        if ix.end != t.far.start {
            m.draw(e, ix);
            ix = t.far.clone()
        } else {
            ix.end = t.far.end;
        }
    }
    m.draw(e, ix);
}

    struct Pipes { facade:u8 }
    struct V {camera:u8,period:u8,quality:u8,rays:bool,map:bool,preview:bool}
    struct Target {size:[u32;2],gp219:Option<()>}
    struct Uniforms {origin:[f32;4]}
    struct Session {weather:u8,visibility:u8}
    struct Stats {library:u8}
    struct Scene {city:Vec<Geometry>,experiment218:Stats}
    impl Scene {
        fn run(&mut self, fault:u8, old:bool, clip:[Vec4;4],visible:impl Fn(&[Vec4;4],&Tile)->bool,
               range:impl Fn(&Tile,f32)->bool) -> (bool,Encoder) {
            let encoder=Encoder::default();
            let e=&encoder;
            let pipes=Pipes{facade:1};let town=&0u8;
            let measured=fault!=1; let map=fault==2;let quad=fault==5;let arc49=fault==6;
            let v=V{map:fault==3,preview:fault==4,camera:u8::from(fault==7),
                period:u8::from(fault==8),quality:if fault==9 {2} else {1},rays:fault!=10};
            let t=Target{size:if fault==11 {[2853,2007]} else {[1536,1081]},gp219:(fault==21).then_some(())};
            let u=Uniforms{origin:[0.,0.,0.,if fault==12 {1.} else {0.}]};
            let hardware=(fault!=13).then_some(());
            let flight=Session{weather:u8::from(fault==14),visibility:u8::from(fault==15)};
            let session=(fault!=22).then_some(&flight);
            lab218::FAULT.set(fault);
            self.experiment218.library=if fault==19 {1} else {2};
            let mode219=(fault==20).then_some(());
            let v3_tap=fault==23;
            let detail=1.;
            let active=if old {
            for m in &self.city {
                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
                subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
            }

                false
            } else {
            // D3 R2. Only the isolated macOS test process may opt in.
            #[cfg(all(test, target_os = "macos"))]
            let split231 = {
                static REQUEST: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
                let requested = *REQUEST.get_or_init(|| {
                    std::env::var_os("SKYARC_D3_TILE").as_deref() == Some(std::ffi::OsStr::new("1"))
                        && std::env::var_os("SKYARC_TEST_ID").is_some()
                        && std::env::var_os("SKYARC_MOBILE_BUDGET").is_some()
                        && ["ATLAS_REFERENCE", "ATLAS_DISTRICTS", "ATLAS_CLAY"]
                            .iter().all(|k| std::env::var_os(k).is_none())
                });
                requested && measured && !map && !v.map && !v.preview && !quad && !arc49
                    && v.camera == 0 && v.period == 0 && v.quality == 1 && v.rays
                    && t.size == [1536, 1081] && u.origin[3] == 0. && hardware.is_some()
                    && session.is_some_and(|s| s.weather == 0 && s.visibility == 0)
                    && super::lab218::arm() == Arm::F && self.experiment218.library == 2
                    && super::lab218::actual_for(2) == "F"
                    && super::lab218::lib_sha(2)
                        == "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378"
                    && mode219.is_none() && !v3_tap && t.gp219.is_none()
            };
            #[cfg(not(all(test, target_os = "macos")))]
            let split231 = false;
            for m in &self.city {
                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
                if split231 && m.facade {
                    for tile in &m.scenery {
                        if visible(&clip, tile) && range(tile, detail) && !tile.far.is_empty() {
                            m.draw(e, tile.far.clone());
                        }
                    }
                } else {
                    subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
                }
            }

                split231
            };
            (active,encoder)
        }
    }
    fn crc(bytes:&[u8])->u32 {
        let mut crc=flate2::Crc::new(); crc.update(bytes); crc.sum()
    }
    fn synthetic(page:usize,n:usize,it:MTLIndexType)->Geometry {
        let mut at=0;
        let scenery=(0..n).map(|id|{
            let start=at;
            at+=if id==3 {0} else {3*(1+((page+id)%4) as u32)};
            Tile{center:Vec3::ZERO,radius:1.,reach:f32::INFINITY,id,far:start..at}
        }).collect();
        let width=if it==MTLIndexType::UInt16 {2} else {4};
        Geometry{v:Buf{page,bytes:1000},i:Buf{page,bytes:at as u64*width},
                 index_type:it,scenery,facade:page!=0}
    }
    fn synth(enabled:bool) {
        use MTLIndexType::*;
        let mut scene=Scene{city:vec![synthetic(0,12,UInt32),synthetic(1,12,UInt32),
            synthetic(2,12,UInt16),synthetic(3,0,UInt32)],experiment218:Stats{library:0}};
        let c=[Vec4::ZERO;4];
        let all=|_:&[Vec4;4],_:&Tile|true;
        let any=|_:&Tile,_:f32|true;
        let (_,base)=scene.run(0,true,c,all,any);
        for fault in 1..=23 {
            let (active,out)=scene.run(fault,false,c,all,any);
            assert!(!active && out==base,"gate {fault}");
        }
        for mask in 0..4096usize {
            let visible=|_:&[Vec4;4],t:&Tile|mask & (1<<t.id)!=0;
            let range=|t:&Tile,_:f32|t.id!=9 || mask & 1==0;
            let (_,orig)=scene.run(0,true,c,visible,range);
            let (on,new)=scene.run(0,false,c,visible,range);
            assert_eq!(on,enabled);
            assert_eq!(orig.psos,new.psos);
            assert_eq!(*new.psos.borrow(),[0,1,1,1]);
            if !enabled {assert_eq!(orig,new);continue;}
            let actual=new.draws.into_inner();
            let mut expected:Vec<_>=orig.draws.into_inner().into_iter().filter(|d|d.page==0).collect();
            for page in &scene.city[1..] {
                for t in &page.scenery {
                    if t.far.is_empty() || !visible(&c,t) || !range(t,1.) {continue;}
                    let width=if page.index_type==UInt16 {2} else {4};
                    expected.push(Cmd{page:page.i.page,lo:t.far.start,hi:t.far.end,width,byte_offset:u64::from(t.far.start)*width});
                }
            }
            assert_eq!(actual,expected);
        }
        println!("passed 4096 visibility masks, UInt16/UInt32, empty tile/page, varying range, unchanged sentinel base, 23 exclusions, enabled={enabled}");
    }
    fn load()->Scene {
        let mut city=vec![synthetic(0,0,MTLIndexType::UInt32)];
        let mut info=BufWriter::new(File::create_new("geometry.csv").unwrap());
        let mut tiles=BufWriter::new(File::create_new("decoded_tiles.csv").unwrap());
        writeln!(info,"page,layer,tiles,vertices,indices,index_bytes,vertex_bytes,index_buffer_bytes,vertex_crc32,index_crc32,max_index").unwrap();
        writeln!(tiles,"page,tile,first_index,end_index,cx,cy,cz,radius,reach").unwrap();
        for (layer,file) in PACKS.iter().enumerate() {
            let bytes=std::fs::read(file).unwrap();
            append_city(&mut Mesh::default(),true,&bytes,Some(&mut |m| {
                let page=city.len();
                assert!(FacadeVertex::supports(&m));
                let n=m.vertices.len();
                let v:Vec<_>=m.vertices.iter().map(FacadeVertex::encode).collect();
                assert!(v.iter().all(|a|a.xyz.iter().all(|p|p.is_finite())));
                let vhash=crc(bytemuck::cast_slice(&v));
                let max=*m.indices.iter().max().unwrap();
                assert!((max as usize)<n && m.indices.len()%3==0);
                let (it,w,ihash)=if n<=65536 {
                    let narrow:Vec<_>=m.indices.iter().map(|&i|u16::try_from(i).unwrap()).collect();
                    assert!(narrow.iter().zip(&m.indices).all(|(&a,&b)|u32::from(a)==b));
                    (MTLIndexType::UInt16,2,crc(bytemuck::cast_slice(&narrow)))
                } else {
                    (MTLIndexType::UInt32,4,crc(bytemuck::cast_slice(&m.indices)))
                };
                let mut at=0;
                for (id,t) in m.scenery.iter().enumerate() {
                    let lo=t.far.start;let hi=t.far.end;
                    assert!(t.id==id && lo==at && lo<hi && hi%3==0);
                    at=hi;
                    let [x,y,z]=t.center.to_array();
                    writeln!(tiles,"{page},{id},{lo},{hi},{x},{y},{z},{},{}",t.radius,t.reach).unwrap();
                }
                let nv=n*24;
                let ni=m.indices.len()*w;
                assert_eq!(at as usize,m.indices.len());
                writeln!(info,"{page},{},{},{},{at},{w},{nv},{ni},{vhash},{ihash},{max}",layer+1,m.scenery.len(),n).unwrap();
                city.push(Geometry{v:Buf{page,bytes:nv as u64},i:Buf{page,bytes:ni as u64},
                    index_type:it,facade:true,scenery:m.scenery});
            }));
        }
        assert_eq!(city.len(),23);
        assert_eq!(city.iter().map(|p|p.scenery.len()).sum::<usize>(),455);
        Scene{city,experiment218:Stats{library:2}}
    }
    pub fn main() {
        let enabled=std::env::args().nth(1).unwrap()=="on";
        synth(enabled);
        if !enabled {return}
        let mut world=load();
        let mut files=["raw_f.csv","raw_tile.csv"].map(|f|BufWriter::new(File::create_new(f).unwrap()));
        for f in &mut files {writeln!(f,"serial,page,first_index,end_index,index_bytes,byte_offset,draw0").unwrap();}
        let mut poses=BufWriter::new(File::create_new("poses.csv").unwrap());
        writeln!(poses,"serial,t,px,py,pz,eye_x,eye_y,eye_z").unwrap();
        for serial in SERIALS {
            let j=serial-1;
            let stamp=frame_time(j);
            let ticks=((stamp+LEAD)*120.).round() as u32;
            let s=at(ticks as f32/120.-LEAD);
            let (eye,vp)=camera(s,2853./2007.);
            let absolute=s.p+eye;
            let cutoff=f32::INFINITY;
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

            writeln!(poses,"{serial},{stamp},{},{},{},{},{},{}",s.p.x,s.p.y,s.p.z,eye.x,eye.y,eye.z).unwrap();
            let (_,orig)=world.run(0,true,clip,visible,range);
            let (active,split)=world.run(0,false,clip,visible,range);
            assert!(active);
            assert_eq!(orig.psos,split.psos);
            assert_eq!(orig.psos.borrow().len(),23);
            let f=orig.draws.into_inner();
            let t=split.draws.into_inner();
            // Per-parent cursor proof. No range can straddle an original gap.
            let mut next=0;
            for parent in &f {
                let mut cursor=parent.lo;
                while cursor<parent.hi {
                    let part=&t[next];
                    assert_eq!((part.page,part.width,part.lo),(parent.page,parent.width,cursor));
                    assert!(cursor<part.hi && part.hi<=parent.hi);
                    cursor=part.hi;
                    next+=1;
                }
                assert_eq!(cursor,parent.hi);
            }
            assert_eq!(next,t.len());
            for (file,seq) in files.iter_mut().zip([&f,&t]) {
                for (i,d) in seq.iter().enumerate() {
                    writeln!(file,"{serial},{},{},{},{},{},{i}",d.page,d.lo,d.hi,d.width,d.byte_offset).unwrap();
                }
            }
        }
        println!("passed 123 f230 packet/pose replays including exact original subset and original draw call bodies");
    }
}
fn main() {simulation::main()}
