// Generated from selected CPU-only f230 functions, no application, GPU or Metal linkage.
#![allow(dead_code,unused_variables,unused_imports)]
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

use std::{cell::UnsafeCell,env,rc::Rc,ops::Deref,panic::{catch_unwind,AssertUnwindSafe}};
type RenderPipelineStateRef=u8;
struct Programs {facade:u8,option231:Option<(&'static str,u8,&'static str,u8)>}
#[derive(PartialEq,Eq,Debug,Copy,Clone)]
enum MTLStorageMode{Shared,Other}
#[derive(PartialEq,Eq,Debug,Copy,Clone)]
enum MTLIndexType{UInt16,UInt32}
#[derive(PartialEq,Eq,Debug)]
enum MTLPrimitiveType{Triangle}
struct DeviceRef;
struct Memory{page:usize, kind:char, bytes:UnsafeCell<Vec<u8>>, mode:MTLStorageMode}
#[derive(Clone)]
struct Buffer(Rc<Memory>);
impl Deref for Buffer {type Target=Memory;fn deref(&self)->&Memory{self.0.as_ref()}}
fn buf(page:usize,kind:char,bytes:Vec<u8>)->Buffer{
    Buffer(Rc::new(Memory{page,kind,bytes:UnsafeCell::new(bytes),mode:MTLStorageMode::Shared}))
}
impl Memory{
    fn length(&self)->u64{unsafe{(*self.bytes.get()).len() as u64}}
    fn contents(&self)->*mut std::ffi::c_void{unsafe{(*self.bytes.get()).as_mut_ptr().cast()}}
    fn storage_mode(&self)->MTLStorageMode{self.mode}
}
mod gp219 {
    pub(super) fn crc(data:&[u8])->u32{
        let mut c=flate2::Crc::new();c.update(data);c.sum()
    }
}
mod render{
    use super::*;
    pub(super) fn shared(_: &DeviceRef,n:u64)->Result<Buffer,String>{
        Ok(buf(7,'s',vec![0xa5;n as usize]))
    }
}
type Row=(usize,u32,u32,u32,bool);
type RenderCommandEncoderRef=Encoder;
thread_local!{static SEEN:RefCell<Vec<Row>>=const{RefCell::new(Vec::new())};}
mod v3{
    use super::*;
    pub(super) fn observe_draw(m:&Geometry,width:u64,r:&Range<u32>){
        SEEN.with(|p|p.borrow_mut().push((m.page,r.start,r.end,width as u32,false)));
    }
}
struct Encoder {
    psos:RefCell<Vec<u8>>, vb:Cell<Option<usize>>, calls:RefCell<Vec<(usize,char,u64,u64)>>,
    ib:Buffer, vb7:Buffer,
}
impl Encoder{
    fn new(city:&[Geometry])->Self{
        SEEN.with(|p|p.borrow_mut().clear());
        Self{psos:RefCell::new(vec![]),vb:Cell::new(None),calls:RefCell::new(vec![]),ib:city[7].i.clone(),vb7:city[7].v.clone()}
    }
    fn set_render_pipeline_state(&self,p:&u8){self.psos.borrow_mut().push(*p)}
    fn set_vertex_buffer(&self,n:u64,v:Option<&Memory>,off:u64){
        assert_eq!((n,off),(0,0));let v=v.unwrap();
        assert_eq!(v.kind,'v');assert!(self.vb.replace(Some(v.page)).is_none());
        if v.page==7 {assert!(std::ptr::eq(v,&*self.vb7))}
    }
    fn draw_indexed_primitives(&self,kind:MTLPrimitiveType,count:u64,ty:MTLIndexType,index:&Memory,off:u64){
        assert_eq!(kind,MTLPrimitiveType::Triangle);
        assert_eq!(ty,MTLIndexType::UInt32);
        assert!(off%4==0 && count%3==0 && count>0);
        assert_eq!(Some(index.page),self.vb.take());
        assert_eq!(*self.psos.borrow().last().unwrap(),u8::from(index.page>0));
        if index.page==7 {
            assert!(off+4*count<=index.length());
            if index.kind=='i' { assert!(std::ptr::eq(index,&*self.ib)); }
            if index.kind=='s' {
                assert_eq!(count,1117725);
                let original=unsafe{std::slice::from_raw_parts(self.ib.contents().cast::<u8>().add(1517604),4470900)};
                let actual=unsafe{std::slice::from_raw_parts(index.contents().cast::<u8>().add(off as usize),4470900)};
                assert!(original==actual,"wrong physical bytes");
            }
        }
        self.calls.borrow_mut().push((index.page,index.kind,off,count));
    }
}
struct Geometry {
    page:usize,facade:bool,len:u32,index_type:MTLIndexType,i:Buffer,v:Buffer,
    witness219:Option<Buffer>,cuts219:Option<()>,generation219:u64,scenery:Vec<Tile>,
}
mod geometry{
    use super::*;
    impl Geometry{
            #[cfg(all(test, target_os="macos"))]
    pub(super) fn d3_main231(&self) -> &Buffer {
        assert!(self.facade && self.len == 1497126 && self.index_type == MTLIndexType::UInt32);
        assert!(self.witness219.is_none() && self.cuts219.is_none() && self.generation219 == 0);
        &self.i
    }


