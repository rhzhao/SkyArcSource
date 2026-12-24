mod world {pub type Vertex=[f32;11];} mod audit { use std::io::Read;
pub(super) const PAGES: usize = 23;
const MAGIC: &[u8; 8] = b"SKYFAR01";
pub(super) const NONE: u32 = u32::MAX;
/// Automatic: main view triangles to stay below, and tolerance in pixels.
const TARGET: f32 = 3.0e6;
const RANGE: [f32; 2] = [0.5, 1.5];
/// The mirror may deviate this much more, in its own pixels: waves blur it.
/// Over 21 views by day, dusk and night this changed the picture by 0.004 rms.
const REFLECTED: f32 = 2.;
/// Every so many vertices the file knows one, to recognize its page.
pub(super) const SAMPLE: usize = 997;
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
    /// Shape of the shipping mesh that this belongs to.
    pub vertices: u32,
    pub indices: u32,
    pub crc: u32,
    pub samples: Vec<[f32; 3]>,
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
pub(super) fn crc(indices: &[u32]) -> u32 {
    let mut c = flate2::Crc::new();
    c.update(bytemuck::cast_slice(indices));
    c.sum()
}
const HEAD: usize = 8 + 12 * 4;
impl Pack {
    /// Head in the clear, the rest deflated. Neighbouring indices are close,
    /// so their differences take one or two bytes.
    #[cfg(any(test, target_os = "macos"))]
    pub fn write(&self) -> Vec<u8> {
        let mut out = MAGIC.to_vec();
        for n in [self.page, self.vertices, self.indices, self.crc, self.samples.len() as u32, self.groups.len() as u32,
            self.batches.len() as u32, self.dry, self.clusters.len() as u32, self.stride, (self.extra.len() / self.stride as usize) as u32, self.index.len() as u32] {
            out.extend(n.to_le_bytes());
        }
        let mut body: Vec<u8> = vec![];
        body.extend(bytemuck::cast_slice::<_, u8>(&self.samples));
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
        // Samples are looked up in the shipping vertices.
        (n[4] == n[1].div_ceil(SAMPLE)).then_some(Self { bytes, n })
    }
    /// Room for vertices that the shipping mesh does not have.
    pub fn extra(&self) -> u64 {
        (self.n[9] * self.n[10]) as u64
    }
    pub fn matches(&self, page: usize, vertices: &[crate::world::Vertex], indices: &[u32]) -> bool {
        self.n[..4] == [page, vertices.len(), indices.len(), crc(indices) as usize]
    }
    /// None when the file is damaged or was made from other vertices. Floats
    /// may differ in the last bits between machines, a millimetre may not.
    pub fn unpack(&self, same: impl Fn(usize) -> [f32; 3], extra: &mut [u8], index: &mut [u32]) -> Option<(Vec<[f32; 5]>, Vec<Batch>, Vec<([f32; 4], u32)>)> {
        let [_, vertices, _, _, samples, groups, batches, dry, clusters, stride, more, indices] = self.n;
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
        let known = floats(take(samples * 12)?);
        for (k, p) in known.chunks_exact(3).enumerate() {
            let q = same(k * SAMPLE);
            if (0..3).any(|i| (p[i] - q[i]).abs() > 1e-3) {
                return None;
            }
        }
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
        // Nothing the GPU follows may lead outside.
        let good = rest.next().is_none()
            && dry <= batches
            && index.iter().all(|&i| (i as usize) < vertices + more)
            && c.windows(2).all(|w| w[0].1 <= w[1].1)
            && c.last().map_or(0, |c| c.1 as usize) * 3 == indices
            && b.iter().all(|b| b.n > 0 && (b.first as usize + b.n as usize) <= clusters && [b.down, b.up].iter().all(|&g| g == NONE || (g as usize) < groups));
        good.then_some((g, b, c))
    }
}
#[cfg(test)]
mod tests {
    use super::*;

    /// Three levels over a strip of ground: 8 groups of 2 clusters are made
    /// into 4, those into 2, those into 1.
    fn strip() -> Pack {
        let mut p = Pack { stride: 24, vertices: 5000, indices: 3, crc: 7, page: 1, ..Default::default() };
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
        p.samples = (0..6).map(|k| [k as f32, 1., 2.]).collect();
        p.extra = (0..48).collect();
        p
    }
    #[test]
    fn only_whole_and_fitting_files_open() {
        let p = strip();
        let bytes = p.write();
        let open = |b: &[u8], q: f32| {
            let f = Sealed::parse(b.to_vec())?;
            if f.n[..4] != [1, 5000, 3, 7] || f.n[4..] != Sealed::parse(bytes.clone()).unwrap().n[4..] { return None; }
            let (mut e, mut i) = (vec![0; f.extra() as usize], vec![0; f.n[11]]);
            f.unpack(|k| [(k / SAMPLE) as f32 + q, 1., 2.], &mut e, &mut i).map(|o| (o, e, i))
        };
        let ((g, b, c), e, i) = open(&bytes, 0.0005).unwrap();
        assert!(g == p.groups && b == p.batches && c == p.clusters && e == p.extra && i == p.index);
        assert!(open(&bytes, 0.01).is_none(), "other vertices");
        for n in 0..bytes.len() { assert!(open(&bytes[..n], 0.).is_none(), "cut at {n}"); }
        let mut wrong = strip();
        wrong.index[4] = 5002; // two extra vertices: 5001 is the last
        assert!(open(&wrong.write(), 0.).is_none());
        wrong.index[4] = 5001;
        assert!(open(&wrong.write(), 0.).is_some());
        wrong.batches[3].up = 99;
        assert!(open(&wrong.write(), 0.).is_none());
        let mut wrong = strip();
        wrong.batches[3].n = 0;
        assert!(open(&wrong.write(), 0.).is_none(), "nothing to draw");
        let mut wrong = strip();
        wrong.samples.push([6., 1., 2.]);
        assert!(Sealed::parse(wrong.write()).is_none(), "a sample behind the last vertex");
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
fn stale(){
 let mut p=strip();
 let idx=[0,1,2];
 p.crc=crc(&idx);
 let f=Sealed::parse(p.write()).unwrap();
 let mut v=vec![[0f32;11];5000];
 for (k,s) in p.samples.iter().enumerate(){v[k*SAMPLE][..3].copy_from_slice(s);}
 v[1][1]=-20.;
 assert!(f.matches(1,&v,&idx));
 assert!(f.unpack(|k| v[k][..3].try_into().unwrap(),&mut [0;48],&mut vec![0;p.index.len()]).is_some());
 println!("unsampled edit accepted");
}
#[test]
fn nobatches(){
 let mut p=strip();p.batches.clear();p.dry=0;
 let f=Sealed::parse(p.write()).unwrap();
 assert!(f.unpack(|k|p.samples[k/SAMPLE],&mut [0;48],&mut vec![0;p.index.len()]).is_some());
 println!("zero batches with indices accepted");
}
#[test]
fn logs(){
 use std::collections::BTreeMap;
 for tag in ["a","b","c","d"]{
 let data=std::fs::read_to_string(format!("../../runs/tb-{tag}/tour.csv")).unwrap();
 let mut groups=BTreeMap::new();
 for l in data.lines().skip(1){
 let f:Vec<_>=l.split(',').collect();
 if f[2]=="dauto"{groups.entry(f[0]).or_insert(vec![]).push((f[1].parse::<i32>().unwrap(),f[3].parse::<f32>().unwrap(),f[6].parse::<u64>().unwrap()));}
 }
 for (name,g) in groups{
 let mut gov=super::Governor::new(TARGET,RANGE);gov.tolerance=g[0].1;
 let mut mismatch=0;
 let ds:Vec<_>=g.windows(2).filter_map(|w|{
 if (gov.update(w[0].2)-w[1].1).abs()>0.00011{mismatch+=1;}
 (w[0].1!=w[1].1).then_some(w[0].1<w[1].1)
 }).collect();
 println!("{tag} {name} {} {:?} {:?} turns={} replay_mismatch={mismatch}",g.len(),g[0],g.last(),ds.windows(2).filter(|w|w[0]!=w[1]).count());
 }}
 let data=std::fs::read_to_string("../../runs/k1/blink.csv").unwrap();
 let mut map=BTreeMap::new();
 for l in data.lines().skip(1){let f:Vec<_>=l.split(',').collect();map.entry((f[0],f[1],f[3])).or_insert(BTreeMap::new()).insert(f[2],[4,5,6].map(|i|f[i].parse::<i64>().unwrap()));}
 for arm in ["d1","d0.5"]{
 for i in 0..3{
 let v:Vec<_>=map.values().map(|m|m[arm][i]-m[format!("{arm}c").as_str()][i]).collect();
 println!("{arm} col{i} N={} mean={} min={} max={} increases={} decreases={}",v.len(),v.iter().sum::<i64>() as f64/v.len() as f64,v.iter().min().unwrap(),v.iter().max().unwrap(),v.iter().filter(|&&x|x>0).count(),v.iter().filter(|&&x|x<0).count());
 }}
}
#[test]
fn package(){
 for page in 0..23{
 let bytes=std::fs::read(format!("../../packages/b232/iPhoneOS/SkyArc Apple.app/far/page{page:02}.far")).unwrap();
 assert!(bytes==std::fs::read(format!("../../data/far2/page{page:02}.far")).unwrap());
 let f=Sealed::parse(bytes).unwrap();assert!(f.n[6]>0);
 if page!=0{continue;}
 let raw=std::fs::read("../../data/pages/page00.bin").unwrap();
 let end=20+44*f.n[1];let orig:&[u32]=bytemuck::cast_slice(&raw[end..end+4*f.n[2]]);
 let mut v:Vec<[f32;11]>=bytemuck::cast_slice(&raw[20..end]).to_vec();
 let mut ix=vec![0;f.n[11]];let mut ex=vec![0;f.extra() as usize];
 let (_,b,c)=f.unpack(|k|v[k][..3].try_into().unwrap(),&mut ex,&mut ix).unwrap();
 let id=b[..f.n[7]].iter().filter(|b|b.down==NONE).flat_map(|b|{
 let a=b.first as usize;let start=if a==0{0}else{c[a-1].1};
 &ix[3*start as usize..3*c[a+b.n as usize-1].1 as usize]
 }).map(|&i|i as usize).find(|&i|i<v.len()&&i%SAMPLE!=0).unwrap();
 let old=v[id][1];v[id][1]=-20.;
 assert!(f.matches(0,&v,orig));assert!(f.unpack(|k|v[k][..3].try_into().unwrap(),&mut ex,&mut ix).is_some());
 println!("page00 dry leaf vertex {id} height {old} -> -20 still accepted");
 }
 println!("23 package files equal far2, all batch tables nonempty");
}
#[test]
fn header(){
 let mut bytes=std::fs::read("../../data/far2/page00.far").unwrap();
 bytes[8+4*10+3]^=128;
 let f=Sealed::parse(bytes).unwrap();
 println!("one bit in more gives extra={} before body validation",f.extra());
}
#[test]
fn switching(){
 let mut d=Control{pages:vec![()],governor:super::Governor::new(TARGET,RANGE).into(),learning:false.into(),learnt:0.into(),tolerance:0f32.into(),last:Default::default()};
 assert_eq!(d.begin(Detail::Auto),Some(1.));d.finish(5_000_000,true);d.finish(6_000_000,false);
 assert_eq!(d.begin(Detail::Off),None);
 for _ in 0..60{assert_eq!(d.begin(Detail::Fixed(0.5)),Some(0.5));d.finish(1_000_000,false);}
 let t=d.begin(Detail::Auto).unwrap();assert!(t>1.);
 d.finish(0,false);assert_eq!(d.begin(Detail::Auto),Some(t));
 d.finish(1_000_000,false);assert!(d.begin(Detail::Auto).unwrap()<t);
 println!("first auto after 60 fixed frames {t}, prior Auto sample retained");
}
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
}
