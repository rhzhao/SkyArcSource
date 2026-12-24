#![allow(dead_code,unused_imports)]
mod world {pub type Vertex=[f32;11];} mod audit { use std::io::Read;
pub(super) const PAGES: usize = 23;
const MAGIC: &[u8; 8] = b"SKYFAR02";
pub(super) const NONE: u32 = u32::MAX;
/// Automatic: main view triangles to stay below, and tolerance in pixels.
const TARGET: f32 = 3.0e6;
const RANGE: [f32; 2] = [0.5, 1.5];
/// The mirror may deviate this much more, in its own pixels: waves blur it.
/// Over 21 views by day, dusk and night this changed the picture by 0.004 rms.
const REFLECTED: f32 = 2.;
/// Near plane. Nothing is judged closer than this.
const NEAR: f32 = 0.55;

#[derive(Clone, Copy, PartialEq, Debug, Default)]
pub(super) enum Detail {
    /// The shipping meshes.
    #[default]
    Off,
    /// Allowed deviation in rendered pixels.
    Fixed(f32),
    /// Chosen every frame from the number of triangles.
    Auto,
}
impl Detail {
    /// Menu order, also what is remembered between starts.
    pub const ALL: [(Self, &'static str); 4] = [(Self::Auto, "自动"), (Self::Fixed(0.5), "精细 0.5 像素"), (Self::Fixed(1.), "标准 1 像素"), (Self::Off, "关闭")];
    pub fn number(self) -> usize {
        Self::ALL.iter().position(|d| d.0 == self).unwrap_or(0)
    }
}

/// Chosen together: made by group `down`, replaced by group `up`.
#[repr(C)]
#[derive(Clone, Copy, bytemuck::Pod, bytemuck::Zeroable, Debug, PartialEq)]
pub(super) struct Batch {
    pub sphere: [f32; 4],
    pub down: u32,
    pub up: u32,
    /// First cluster and how many.
    pub first: u32,
    pub n: u32,
}
/// One page as it is stored.
#[derive(Default)]
pub(super) struct Pack {
    pub page: u32,
    /// The shipping mesh that this was made from, to the last bit.
    pub vertices: u32,
    pub indices: u32,
    pub crc: [u32; 2],
    /// Sphere at which the error is judged, and the error in metres.
    pub groups: Vec<[f32; 5]>,
    /// Entirely above the water first. `dry` of them.
    pub batches: Vec<Batch>,
    pub dry: u32,
    /// Bounds, and one past the last triangle.
    pub clusters: Vec<([f32; 4], u32)>,
    pub stride: u32,
    pub extra: Vec<u8>,
    pub index: Vec<u32>,
}
/// Of places, normals, colours and materials, and of the triangles. The phone
/// and the Mac build the same city to the last bit.
pub(super) fn crc(vertices: &[crate::world::Vertex], indices: &[u32]) -> [u32; 2] {
    [bytemuck::cast_slice(vertices), bytemuck::cast_slice(indices)].map(|b| {
        let mut c = flate2::Crc::new();
        c.update(b);
        c.sum()
    })
}
const HEAD: usize = 8 + 12 * 4;
impl Pack {
    /// Head in the clear, the rest deflated. Neighbouring indices are close,
    /// so their differences take one or two bytes.
    #[cfg(any(test, target_os = "macos"))]
    pub fn write(&self) -> Vec<u8> {
        let mut out = MAGIC.to_vec();
        for n in [self.page, self.vertices, self.indices, self.crc[0], self.crc[1], self.groups.len() as u32,
            self.batches.len() as u32, self.dry, self.clusters.len() as u32, self.stride, (self.extra.len() / self.stride as usize) as u32, self.index.len() as u32] {
            out.extend(n.to_le_bytes());
        }
        let mut body: Vec<u8> = vec![];
        body.extend(bytemuck::cast_slice::<_, u8>(&self.groups));
        body.extend(bytemuck::cast_slice::<_, u8>(&self.batches));
        for (s, end) in &self.clusters {
            body.extend(bytemuck::bytes_of(s));
            body.extend(end.to_le_bytes());
        }
        // Column by column, equal bytes meet.
        let stride = self.stride as usize;
        for k in 0..stride {
            body.extend(self.extra.iter().skip(k).step_by(stride));
        }
        let mut last = 0u32;
        for &i in &self.index {
            let d = i.wrapping_sub(last) as i32;
            last = i;
            let mut z = ((d << 1) ^ (d >> 31)) as u32;
            while z >= 128 {
                body.push(z as u8 | 128);
                z >>= 7;
            }
            body.push(z as u8);
        }
        let mut e = flate2::write::DeflateEncoder::new(out, flate2::Compression::new(8));
        std::io::Write::write_all(&mut e, &body).unwrap();
        e.finish().unwrap()
    }
}
/// A file that belongs to a mesh of this scene, not unpacked yet.
pub(super) struct Sealed {
    bytes: Vec<u8>,
    n: [usize; 12],
}
impl Sealed {
    pub fn parse(bytes: Vec<u8>) -> Option<Self> {
        if bytes.len() < HEAD || &bytes[..8] != MAGIC {
            return None;
        }
        let n: [usize; 12] = std::array::from_fn(|k| u32::from_le_bytes(bytes[8 + k * 4..12 + k * 4].try_into().unwrap()) as usize);
        let [_, vertices, _, _, _, groups, batches, dry, clusters, stride, more, indices] = n;
        // Deflate packs a thousandfold at best. No room is made for more.
        let body = [(groups, 20), (batches, 32), (clusters, 20), (more, stride), (indices, 1)]
            .iter()
            .try_fold(0usize, |sum, &(n, size)| sum.checked_add(n.checked_mul(size)?))?;
        (vertices > 0 && body / 1032 <= bytes.len() && matches!(stride, 24 | 28) && batches > 0 && dry <= batches && batches <= clusters && indices % 3 == 0)
            .then_some(Self { bytes, n })
    }
    /// Room for vertices that the shipping mesh does not have.
    pub fn extra(&self) -> u64 {
        (self.n[9] * self.n[10]) as u64
    }
    /// Whatever was edited, moved or painted since the file was made: this
    /// page stays with its own mesh until there is a new file.
    pub fn matches(&self, page: usize, vertices: &[crate::world::Vertex], indices: &[u32]) -> bool {
        self.n[..3] == [page, vertices.len(), indices.len()] && self.n[3..5] == crc(vertices, indices).map(|c| c as usize)
    }
    /// None when the file is damaged.
    pub fn unpack(&self, extra: &mut [u8], index: &mut [u32]) -> Option<(Vec<[f32; 5]>, Vec<Batch>, Vec<([f32; 4], u32)>)> {
        let [_, vertices, _, _, _, groups, batches, _, clusters, stride, more, indices] = self.n;
        assert!(extra.len() == stride * more && index.len() == indices);
        let mut body = vec![];
        flate2::read::DeflateDecoder::new(&self.bytes[HEAD..]).read_to_end(&mut body).ok()?;
        let mut at = 0;
        let mut take = |n: usize| {
            let s = body.get(at..at + n);
            at += n;
            s
        };
        let floats = |b: &[u8]| -> Vec<f32> { b.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect() };
        let g: Vec<[f32; 5]> = floats(take(groups * 20)?).chunks_exact(5).map(|g| g.try_into().unwrap()).collect();
        let b: Vec<Batch> = take(batches * 32)?.chunks_exact(32).map(bytemuck::pod_read_unaligned).collect();
        let c: Vec<([f32; 4], u32)> = take(clusters * 20)?
            .chunks_exact(20)
            .map(|c| (floats(&c[..16]).try_into().unwrap(), u32::from_le_bytes(c[16..].try_into().unwrap())))
            .collect();
        for (k, column) in take(stride * more)?.chunks_exact(more.max(1)).enumerate() {
            for (v, &b) in column.iter().enumerate() {
                extra[v * stride + k] = b;
            }
        }
        let mut rest = body.get(at..)?.iter();
        let mut last = 0u32;
        for i in index.iter_mut() {
            let (mut z, mut shift) = (0u32, 0);
            loop {
                let b = *rest.next()?;
                z |= u32::from(b & 127) << shift;
                if b < 128 { break; }
                shift += 7;
                if shift > 28 { return None; }
            }
            last = last.wrapping_add((z >> 1) ^ (z & 1).wrapping_neg());
            *i = last;
        }
        // Nothing the GPU follows may lead outside, and nothing is left out:
        // batch after batch, cluster after cluster, triangle after triangle.
        let mut next = 0;
        let good = rest.next().is_none()
            && index.iter().all(|&i| (i as usize) < vertices + more)
            && c[0].1 > 0
            && c.windows(2).all(|w| w[0].1 < w[1].1)
            && c.last().map_or(0, |c| c.1 as usize) * 3 == indices
            && b.iter().all(|b| {
                let follows = b.first as usize == next && b.n > 0;
                next += b.n as usize;
                follows && [b.down, b.up].iter().all(|&g| g == NONE || (g as usize) < groups)
            })
            && next == clusters;
        good.then_some((g, b, c))
    }
}
use std::cell::{Cell,RefCell}; struct Control{pages:Vec<()>,governor:RefCell<super::Governor>,learning:Cell<bool>,learnt:Cell<u32>,tolerance:Cell<f32>,last:Cell<u32>} impl Control{
    pub fn begin(&self, detail: Detail) -> Option<f32> {
        self.last.take();
        let t = self.steer(detail);
        self.tolerance.set(t.unwrap_or(0.));
        t
    }
    /// In use, 0 while everything is drawn the shipping way.
    pub fn tolerance(&self) -> f32 {
        self.tolerance.get()
    }
    fn steer(&self, detail: Detail) -> Option<f32> {
        // What was seen before a change of setting says nothing afterwards.
        if detail != Detail::Auto {
            self.learnt.take();
            self.learning.take();
        }
        if self.pages.is_empty() {
            return None;
        }
        match detail {
            Detail::Off => None,
            Detail::Fixed(t) => Some(t),
            Detail::Auto => {
                // It learns from its own frames only.
                let (mut g, last) = (self.governor.borrow_mut(), self.learnt.take());
                self.learning.set(true);
                Some(if last > 0 { g.update(last.into()) } else { g.tolerance })
            }
        }
    }
fn finish(&self,triangles:u32,mirror:bool){struct T{triangles:u32} let t=T{triangles};
        if !mirror && self.learning.take() {
            self.learnt.set(t.triangles);
        }
}}
#[test]
fn package(){
 for page in 0..PAGES{
 let bytes=std::fs::read(format!("../../packages/b232/iPhoneOS/SkyArc Apple.app/far/page{page:02}.far")).unwrap();
 assert!(bytes==std::fs::read(format!("../../data/far3/page{page:02}.far")).unwrap());
 assert!(Sealed::parse(std::fs::read(format!("../../data/far2/page{page:02}.far")).unwrap()).is_none());
 let f=Sealed::parse(bytes).unwrap();
 let raw=std::fs::read(format!("../../data/pages/page{page:02}.bin")).unwrap();
 let n:&[u32]=bytemuck::cast_slice(&raw[8..20]);
 let end=20+44*n[0] as usize;
 let orig:&[u32]=bytemuck::cast_slice(&raw[end..end+4*n[1] as usize]);
 let v:&[[f32;11]]=bytemuck::cast_slice(&raw[20..end]);
 assert!(f.matches(page,v,orig)); assert!(!f.matches((page+1)%23,v,orig));
 let mut ix=vec![0;f.n[11]];let mut ex=vec![0;f.extra() as usize];
 let (_,b,c)=f.unpack(&mut ex,&mut ix).unwrap();
 println!("page{page:02} OK stride={} batches={} dry={} clusters={} extra={} idx={}",f.n[9],b.len(),f.n[7],c.len(),ex.len(),ix.len());
 if page==0{
 let mut v=v.to_vec();
 let old=v[744911][1]; v[744911][1]=-20.;assert!(!f.matches(page,&v,orig));v[744911][1]=old;
 for i in 0..11{let t=v[744911][i];v[744911][i]=f32::from_bits(t.to_bits()^1);assert!(!f.matches(page,&v,orig));v[744911][i]=t;}
 let mut idx=orig.to_vec();idx[1]^=1;assert!(!f.matches(page,&v,&idx));
 for bit in [31,28,25,24] {let mut bytes=f.bytes.clone();bytes[48+bit/8]^=1<<(bit%8);println!("more flip {bit} accepted extra={:?}",Sealed::parse(bytes).filter(|s|s.matches(page,&v,orig)).map(|s|s.extra()));}
 let mut bytes=f.bytes.clone();bytes[36]^=1;
 if let Some(s)=Sealed::parse(bytes){println!("dry flip {} => {} matches={} unpack={}",f.n[7],s.n[7],s.matches(page,&v,orig),s.unpack(&mut ex,&mut ix).is_some());}
 }
 }
}
#[test]
fn switching(){
 let d=Control{pages:vec![()],governor:super::Governor::new(TARGET,RANGE).into(),learning:false.into(),learnt:0.into(),tolerance:0f32.into(),last:Default::default()};
 assert_eq!(d.begin(Detail::Auto),Some(1.));d.finish(5_000_000,true);d.finish(6_000_000,false);
 assert_eq!(d.begin(Detail::Off),None);
 for _ in 0..60{assert_eq!(d.begin(Detail::Fixed(0.5)),Some(0.5));d.finish(1_000_000,false);}
 let t=d.begin(Detail::Auto).unwrap();assert_eq!(t,1.);
 d.finish(0,false);assert_eq!(d.begin(Detail::Auto),Some(t));
 d.finish(1_000_000,false);assert!(d.begin(Detail::Auto).unwrap()<t);
 println!("first auto after 60 fixed frames {t}, prior Auto sample discarded");
}
#[test]
fn errors(){
 for (s,cap,calls,result) in [(100,100,vec![100],Ok((200,100))),(100,0,vec![100,0],Ok((100,0))),(100,-1,vec![100,0],Err(())),(0,-1,vec![0],Err(()))]{
 let mut seen=vec![];
 assert_eq!(retry(s,|n|{seen.push(n);if n as i64<=cap{Ok(100+n)}else{Err(())}}),result);
 assert_eq!(seen,calls);
 }
}
#[test]
fn direct_switches(){
 for detail in [Detail::Off,Detail::Fixed(1.)]{
 let d=Control{pages:vec![()],governor:super::Governor::new(TARGET,RANGE).into(),learning:false.into(),learnt:0.into(),tolerance:0f32.into(),last:Default::default()};
 d.begin(Detail::Auto);d.finish(6_000_000,false);d.begin(detail);
 assert!(!d.learning.get());assert_eq!(d.learnt.get(),0);assert_eq!(d.begin(Detail::Auto),Some(1.));
 }
}
#[cfg(test)]
mod tests {
    use super::*;

    /// Three levels over a strip of ground: 8 groups of 2 clusters are made
    /// into 4, those into 2, those into 1.
    fn strip() -> Pack {
        let mut p = Pack { stride: 24, vertices: 5000, indices: 3, crc: [7, 8], page: 1, ..Default::default() };
        let sphere = |a: f32, b: f32| [(a + b) * 50., 0., 0., (b - a) * 50. + 1.];
        // Group k of level l covers 2^l..: its error doubles each level.
        let group = |l: u32, k: u32| (0..l).map(|l| 8 >> l).sum::<u32>() + k;
        for l in 0..4u32 {
            for k in 0..8 >> l {
                let (a, b) = ((k << l) as f32, ((k + 1) << l) as f32);
                let s = sphere(a, b);
                p.groups.push([s[0], 0., 0., s[3] * (1. + l as f32 * 0.1), 0.1 * 2f32.powi(l as i32)]);
            }
        }
        for l in 0..5u32 {
            let n = (16 >> l).max(1);
            for k in 0..n {
                let w = 8. / n as f32;
                let (a, b) = (k as f32 * w, (k + 1) as f32 * w);
                let down = if l == 0 { NONE } else { group(l - 1, k * ((8 >> (l - 1)) as u32) / n) };
                let up = if l == 4 { NONE } else { group(l, k * (8 >> l) / n) };
                p.batches.push(Batch { sphere: sphere(a, b), down, up, first: p.clusters.len() as u32, n: 1 });
                p.index.extend([l, k, 0]);
                p.clusters.push((sphere(a, b), p.index.len() as u32 / 3));
            }
        }
        p.dry = p.batches.len() as u32;
        p.extra = (0..48).collect();
        p
    }
    /// What comes back is what was written. A damaged file or one of another
    /// city never reaches the GPU.
    #[test]
    fn only_whole_and_fitting_files_open() {
        let p = strip();
        let bytes = p.write();
        let open = |b: &[u8]| {
            let f = Sealed::parse(b.to_vec())?;
            if f.n != Sealed::parse(bytes.clone()).unwrap().n { return None; }
            let (mut e, mut i) = (vec![0; f.extra() as usize], vec![0; f.n[11]]);
            f.unpack(&mut e, &mut i).map(|o| (o, e, i))
        };
        let ((g, b, c), e, i) = open(&bytes).unwrap();
        assert!(g == p.groups && b == p.batches && c == p.clusters && e == p.extra && i == p.index);
        for n in 0..bytes.len() { assert!(open(&bytes[..n]).is_none(), "cut at {n}"); }
        let mut wrong = strip();
        wrong.index[4] = 5002; // two extra vertices: 5001 is the last
        assert!(open(&wrong.write()).is_none());
        wrong.index[4] = 5001;
        assert!(open(&wrong.write()).is_some());
        wrong.batches[3].up = 99;
        assert!(open(&wrong.write()).is_none());
        let mut wrong = strip();
        wrong.batches[3].n = 0;
        assert!(open(&wrong.write()).is_none(), "nothing to draw");
        let mut wrong = strip();
        wrong.batches[3].first += 1;
        assert!(open(&wrong.write()).is_none(), "a cluster twice, another never");
        let mut wrong = strip();
        wrong.clusters[4].1 = wrong.clusters[3].1;
        assert!(open(&wrong.write()).is_none(), "a cluster without triangles");
        let mut wrong = strip();
        wrong.batches.clear();
        wrong.dry = 0;
        assert!(Sealed::parse(wrong.write()).is_none(), "a page without anything to draw");
        // The highest bit of every number in the head.
        for k in 5..12 {
            let mut b = bytes.clone();
            b[8 + k * 4 + 3] ^= 128;
            assert!(Sealed::parse(b).is_none(), "asks for too much, {k}");
        }
    }
}
fn retry(spare:u64,mut fill:impl FnMut(u64)->Result<u64,()>)->Result<(u64,u64),()>{
        let (v, spare) = match fill(spare) {
            Err(_) if spare > 0 => (fill(0)?, 0),
            v => (v?, spare),
        };
Ok((v,spare))}
}
#[derive(Clone, Copy, Debug)]
pub struct Governor {
    pub target: f32,
    /// Finest and coarsest tolerance in pixels.
    pub range: [f32; 2],
    pub tolerance: f32,
    /// 1 on the way to the target, half as much each time it was overshot.
    /// Below `REST` it stands still.
    ease: f32,
    above: bool,
    /// Frames since the target was last crossed, or since standing still.
    calm: u32,
    /// How far off it was when it came to rest.
    held: f32,
}
const REST: f32 = 0.05;
impl Governor {
    pub fn new(target: f32, range: [f32; 2]) -> Self {
        Self { target, range, tolerance: 1f32.clamp(range[0], range[1]), ease: 1., above: false, calm: 0, held: 0. }
    }
    /// Call once per frame with the triangles of the last finished frame.
    pub fn update(&mut self, triangles: u64) -> f32 {
        if self.target <= 0. || !self.target.is_finite() {
            return self.tolerance;
        }
        // Twice the tolerance is a little less than half the triangles.
        let off = (triangles.max(1) as f32 / self.target).ln();
        // The count answers late and in steps. Going back and forth over the
        // target means there is nothing in between: come to rest.
        // At rest only `held` and the clock count, and it rests below the target.
        if self.ease >= REST && off.abs() > 0.03 && (off > 0.) != self.above {
            self.above = off > 0.;
            self.ease *= 0.5;
            if self.above {
                self.ease = self.ease.max(REST);
            }
            self.calm = 0;
        }
        self.calm = self.calm.saturating_add(1);
        if self.ease >= REST {
            // No turn for a second: the way is clear.
            if self.calm > 60 {
                self.ease = 1.;
            }
        } else if self.calm <= 4 {
            self.held = off; // the last steps are still on their way
        } else if off > 0.03 || (off - self.held).abs() > 0.05 {
            // The world has changed, or it stopped on the wrong side.
            (self.ease, self.calm, self.above) = (1., 0, off > 0.);
        } else if off.abs() > 0.1 && self.calm > 300 {
            (self.ease, self.calm) = (0.25, 0); // perhaps there is a way now
        }
        // Leave small differences alone, or it would never come to rest.
        let step = if off.abs() < 0.03 || self.ease < REST { 0. } else { (off * 0.15).clamp(-0.02, 0.02) * self.ease };
        self.tolerance = (self.tolerance * step.exp()).clamp(self.range[0], self.range[1]);
        self.tolerance
    }
}