            pub(super) fn main_index_bytes219(&self) -> u32 {
        match self.index_type {
            MTLIndexType::UInt16 => 2,
            MTLIndexType::UInt32 => 4,
        }
    }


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
}
fn subset(m:&Geometry,e:&Encoder,t:&[Tile],select:impl Fn(&Tile)->bool){
    assert_eq!(m.page,0);
    for v in t.iter().filter(|v| select(v)){m.draw(e,v.far.clone())}
}
mod scene{
    use super::*;
    // Entire file is confined to a non-shipping, offline, unit-test copy.
#[cfg(all(test, target_os="macos"))]
pub(super) struct Lab231 {
    pub index231: Option<D3Index231>,
    mode: String,
    capture: bool,
    pub uses: usize,
    pub switches: usize,
    pub pages: usize,
    pub frames: usize,
    pub trace: Vec<(usize,u32,u32,u32,bool)>,
    pub source: &'static str,
    pub profile: u8,
}
#[cfg(all(test, target_os="macos"))]
thread_local! {
    static LAB: std::cell::RefCell<Option<Lab231>> = const { std::cell::RefCell::new(None) };
}
#[cfg(all(test, target_os="macos"))]
pub(super) fn arm231(mode:&str,capture:bool,index231:Option<D3Index231>) {
    assert!(index231.is_none() || (mode == "D3CUT" && capture));
    assert!(matches!(mode,"F"|"D3CUT"|"TILE"|"HLP"|"P1A"|"P1B"));
    LAB.with(|a|{
        assert!(a.borrow().is_none());
        *a.borrow_mut()=Some(Lab231{index231,mode:mode.to_string(),capture,uses:0,switches:0,pages:0,
            frames:0,trace:Vec::with_capacity(1024),source:"",profile:0});
    });
}
#[cfg(all(test, target_os="macos"))]
pub(super) fn retire231()->Lab231 {LAB.with(|a|a.borrow_mut().take().unwrap())}
#[cfg(all(test, target_os="macos"))]
fn lab231(city:&[Geometry], e:&Encoder, pipes:&Programs, town:&RenderPipelineStateRef,
          select:impl Fn(&Tile)->bool, enabled:bool,measured:bool)->bool {
    LAB.with(|cell|{
        let mut borrow=cell.borrow_mut();
        let Some(r)=borrow.as_mut() else {return false};
        assert!(enabled && city.len()==23);
        if measured {assert_eq!(r.frames,0); r.frames+=1;}
        // First-use initialization uses the same PSO, but no initialization sample enters the trace.
        if !measured {assert_eq!(r.frames,0);}
        let extra=matches!(r.mode.as_str(),"HLP"|"P1A"|"P1B");
        assert_eq!(extra,pipes.option231.is_some());
        if let Some((tag,lib,src,_))=pipes.option231.as_ref(){
            assert_eq!(*tag, if r.mode=="HLP" {"HLP"} else {"FC"});
            r.source=src;r.profile=*lib;
        }
        let d3cut = measured && r.mode == "D3CUT";
        if d3cut {
            let source = &city[7];
            assert!(source.facade && source.len == 1497126 && source.main_index_bytes219() == 4);
            assert_eq!(source.scenery.len(), 15);
            assert_eq!(source.scenery[1].far, 170763..379401);
            assert_eq!(source.scenery[2].far, 379401..565695);
            assert!(source.scenery.iter().all(&select));
        }
        let mut prev=None;
        for (page,m) in city.iter().enumerate() {
            assert_eq!(m.facade,page!=0);
            if page==0 {
                e.set_render_pipeline_state(town);
                subset(m,e,&m.scenery,&select);continue
            }
            let alt=match r.mode.as_str() {
                "P1A"=>(13..=17).contains(&page),
                "P1B"=>page!=19,
                "HLP"=>true,
                "F"|"D3CUT"|"TILE"=>false,
                _=>unreachable!(),
            };
            r.pages+=1;
            if prev.is_some_and(|v|v!=alt){r.switches+=1;}
            prev=Some(alt);
            let chosen=if alt {&pipes.option231.as_ref().unwrap().3} else {&pipes.facade};
            e.set_render_pipeline_state(chosen);
            let split=r.mode=="TILE";
            let mut emit=|ix:Range<u32>| {
                if ix.is_empty(){return}
                assert!(ix.start%3==0 && ix.end%3==0 && ix.end<=m.len);
                if d3cut && page == 7 && ix.start == 379401 && r.index231.is_some() {
                    assert!(r.capture && !alt);
                    let ordinal = r.trace.len();
                    r.index231.as_mut().unwrap().issue(m,e,&ix,ordinal);
                } else {
                    m.draw(e,ix.clone());
                }
                if alt {r.uses+=1}
                if measured && r.capture { r.trace.push((page,ix.start,ix.end,m.main_index_bytes219(),alt)); }
            };
            let mut ix=0..0;
            for t in m.scenery.iter().filter(|t|select(t)) {
                if split {emit(t.far.clone());continue}
                if ix.end != t.far.start {
                    emit(ix);ix=t.far.clone()
                } else {ix.end=t.far.end;}
            }
            if d3cut && page == 7 {
                assert_eq!(ix, 0..1497126);
                emit(0..379401);
                emit(379401..1497126);
            } else {
                emit(ix);
            }
        }
        if d3cut && r.capture {
            assert_eq!(r.trace.len(), 22);
            assert_eq!(r.trace[7], (7, 0, 379401, 4, false));
            assert_eq!(r.trace[8], (7, 379401, 1497126, 4, false));
        }
        assert_eq!(r.pages,22);
        assert!(r.switches<=2);
        if !measured {r.uses=0;r.switches=0;r.pages=0;}
        true
    })
}

// D3/R4. Reuse one dedicated shared allocation after every preceding command completed.
// The original upload, all vertex data and all non-target draws remain untouched.
#[cfg(all(test, target_os="macos"))]
pub(super) struct D3Index231 {
    original: Buffer,
    vertex: Buffer,
    scratch: Buffer,
    rep: usize,
    issued: Option<(bool, u64)>,
}
#[cfg(all(test, target_os="macos"))]
impl D3Index231 {
    const OFF: usize = 379401 * 4;
    const SIZE: usize = 1497126 * 4;
    const VERT: usize = 1000002 * 24;
    const SEQ: [char; 6] = ['O','S','Z','Z','S','O'];

