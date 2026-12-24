
use std::{io::{BufRead,BufReader,Read},ops::Range};
use bytemuck::{Pod,Zeroable};
use glam::{Vec3, Vec4, Quat, Mat4};
use flate2::read::ZlibDecoder;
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
struct Mesh {vertices: Vec<Vertex>, indices: Vec<u32>, tiles: Vec<Tile>, scenery:Vec<Tile>, casters:Range<u32>}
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
const PACKS: [&str;8] = ["/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas150/01.z", "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas150/02.z", "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas152/03.z", "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas152/04.z", "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas150/05.z", "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas152/06.z", "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas150/07.z", "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas154/08.z"];

const W: usize = 1536;
const H: usize = 1081;
const NEAR: f64 = 0.55;
struct View { serial: usize, t: f32, shot: bool, p: Vec3, eye: Vec3, vp: Mat4, clip: [Vec4; 4] }
fn views() -> Vec<View> {
    (0..690).map(|j| {
        let t = frame_time(j);
        let ticks = ((t + LEAD) * 120.).round() as u32;
        let s = at(ticks as f32 / 120. - LEAD);
        let (eye, vp) = camera(s, 2853. / 2007.);
        View { serial: j + 1, t, shot: PHOTOS.contains(&j.wrapping_sub(60)), p: s.p, eye, vp, clip: planes(vp) }
    }).collect()
}
fn chosen(clip: &[Vec4; 4], v: &View, t: &Tile, ratio: f32) -> bool {
    let c = t.center - v.p;
    clip.iter().all(|s| s.dot(c.extend(1.)) >= -t.radius)
        && t.center.distance_squared(v.p + v.eye) <= (t.reach * ratio + t.radius).powi(2)
}

#[derive(Clone, Copy, Default)]
struct P2 { x: f64, y: f64, q: f64 }
#[derive(Clone, Copy)]
struct Tri { a: [P2; 3], e: [[f64; 3]; 3], ok: [bool; 3], pl: [f64; 3], qlo: f64, qhi: f64, sgn: f64 }
impl Tri {
    fn new(a: [P2; 3]) -> Self {
        let cr = |u: P2, v: P2, x: f64, y: f64| (v.x - u.x) * (y - u.y) - (v.y - u.y) * (x - u.x);
        let area = cr(a[0], a[1], a[2].x, a[2].y);
        let sgn = if area >= 0. { 1. } else { -1. };
        let mut e = [[0.; 3]; 3];
        let mut ok = [false; 3];
        for i in 0..3 {
            let (u, v) = (a[i], a[(i + 1) % 3]);
            let l = ((v.x - u.x).powi(2) + (v.y - u.y).powi(2)).sqrt();
            // A usable edge needs a meaningful direction and orientation.
            if l > 1e-7 && area.abs() > 1e-7 * l {
                let n = sgn / l;
                e[i] = [-(v.y - u.y) * n, (v.x - u.x) * n, ((v.y - u.y) * u.x - (v.x - u.x) * u.y) * n];
                ok[i] = true;
            }
        }
        let mut pl = [0., 0., 0.];
        if ok == [true; 3] {
            let (d1, d2) = (a[1].q - a[0].q, a[2].q - a[0].q);
            let (x1, y1, x2, y2) = (a[1].x - a[0].x, a[1].y - a[0].y, a[2].x - a[0].x, a[2].y - a[0].y);
            pl[0] = (d1 * y2 - d2 * y1) / area;
            pl[1] = (d2 * x1 - d1 * x2) / area;
            pl[2] = a[0].q - pl[0] * a[0].x - pl[1] * a[0].y;
        }
        let q = a.map(|p| p.q);
        Tri { a, e, ok, pl, qlo: q[0].min(q[1]).min(q[2]), qhi: q[0].max(q[1]).max(q[2]), sgn }
    }
    #[inline] fn dist(&self, i: usize, x: f64, y: f64) -> f64 {
        if self.ok[i] { self.e[i][0] * x + self.e[i][1] * y + self.e[i][2] } else { 0. }
    }
    fn solid(&self) -> bool { self.ok == [true; 3] }
    #[inline] fn q(&self, x: f64, y: f64) -> f64 { self.pl[0] * x + self.pl[1] * y + self.pl[2] }
    #[inline] fn slope(&self, d: f64) -> f64 { (self.pl[0].abs() + self.pl[1].abs()) * d }
    #[inline] fn upper(&self, x: f64, y: f64, d: f64) -> f64 {
        if self.solid() { (self.q(x, y) + self.slope(d)).clamp(self.qlo, self.qhi) } else { self.qhi }
    }
    #[inline] fn lower(&self, x: f64, y: f64, d: f64) -> f64 { (self.q(x, y) - self.slope(d)).clamp(self.qlo, self.qhi) }
    fn rect(&self, d: f64) -> [i64; 4] {
        let f = |g: fn(P2) -> f64| { let v = self.a.map(g); (v[0].min(v[1]).min(v[2]), v[0].max(v[1]).max(v[2])) };
        let ((x0, x1), (y0, y1)) = (f(|p| p.x), f(|p| p.y));
        // sample k sits at k + 0.5
        [((x0 - d - 0.5).ceil().max(0.)) as i64, ((x1 + d - 0.5).floor().min(W as f64 - 1.)) as i64,
         ((y0 - d - 0.5).ceil().max(0.)) as i64, ((y1 + d - 0.5).floor().min(H as f64 - 1.)) as i64]
    }
    // Visit each sample whose three signed distances are all >= -m.
    #[inline] fn each(&self, m: f64, mut f: impl FnMut(usize, f64, f64) -> bool) {
        let [x0, x1, y0, y1] = self.rect(m.max(0.));
        for y in y0..=y1 {
            let cy = y as f64 + 0.5;
            let (mut lo, mut hi) = (x0, x1);
            for i in 0..3 {
                if !self.ok[i] { continue }
                let [a, b, c] = self.e[i];
                let r = b * cy + c + m;
                // a*x + r >= 0, widened one sample then checked exactly
                if a > 1e-12 { lo = lo.max((-r / a - 0.5).ceil().max(-1.) as i64 - 1) }
                else if a < -1e-12 { hi = hi.min((r / -a - 0.5).floor().min(W as f64) as i64 + 1) }
            }
            for x in lo.max(x0)..=hi.min(x1) {
                let cx = x as f64 + 0.5;
                if (0..3).all(|i| !self.ok[i] || self.dist(i, cx, cy) >= -m) && !f(y as usize * W + x as usize, cx, cy) { return }
            }
        }
    }
}

fn project(c: [f64; 3]) -> P2 { let q = 1. / c[2]; P2 { x: (c[0] * q * 0.5 + 0.5) * W as f64, y: (c[1] * q * 0.5 + 0.5) * H as f64, q } }

fn mirror(v: &View) -> Mat4 {
    let y = v.p.y;
    v.vp * (Mat4::from_translation(Vec3::Y * (-2. * y)) * Mat4::from_scale(Vec3::new(1., -1., 1.)))
}