    pub(super) fn new(d: &DeviceRef, m: &Geometry) -> Self {
        Self {
            original: m.d3_main231().clone(),
            vertex: m.v.clone(),
            scratch: super::render::shared(d, Self::SIZE as u64).expect("D3 shared scratch"),
            rep: 0,
            issued: None,
        }
    }
    fn ptr(buf: &Buffer, n: usize) -> *mut u8 {
        assert_eq!(buf.storage_mode(), MTLStorageMode::Shared);
        assert_eq!(buf.length(), n as u64);
        let p = buf.contents().cast::<u8>();
        assert!(!p.is_null());
        p
    }
    fn owner(&self, m: &Geometry) {
        assert!(std::ptr::eq(&*self.original, &**m.d3_main231()));
        assert!(std::ptr::eq(&*self.vertex, &*m.v));
    }
    fn arm(&self) -> char { Self::SEQ[self.rep - 1] }
    pub(super) fn stage(&mut self, m: &Geometry, rep: usize) {
        assert!(rep == self.rep + 1 && rep <= 6 && self.issued.is_none());
        self.owner(m);
        self.rep = rep;
        let src = Self::ptr(&self.original, Self::SIZE);
        let dst = Self::ptr(&self.scratch, Self::SIZE);
        let vb = Self::ptr(&self.vertex, Self::VERT);
        let outside = |p: *mut u8, n: usize| {
            (p as usize).checked_add(n).unwrap() <= dst as usize
                || (dst as usize).checked_add(Self::SIZE).unwrap() <= p as usize
        };
        assert!(outside(src, Self::SIZE) && outside(vb, Self::VERT));
        let z = self.arm() == 'Z';
        let (head, tail) = if z { (Self::SIZE-Self::OFF, 0) } else { (0, Self::OFF) };
        // SAFETY: shared immutable source, fresh nonaliasing destination, exact sizes
        // checked above. Prior user waited for completion. Both parts are initialized.
        unsafe {
            std::ptr::copy_nonoverlapping(src, dst.add(head), Self::OFF);
            std::ptr::copy_nonoverlapping(src.add(Self::OFF), dst.add(tail), Self::SIZE-Self::OFF);
        }
        self.check_bytes();
    }
    fn check_bytes(&self) -> [u32; 4] {
        use super::gp219::crc;
        let n = Self::SIZE - Self::OFF;
        // SAFETY: only called after full initialization and outside in-flight work.
        let (src, copy, v) = unsafe {
            (std::slice::from_raw_parts(Self::ptr(&self.original, Self::SIZE), Self::SIZE),
             std::slice::from_raw_parts(Self::ptr(&self.scratch, Self::SIZE), Self::SIZE),
             std::slice::from_raw_parts(Self::ptr(&self.vertex, Self::VERT), Self::VERT))
        };
        let z = self.arm() == 'Z';
        let (h, t) = if z { (n, 0) } else { (0, Self::OFF) };
        assert!(copy[h..h+Self::OFF] == src[..Self::OFF]);
        assert!(copy[t..t+n] == src[Self::OFF..]);
        let sums = [crc(src), crc(&src[Self::OFF..]), crc(copy), crc(v)];
        assert_eq!(sums, [749304532, 1680489433, if z { 3502568216 } else { 749304532 }, 4167147352]);
        sums
    }
    fn issue(&mut self, m: &Geometry, e: &Encoder, ix: &Range<u32>, ordinal: usize) {
        assert!(self.issued.is_none() && ordinal == 8 && *ix == (379401..1497126));
        self.owner(m);
        let use_copy = self.arm() != 'O';
        let index = if use_copy { &self.scratch } else { m.d3_main231() };
        let offset = if self.arm() == 'Z' { 0 } else { Self::OFF as u64 };
        assert_eq!(ix.len(), 1117725);
        assert!(offset + ix.len() as u64 * 4 <= index.length() && offset % 4 == 0);
        e.set_vertex_buffer(0, Some(&m.v), 0);
        e.draw_indexed_primitives(MTLPrimitiveType::Triangle, ix.len() as u64,
            MTLIndexType::UInt32, index, offset);
        super::v3::observe_draw(m, 4, ix);
        self.issued = Some((std::ptr::eq(&**index, &*self.scratch), offset));
    }
    pub(super) fn finish(&mut self, m: &Geometry, rep: usize, out: &mut impl std::io::Write) {
        self.owner(m);
        assert_eq!(self.rep, rep);
        let arm = self.arm();
        let (copy, off) = self.issued.take().expect("missing D3 binding");
        assert_eq!((copy,off), (arm!='O', if arm=='Z' {0} else {1517604}));
        let [src, suffix, scratch, vb] = self.check_bytes();
        writeln!(out,"490,{rep},{arm},7,8,379401,1497126,1117725,4,{},0,{off},5988504,{src},{suffix},{scratch},{vb}",u8::from(copy)).unwrap();
    }
}

    pub(super) fn invoke(c:&[Geometry],e:&Encoder,p:&Programs,measured:bool)->bool{
        lab231(c,e,p,&0,|t|t.radius>0.,true,measured)
    }
    pub(super) fn reset(){LAB.with(|s|*s.borrow_mut()=None)}
    pub(super) fn fault(case:&str){
        LAB.with(|s|{
            let mut b=s.borrow_mut();let state=b.as_mut().unwrap();let z=state.index231.as_mut().unwrap();
            match case {
                "same_allocation"=>{z.scratch=z.original.clone();z.stage(&crate::shadow(z),2)},
                "corrupt_padding"=>unsafe{*z.scratch.contents().cast::<u8>() ^= 1},
                "corrupt_bound"=>unsafe{*z.scratch.contents().cast::<u8>().add(1517604)^=1},
                "wrong_off"=>z.issued=Some((false,0)),
                "missing"=>z.issued=None,
                "duplicate"=>z.issued=Some((false,1517604)),
                "owner"=>z.original=z.scratch.clone(),
                _=>{}
            }
        });
    }
    pub(super) fn shadow_parts(z:&D3Index231)->(Buffer,Buffer){(z.original.clone(),z.vertex.clone())}
}
fn shadow(z:&scene::D3Index231)->Geometry{
    let (i,v)=scene::shadow_parts(z);
    Geometry {page:7,facade:true,len:1497126,index_type:MTLIndexType::UInt32,i,v,
        witness219:None,cuts219:None,generation219:0,scenery:vec![]}
}
struct Scene{city:Vec<Geometry>,planar_encoded:bool,upload:(u32,u64)}
impl Scene{fn v3_city(&self)->&[Geometry]{&self.city}
 fn uploaded(&self)->(u32,u64){self.upload}}
fn input(path:&str)->Vec<Vec<u32>>{
    std::fs::read_to_string(path).unwrap().lines().skip(1)
    .map(|s|s.split(',').take(5).map(|v|v.parse::<u32>().unwrap_or(0)).collect()).collect()
}
fn draws(path:&str)->Vec<Row>{
    input(path).into_iter().filter(|r|r[0]==490).map(|r|(r[1] as usize,r[2],r[3],r[4],false)).collect()
}
fn setup(case:&str, vb:&Buffer, ib:&Buffer)->Scene{
    let t=draws("../../r2/expected_tile.csv");
    let mut city:Vec<Geometry>=(0..23).map(|p| Geometry{
        page:p,facade:p!=0,len:0,scenery:vec![],witness219:None,cuts219:None,generation219:0,
        index_type:if p==3 {MTLIndexType::UInt16}else{MTLIndexType::UInt32},
        v:if p==7{vb.clone()}else{buf(p,'v',vec![])}, i:if p==7{ib.clone()}else{buf(p,'i',vec![])},
    }).collect();
    city[0].len=6;city[0].scenery.push(Tile{center:Vec3::ZERO,radius:1.,reach:0.,id:0,far:0..6});
    for r in input("../../r2/replay1/decoded_tiles.csv"){
        let p=r[0] as usize;let active=t.contains(&(p,r[2],r[3],4,false));
        city[p].len=r[3];
        city[p].scenery.push(Tile{center:Vec3::ZERO,radius:if active{1.}else{0.},reach:0.,id:r[1]as usize,far:r[2]..r[3]})
    }
    let a=&mut city[7];
    match case {
        "width"=>a.index_type=MTLIndexType::UInt16,
        "bounds"=>a.scenery[1].far.end+=3,
        "hidden"=>a.scenery[4].radius=0.,
        "generation"=>a.generation219=1,
        "witness"=>a.witness219=Some(ib.clone()),
        "short"=> a.i=buf(7,'i',vec![0;5988500]),
        "changed_source"=>a.i=buf(7,'i',vec![0;5988504]),
        "changed_vertex"=>a.v=buf(7,'v',vec![0;24000048]),
        "other_storage"=>a.i=Buffer(Rc::new(Memory{page:7,kind:'i',bytes:UnsafeCell::new(vec![0;5988504]),mode:MTLStorageMode::Other})),
        "draw_order"=>city[6].scenery[1].radius=0.,
        _=>{}
    }
    Scene{city,planar_encoded:case!="planar",upload:if case=="upload"{(1,123)}else{(0,0)}}
}
fn check_frame(e:&Encoder,want:&[Row],arm:char){
    let calls=e.calls.borrow();
    assert_eq!(calls.len(),want.len()+1);
    assert_eq!(calls[0],(0,'i',0,6));
    assert_eq!(*e.psos.borrow(),(0..23).map(|j|u8::from(j!=0)).collect::<Vec<_>>());
    for (n,&(p,a,b,w,alt)) in want.iter().enumerate(){
        assert!(!alt&&w==4);
        let k=if n==8 && (arm=='S'||arm=='Z') {'s'} else {'i'};
        let off=if n==8 && arm=='Z'{0}else{a as u64 * 4};
        assert_eq!(calls[n+1],(p,k,off,(b-a) as u64));
    }
    SEEN.with(|p|assert_eq!(p.borrow()[1..],*want));
}
mod review{
    use super::*;
    pub(super) fn one(case:&str, vb:&Buffer, ib:&Buffer) {
        let s=setup(case,vb,ib);
        let d=DeviceRef;
        let pipes=Programs{facade:1,option231:if case=="extra"{Some(("P1",2,"",2))}else{None}};
        let warm:usize=if case=="nowarm"{0}else{1};
        let reps:usize=if matches!(case,"legacy"|"F"|"one"){1}else{6};
        let capture=case!="time";let period=if case=="period"{1}else{0};
        let pts=vec![if case=="camera"{325}else{490}];
            let mode=env::var("SKYARC_LAB_GATE").unwrap_or_else(|_|String::from("F"));
    let relocate = match env::var_os("SKYARC_D3_RELOC") {
        None => false,
        Some(key) => {
            assert!(key == "1" && mode == "D3CUT");
            assert!(env::var("SKYARC_MOBILE_BUDGET").as_deref() == Ok("1"));
            true
        }
    };
    if mode == "D3CUT" {
        assert!(pts == [490] && period == 0 && warm == 1 && reps == (if relocate {6} else {1}) && capture);
        assert!(env::var_os("SKYARC_MOBILE_BUDGET").is_some());
        assert!(["ATLAS_REFERENCE", "ATLAS_DISTRICTS", "ATLAS_CLAY"]
            .iter().all(|k| env::var_os(k).is_none()));
    }

        let mut bindings=relocate.then(Vec::<u8>::new);
                    let mut job: Option<super::scene::D3Index231> = None;

        let cut=draws("../../r3/D3CUT.csv");let full=draws("../../r2/expected_f.csv");
        for rep in 0..(warm+reps){
            if rep==0 && !matches!(case,"run"|"legacy"|"F"){continue}
            let mut block=||{
                                    if relocate && rep >= warm {
                        let page = &s.v3_city()[7];
                        if rep == warm { job = Some(super::scene::D3Index231::new(&d, page)); }
                        job.as_mut().unwrap().stage(page, rep);
                    }
                    super::scene::arm231(&mode,capture && rep>=warm,job.take());

                if rep==0 {
                    for _ in 0..2 {
                        let e=Encoder::new(&s.city);assert!(scene::invoke(&s.city,&e,&pipes,false));
                        check_frame(&e,&full,'F');
                    }
                }
                if rep==1 && relocate && matches!(case,"duplicate"|"owner"|"same_allocation"){scene::fault(case)}
                let e=Encoder::new(&s.city);assert!(scene::invoke(&s.city,&e,&pipes,true));
                if rep==1 && relocate && matches!(case,"corrupt_padding"|"corrupt_bound"|"wrong_off"|"missing"){scene::fault(case)}
                                    let mut state=super::scene::retire231();
                    if relocate && rep >= warm {
                        assert!(state.trace.len()==22 && state.pages==22 && state.uses==0 && state.switches==0);
                        assert!(s.planar_encoded && s.uploaded() == (0,0));
                        let mut done = state.index231.take().unwrap();
                        done.finish(&s.v3_city()[7], rep, bindings.as_mut().unwrap());
                        job = Some(done);
                    } else {
                        assert!(state.index231.is_none());
                    }
                    assert_eq!(state.frames,1);

                let expected=if mode=="F"{&full}else{&cut};
                let k=if relocate && rep>0{['O','S','Z','Z','S','O'][rep-1]}else{'O'};
                check_frame(&e,expected,k);
                if rep>0{assert_eq!(state.trace,*expected)}else{assert!(state.trace.is_empty());}
                assert_eq!((state.switches,state.uses,state.pages),(0,0,22));
            };block();
        }
        if let Some(receipts)=bindings {
            let data=std::fs::read_to_string("../expected_binding.csv").unwrap();
            assert_eq!(std::str::from_utf8(&receipts).unwrap(),data.split_once('\n').unwrap().1);
            println!("Binding receipts and physical calls match all 132 requested draws, plus separate warm and two initialization snapshots.");
        }
    }
}
fn main(){
    let mut buf7=None;
    let mut page=5;
    let raw=std::fs::read("../../../../work/labcut/graphics/assets/atlas152/04.z").unwrap();
    append_city(&mut Mesh::default(),true,&raw,Some(&mut |m|{
        if page==7{
            assert_eq!(m.scenery.len(),15);
            assert_eq!(m.scenery[1].far,170763..379401);
            assert_eq!(m.scenery[2].far,379401..565695);
            let vertices:Vec<_>=m.vertices.iter().map(FacadeVertex::encode).collect();
            let v=bytemuck::cast_slice(&vertices);let i=bytemuck::cast_slice(&m.indices);
            assert_eq!((v.len(),gp219::crc(v)),(24000048,4167147352));
            assert_eq!((i.len(),gp219::crc(i)),(5988504,749304532));
            buf7=Some((buf(7,'v',v.to_vec()),buf(7,'i',i.to_vec())));
        }
        page+=1;
    }));
    let (vb,ib)=buf7.unwrap();
    let tests=[
        ("run",""),("legacy",""),("F",""),
        ("mode","key =="),("option","key =="),("one","pts =="),("period","pts =="),("time","pts =="),
        ("camera","pts =="),("nowarm","pts =="),("budget","SKYARC_MOBILE_BUDGET"),("atlas","ATLAS_REFERENCE"),
        ("width","self.facade"),("bounds","assertion"),("hidden","source.scenery.iter()"),
        ("generation","self.witness219"),("witness","self.witness219"),("short","assertion"),
        ("changed_source","assertion"),("changed_vertex","assertion"),("other_storage","assertion"),
        ("draw_order","assertion"),("extra","assertion"),("same_allocation","outside(src"),
        ("owner","ptr::eq"),("duplicate","self.issued.is_none()"),("missing","missing D3 binding"),
        ("wrong_off","assertion"),("corrupt_padding","copy[h"),("corrupt_bound","copy[t"),
        ("upload","s.planar_encoded"),("planar","s.planar_encoded"),
    ];
    for (case,want) in tests {
        for k in ["SKYARC_D3_RELOC","ATLAS_REFERENCE","ATLAS_DISTRICTS","ATLAS_CLAY"]{env::remove_var(k)}
        env::set_var("SKYARC_LAB_GATE",if case=="F"||case=="mode"{"F"}else{"D3CUT"});
        if case!="legacy" && case!="F"{env::set_var("SKYARC_D3_RELOC",if case=="option"{"bad"}else{"1"})}
        env::set_var("SKYARC_MOBILE_BUDGET",if case=="budget"{"0"}else{"1"});
        if case=="atlas"{env::set_var("ATLAS_REFERENCE","yes")}
        let prev=std::panic::take_hook();
        if !want.is_empty(){std::panic::set_hook(Box::new(|_|{}))}
        let out=catch_unwind(AssertUnwindSafe(||review::one(case,&vb,&ib)));
        std::panic::set_hook(prev);
        scene::reset();
        match out {
            Ok(())=>{assert!(want.is_empty(),"accepted {case}");println!("{case} accepted")},
            Err(msg)=>{
                let error=msg.downcast_ref::<String>().map(String::as_str).or_else(||msg.downcast_ref::<&str>().copied()).unwrap_or("");
                assert!(!want.is_empty() && error.contains(want),"wrong failure {case} {error}");
                println!("{case} rejected");
            }
        }
        assert_eq!(gp219::crc(unsafe{std::slice::from_raw_parts(ib.contents().cast::<u8>(),5988504)}),749304532);
    }
}
