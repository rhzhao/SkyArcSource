// Standalone offline experiment. The included reader and subset reference are
// content-pinned by run.py, as are the corresponding f230 files and atlases.
include!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/frozen.rs");
use glam::{DVec3, DVec4};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs::File,
    io::{BufWriter, Write},
};
const DRAWS: &str =
    include_str!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/parent.csv");
const POSES: &str =
    include_str!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/poses.csv");
const WHOLE: &str =
    include_str!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/whole.csv");
const W: usize = 1536;
const H: usize = 1081;
const SERIALS: [usize; 9] = [211, 325, 490, 565, 595, 601, 610, 649, 664];
const N: usize = 12;
const FACES: [&str; 10] = [
    "outside",
    "degenerate",
    "cw",
    "cw",
    "cw",
    "cw",
    "ccw",
    "ccw",
    "ccw",
    "ccw",
];
const BINS: [&str; 10] = [
    "none", "zero", "lt025", "025to1", "1to4", "ge4", "lt025", "025to1", "1to4", "ge4",
];

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
struct Identity {
    page: usize,
    n: u32,
    w: u32,
}
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
struct Span {
    lo: u32,
    hi: u32,
    k: u8,
}
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
struct Parent {
    id: Identity,
    ix: Span,
}
struct Page {
    id: Identity,
    tiles: Vec<Tile>,
}
struct View {
    p: Vec3,
    eye: Vec3,
    clip: [Vec4; 4],
}
fn make_view(serial: usize) -> (View, Mat4) {
    let t = frame_time(serial - 1);
    let ticks = ((t + LEAD) * 120.).round() as u32;
    let s = at(ticks as f32 / 120. - LEAD);
    let (eye, vp) = camera(s, 2853. / 2007.);
    (
        View {
            p: s.p,
            eye,
            clip: planes(vp),
        },
        vp,
    )
}
fn csv_file(name: &str, head: &str) -> BufWriter<File> {
    let mut writer = BufWriter::new(File::create_new(name).unwrap());
    writeln!(writer, "{head}").unwrap();
    writer
}
// Order reversed-Z near first. All six distances are positive inside.
// No division by w happens until the entire polygon has been clipped.
fn distance(v: DVec4, i: usize) -> f64 {
    match i {
        0 => v.w - v.z,
        1 => v.z,
        2 => v.w + v.x,
        3 => v.w - v.x,
        4 => v.w + v.y,
        5 => v.w - v.y,
        _ => unreachable!(),
    }
}
fn code(v: DVec4) -> u8 {
    let mut c = 0;
    for i in 0..6 {
        c |= ((distance(v, i) < 0.) as u8) << i;
    }
    c
}
fn snap(mut q: DVec4, i: usize) -> DVec4 {
    match i {
        0 => q.w = q.z,
        1 => q.z = 0.,
        2 => q.x = -q.w,
        3 => q.x = q.w,
        4 => q.y = -q.w,
        5 => q.y = q.w,
        _ => unreachable!(),
    }
    q
}
fn trim(poly: &mut [DVec4; N], mut n: usize, mask: u8) -> usize {
    let mut next = [DVec4::ZERO; N];
    for i in 0..6 {
        if mask & (1 << i) == 0 {
            continue;
        }
        let mut k = 0;
        let mut a = poly[n - 1];
        let mut da = distance(a, i);
        for &b in &poly[..n] {
            let db = distance(b, i);
            if (da < 0. && db > 0.) || (db < 0. && da > 0.) {
                // Symmetric edge expression for identical shared intersections.
                next[k] = snap((da * b - db * a) / (da - db), i);
                k += 1;
            }
            if db >= 0. {
                next[k] = b;
                k += 1;
            }
            a = b;
            da = db;
        }
        if k == 0 {
            return 0;
        }
        poly[..k].copy_from_slice(&next[..k]);
        n = k;
    }
    n
}
fn screen(q: DVec4) -> DVec3 {
    assert!(q.w > 0. && q.is_finite());
    DVec3::new((1. + q.x / q.w) * 768., (1. - q.y / q.w) * 540.5, q.z / q.w)
}
fn det(a: DVec3, b: DVec3, c: DVec3) -> f64 {
    (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)
}
fn area2(poly: &[DVec3]) -> f64 {
    (2..poly.len())
        .map(|j| det(poly[0], poly[j - 1], poly[j]))
        .sum()
}
fn bin(a: f64) -> u8 {
    assert!(a.is_finite());
    if a == 0. {
        return 1;
    }
    let size = a.abs() * 0.5;
    (if a > 0. { 2 } else { 6 })
        + if size < 0.25 {
            0
        } else if size < 1. {
            1
        } else if size < 4. {
            2
        } else {
            3
        }
}
#[derive(Default, Clone, Copy)]
struct Poly {
    v: [DVec3; N],
    len: usize,
    a: f64,
    kind: u8,
    or: u8,
    and: u8,
}
fn clip(v: [DVec4; 3]) -> Poly {
    let [x, y, z] = v.map(code);
    let mut r = Poly {
        or: x | y | z,
        and: x & y & z,
        ..Poly::default()
    };
    if r.and != 0 {
        return r;
    }
    if r.or == 0 {
        r.len = 3;
        for (j, q) in v.into_iter().enumerate() {
            r.v[j] = screen(q);
        }
    } else {
        let mut q = [DVec4::ZERO; N];
        q[..3].copy_from_slice(&v);
        r.len = trim(&mut q, 3, r.or);
        if r.len == 0 {
            return r;
        }
        for (j, &p) in q[..r.len].iter().enumerate() {
            r.v[j] = screen(p);
        }
    }
    let a2 = area2(&r.v[..r.len]);
    r.a = a2.abs() * 0.5;
    r.kind = bin(a2);
    assert!(r.a <= (W * H) as f64 + 1e-6);
    r
}
#[derive(Clone, Copy, Default, PartialEq, Eq, PartialOrd, Ord, Debug)]
struct Key {
    page: u8,
    draw: u8,
    tile: u16,
    mat: i8,
    kind: u8,
}
#[derive(Clone, Copy, Default, Debug, PartialEq, Eq)]
struct Owner {
    key: Key,
    first: u32,
}
#[derive(Default, Debug)]
struct Stats {
    n: u64,
    area: f64,
    clipped: u64,
    clipped_area: f64,
    side: u64,
    near: u64,
    far: u64,
    common_reject: u64,
    corner_reject: u64,
    tiny: u64,
    centers: u64,
    zero_centers: u64,
    winners: u64,
    win_tri: u64,
    masks: [u64; 4],
    ties: u64,
}
#[derive(Default, Debug)]
struct Grid {
    pixels: u64,
    pixel_small: u64,
    pixel_ccw: u64,
    occupied: u64,
    multi_prim: u64,
    multi_mat: u64,
    mixed_coverage: u64,
    masks: [u64; 4],
    border: u64,
}
// Independent projected-area and orientation cross-checks. First reconstruct
// f32 clip coordinates as exact dyadic rationals, scaling each x/y/w column
// independently. Runtime checks bound all six determinant terms in i128.
fn exact_column(column: [f32; 3]) -> ([i128; 3], i32, i32) {
    let raw = column.map(f32::to_bits);
    let mut lo = 256;
    let mut hi = 0;
    for v in raw {
        if v & 0x7fff_ffff != 0 {
            let exp = ((v >> 23) & 255) as i32;
            assert!((1..255).contains(&exp));
            lo = lo.min(exp);
            hi = hi.max(exp);
        }
    }
    if hi == 0 {
        return ([0; 3], 0, 0);
    }
    assert!(hi - lo <= 95);
    let normalized = raw.map(|v| {
        if v & 0x7fff_ffff == 0 {
            return 0;
        }
        let sign = if v >> 31 == 0 { 1 } else { -1 };
        let m = ((v & 0x7f_ffff) | 0x80_0000) as i128;
        (m * sign) << (((v >> 23) & 255) as i32 - lo)
    });
    (normalized, lo - 150, 24 + hi - lo)
}
fn exact_det(v: [Vec4; 3]) -> f64 {
    let (x, ex, bx) = exact_column(v.map(|p| p.x));
    let (y, ey, by) = exact_column(v.map(|p| p.y));
    let (w, ew, bw) = exact_column(v.map(|p| p.w));
    assert!(bx + by + bw <= 124);
    let d = x[0] * (y[1] * w[2] - y[2] * w[1]) - x[1] * (y[0] * w[2] - y[2] * w[0])
        + x[2] * (y[0] * w[1] - y[1] * w[0]);
    d as f64 * 2f64.powi(ex + ey + ew)
}
// 2D clipping in NDC, in reverse order, using linear edge interpolation and
// the shoelace sum instead of a clip-space fan. Used for side crossings only.
fn ndc_oracle(v: [DVec4; 3]) -> (usize, f64) {
    let mut poly: Vec<_> = v.into_iter().map(|q| [q.x / q.w, q.y / q.w]).collect();
    for (axis, sign) in [(1, 1.), (1, -1.), (0, 1.), (0, -1.)] {
        if poly.is_empty() {
            return (0, 0.);
        }
        let mut next = vec![];
        for j in 0..poly.len() {
            let a = poly[j];
            let b = poly[(j + 1) % poly.len()];
            let da = 1. - a[axis] * sign;
            let db = 1. - b[axis] * sign;
            if da >= 0. {
                next.push(a)
            }
            if (da > 0. && db < 0.) || (da < 0. && db > 0.) {
                let t = da / (da - db);
                let mut p = [0.; 2];
                p[axis] = sign;
                p[1 - axis] = a[1 - axis] + (b[1 - axis] - a[1 - axis]) * t;
                next.push(p);
            }
        }
        poly = next;
    }
    let mut sum = 0.;
    for i in 0..poly.len() {
        let j = (i + 1) % poly.len();
        sum += poly[i][0] * poly[j][1] - poly[i][1] * poly[j][0];
    }
    (poly.len(), -sum * (W * H) as f64 / 8.)
}
#[derive(Default)]
struct Check {
    checks: usize,
    side_tests: usize,
    near_tests: usize,
    min_gap: Option<f64>,
    max_area_error: f64,
    f32_sign_disagreements: usize,
    f32_zero: usize,
    duplicate_vertex: usize,
}
impl Check {
    fn observe(&mut self, v: [DVec4; 3], s: &Poly) {
        if s.and != 0 {
            return;
        }
        let q = v.map(|x| x.as_vec4());
        let d = exact_det(q);
        let reference = if s.or == 0 {
            -d * (W * H) as f64 / (8. * v[0].w * v[1].w * v[2].w)
        } else if s.or & 3 == 0 {
            self.side_tests += 1;
            let (n, a) = ndc_oracle(v);
            assert_eq!(n, s.len);
            a
        } else {
            self.near_tests += 1;
            return;
        };
        self.checks += 1;
        let error = (reference.abs() - s.a).abs();
        self.max_area_error = self.max_area_error.max(error);
        assert!(
            error < 1e-7,
            "area discrepancy {reference} vs {}, verts={v:?}",
            s.a
        );
        if s.kind == 0 {
            assert_eq!(reference, 0.);
            return;
        }
        assert_eq!(
            bin(2. * reference),
            s.kind,
            "bucket/winding disagrees at {v:?}"
        );
        if s.kind == 1 {
            if q[0] == q[1] || q[1] == q[2] || q[2] == q[0] {
                self.duplicate_vertex += 1;
            }
            if s.or == 0 {
                assert_eq!(d, 0.)
            }
            return;
        }
        assert_eq!(d < 0., s.kind < 6); // Viewport +Y is down.
        for cut in [0.25, 1., 4.] {
            let dist = (s.a - cut).abs();
            self.min_gap = Some(self.min_gap.map_or(dist, |m| m.min(dist)));
        }
        // Evaluate the cancellation-prone direct f32 expression as a negative
        // control only. Exact d determines the reference sign.
        let [a, b, c] = q;
        let naive = a.x * (b.y * c.w - c.y * b.w) - b.x * (a.y * c.w - c.y * a.w)
            + c.x * (a.y * b.w - b.y * a.w);
        self.f32_sign_disagreements += ((naive >= 0.) != (d >= 0.)) as usize;
        self.f32_zero += (naive == 0.) as usize;
    }
    fn print(&self, serial: usize) {
        println!("CHECK serial={serial} projected={} side_oracle={} near_or_far_pending={} max_abs_area_delta={:.12e} min_area_cut_gap={:?} f32_det_sign_diff_incl_ties={} f32_det_zero={} duplicate_vertices={}",self.checks,self.side_tests,self.near_tests,self.max_area_error,self.min_gap,self.f32_sign_disagreements,self.f32_zero,self.duplicate_vertex);
    }
}

struct Render {
    validate: Check,
    serial: usize,
    view: View,
    vp: Mat4,
    owners: Vec<Owner>,
    depth: Vec<f32>,
    stats: BTreeMap<Key, Stats>,
    clips: BTreeMap<(u8, u8, usize), u64>,
    draws: Vec<(usize, usize, usize)>,
    per_page: [usize; 23],
    tris: usize,
}
fn top_left(a: DVec3, b: DVec3) -> bool {
    b.y < a.y || (a.y == b.y && b.x > a.x)
}
fn accepts(d: f64, closed: bool) -> bool {
    d > 0. || (d == 0. && closed)
}
// Depth and coverage are a CPU diagnostic for the facade set alone. Winding
// is retained in Owner. Fan pieces are normalized to CW only for the edge test.
fn raster(
    mut a: DVec3,
    mut b: DVec3,
    c: DVec3,
    owner: Owner,
    depth: &mut [f32],
    ids: &mut [Owner],
) -> (u64, u64) {
    let mut d = det(a, b, c);
    if d == 0. {
        return (0, 0);
    }
    if d < 0. {
        std::mem::swap(&mut a, &mut b);
        d = -d;
    }
    let min = a.min(b).min(c);
    let max = a.max(b).max(c);
    let x0 = (min.x - 0.5).ceil().max(0.) as usize;
    let y0 = (min.y - 0.5).ceil().max(0.) as usize;
    let x1 = ((max.x - 0.5).floor() + 1.).clamp(0., W as f64) as usize;
    let y1 = ((max.y - 0.5).floor() + 1.).clamp(0., H as f64) as usize;
    if x1 <= x0 || y1 <= y0 {
        return (0, 0);
    }
    let include = [top_left(b, c), top_left(c, a), top_left(a, b)];
    let mut count = 0;
    let mut ties = 0;
    for y in y0..y1 {
        for x in x0..x1 {
            let p = DVec3::new(x as f64 + 0.5, y as f64 + 0.5, 0.);
            let u = det(b, c, p);
            if !accepts(u, include[0]) {
                continue;
            }
            let v = det(c, a, p);
            if !accepts(v, include[1]) {
                continue;
            }
            let w = det(a, b, p);
            if !accepts(w, include[2]) {
                continue;
            }
            count += 1;
            let idx = y * W + x;
            let z = ((u * a.z + v * b.z + w * c.z) / d) as f32;
            assert!(z.is_finite() && z > 0. && z <= 1.000001);
            if z >= depth[idx] {
                if z == depth[idx] {
                    ties += 1;
                }
                depth[idx] = z;
                ids[idx] = owner;
            }
        }
    }
    (count, ties)
}
fn sanity() {
    let q = |x, y| DVec4::new(x, y, 0.5, 1.);
    let a = q(-0.5, 0.5);
    let b = q(0.5, 0.5);
    let c = q(-0.5, -0.5);
    let x = clip([a, b, c]);
    let y = clip([b, a, c]);
    assert_eq!(
        (x.kind, y.kind, x.a, y.a),
        (5, 9, (W * H) as f64 / 8., (W * H) as f64 / 8.)
    );
    assert_eq!(clip([a, a, b]).kind, 1);
    assert_eq!(clip([q(-1., 0.), q(-2., 0.), q(-2., 1.)]).kind, 1);
    for i in 0..6 {
        let mut off = DVec4::new(0., 0., 0.5, 1.);
        match i {
            0 => off.z = 2.,
            1 => off.z = -1.,
            2 => off.x = -2.,
            3 => off.x = 2.,
            4 => off.y = -2.,
            _ => off.y = 2.,
        }
        assert_eq!(clip([off; 3]).and, 1 << i);
        let p = clip([off, b, c]);
        assert!(p.len >= 3 && p.or == 1 << i && p.and == 0);
    }
    let corner = clip([q(2., 0.6), q(0.6, 2.), q(2., 2.)]);
    assert!(corner.kind == 0 && corner.and == 0 && corner.or != 0);
    let near = clip([q(-0.5, 0.5), q(0.5, 0.5), DVec4::new(0., -0.5, 1.5, 1.)]);
    assert_eq!(near.len, 4);
    assert!((near.a - 3. * (W * H) as f64 / 32.).abs() < 1e-8);
    let neg = clip([a, b, DVec4::new(0., -0.5, 0.5, -1.)]);
    assert!(neg.len > 0 && neg.a == 0.);
    let neg = clip([a, b, DVec4::new(0., 0., 0.5, -1.)]);
    assert!(neg.len > 0 && neg.a > 0.);
    let line = clip([q(-2., 0.), q(0., 2.), q(2., 0.)]);
    assert_eq!(line.a, (W * H) as f64 / 2.);
    assert_eq!(
        [0.49999, 0.5, 2., 8., -0.5, -2., -8.].map(bin),
        [2, 3, 4, 5, 7, 8, 9]
    );
    let s = |x, y| DVec3::new(x, y, 0.5);
    let mut z = vec![0f32; W * 2];
    let mut ids = vec![Owner::default(); W * 2];
    let o = Owner {
        first: 3,
        ..Owner::default()
    };
    assert_eq!(
        raster(s(0., 0.), s(2., 0.), s(2., 2.), o, &mut z, &mut ids).0
            + raster(s(2., 2.), s(0., 2.), s(0., 0.), o, &mut z, &mut ids).0,
        4
    );
    assert_eq!(z.iter().filter(|v| **v > 0.).count(), 4);
    let o2 = Owner { first: 6, ..o };
    let (n, t) = raster(s(0., 0.), s(2., 2.), s(2., 0.), o2, &mut z, &mut ids);
    assert!(n > 0 && n == t && ids[0] == o2);
    println!("PASS controls: 6 planes, corner miss, exact touch, w<0, clipped areas, CW/CCW, bucket cut points, shared diagonal, reverse-Z equal winner.");
}
impl Render {
    fn new(serial: usize) -> Self {
        let (view, vp) = make_view(serial);
        let draws = DRAWS
            .lines()
            .skip(1)
            .filter_map(|row| {
                let mut v = row.split(',');
                if v.next()?.parse::<usize>().unwrap() != serial {
                    return None;
                }
                v.next();
                let mut num = || v.next().unwrap().parse::<usize>().unwrap();
                Some((num(), num(), num()))
            })
            .collect();
        Self {
            serial,
            view,
            vp,
            draws,
            owners: vec![Owner::default(); W * H],
            depth: vec![0.; W * H],
            stats: BTreeMap::new(),
            clips: BTreeMap::new(),
            per_page: [0; 23],
            tris: 0,
            validate: Check::default(),
        }
    }
    fn page(&mut self, id: Identity, m: &Mesh, packed: &[i8], drawlog: &mut BufWriter<File>) {
        let page = id.page;
        let mut distinct = vec![false; m.vertices.len()];
        let mut tile = 0;
        for (j, &(p, start, end)) in self.draws.iter().enumerate() {
            if p != page {
                continue;
            }
            assert!(start < end && end <= m.indices.len() && start % 3 == 0 && end % 3 == 0);
            let mut new = 0;
            for first in (start..end).step_by(3) {
                while m.scenery[tile].far.end <= first as u32 {
                    tile += 1;
                }
                assert!(m.scenery[tile].far.contains(&(first as u32)));
                let idx = [m.indices[first], m.indices[first + 1], m.indices[first + 2]]
                    .map(|i| i as usize);
                let tag = packed[idx[0]];
                let v = idx.map(|i| {
                    assert_eq!(packed[i], tag);
                    if !distinct[i] {
                        new += 1;
                        distinct[i] = true;
                    }
                    let q = self.vp * (Vec3::from(m.vertices[i].p) - self.view.p).extend(1.);
                    assert!(q.is_finite());
                    q.as_dvec4()
                });
                let s = clip(v);
                self.validate.observe(v, &s);
                *self.clips.entry((s.or, s.and, s.len)).or_insert(0) += 1;
                let key = Key {
                    page: page as u8,
                    draw: (j + 1) as u8,
                    tile: tile as u16,
                    mat: tag,
                    kind: s.kind,
                };
                let st = self.stats.entry(key).or_default();
                st.n += 1;
                self.per_page[page] += 1;
                self.tris += 1;
                if s.kind == 0 {
                    if s.and != 0 {
                        st.common_reject += 1;
                    } else {
                        st.corner_reject += 1;
                    }
                    continue;
                }
                if s.or != 0 {
                    st.clipped += 1;
                    st.clipped_area += s.a;
                    st.side += (s.or & 60 != 0) as u64;
                    st.near += (s.or & 1 != 0) as u64;
                    st.far += (s.or & 2 != 0) as u64;
                }
                if s.kind == 1 {
                    continue;
                }
                st.area += s.a;
                st.tiny += (s.a < 1e-8) as u64;
                let owner = Owner {
                    key,
                    first: first as u32,
                };
                let mut hits = 0;
                for j in 2..s.len {
                    let (k, ties) = raster(
                        s.v[0],
                        s.v[j - 1],
                        s.v[j],
                        owner,
                        &mut self.depth,
                        &mut self.owners,
                    );
                    hits += k;
                    st.ties += ties;
                }
                st.centers += hits;
                st.zero_centers += (hits == 0) as u64;
            }
            let count = (end - start) / 3;
            writeln!(
                drawlog,
                "{},{},{},{},{},{},{},{},{},{},{}",
                self.serial,
                j + 1,
                p,
                start,
                end,
                count,
                id.w,
                start * id.w as usize,
                (end - start) * id.w as usize,
                new,
                new * 24
            )
            .unwrap();
        }
    }
    fn finish(
        &mut self,
        pages: &[Page],
        raw: &mut BufWriter<File>,
        masks: &mut BufWriter<File>,
        grid: &mut BufWriter<File>,
        quads: &mut BufWriter<File>,
    ) {
        let serial = self.serial;
        let (mut pixels, mut win) = (0, 0);
        let mut seen: Vec<Vec<bool>> = pages.iter().map(|p| vec![false; p.id.n as usize]).collect();
        for owner in &self.owners {
            if owner.key.page == 0 {
                continue;
            }
            let st = self.stats.get_mut(&owner.key).unwrap();
            st.winners += 1;
            pixels += 1;
            let old = &mut seen[owner.key.page as usize - 1][owner.first as usize / 3];
            if !*old {
                st.win_tri += 1;
                win += 1;
                *old = true;
            }
        }
        // One 2x2 spatial mask per original triangle, including clipped polygons.
        // Count only final facade-only depth owners. A blank pixel is unassigned.
        let mut cells: BTreeMap<(usize, usize), Grid> = BTreeMap::new();
        let mut hist: BTreeMap<(usize, usize, usize, bool), u64> = BTreeMap::new();
        for y in (0..H).step_by(2) {
            for x in (0..W).step_by(2) {
                let cell = cells.entry((y / 32, x / 32)).or_default();
                let mut ids = [Owner::default(); 4];
                let mut n = 0;
                let mut num = [0u8; 4];
                let mut mats = [0i8; 4];
                let mut k = 0;
                let mut covered = 0;
                for yy in y..(y + 2).min(H) {
                    for xx in x..(x + 2).min(W) {
                        let owner = self.owners[yy * W + xx];
                        if owner.key.page == 0 {
                            continue;
                        }
                        cell.pixels += 1;
                        cell.pixel_small += matches!(owner.key.kind, 2 | 3 | 6 | 7) as u64;
                        cell.pixel_ccw += (owner.key.kind >= 6) as u64;
                        covered += 1;
                        if !mats[..k].contains(&owner.key.mat) {
                            mats[k] = owner.key.mat;
                            k += 1;
                        }
                        let idx = ids[..n]
                            .iter()
                            .position(|e| *e == owner)
                            .unwrap_or_else(|| {
                                ids[n] = owner;
                                n += 1;
                                n - 1
                            });
                        num[idx] += 1;
                    }
                }
                let border = y + 1 == H;
                *hist.entry((covered, n, k, border)).or_default() += 1;
                if n == 0 {
                    continue;
                }
                cell.occupied += 1;
                cell.multi_prim += (n > 1) as u64;
                cell.multi_mat += (k > 1) as u64;
                cell.mixed_coverage += (covered < if border { 2 } else { 4 }) as u64;
                cell.border += border as u64;
                for j in 0..n {
                    self.stats.get_mut(&ids[j].key).unwrap().masks[num[j] as usize - 1] += 1;
                    cell.masks[num[j] as usize - 1] += 1;
                }
            }
        }
        for ((y, x), g) in cells {
            let [a, b, c, d] = g.masks;
            writeln!(
                grid,
                "{serial},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{}",
                x * 32,
                y * 32,
                (32 + x * 32).min(W),
                (32 + y * 32).min(H),
                g.pixels,
                g.pixel_small,
                g.pixel_ccw,
                g.occupied,
                g.multi_prim,
                g.multi_mat,
                g.mixed_coverage,
                g.border,
                a,
                b,
                c,
                d
            )
            .unwrap();
        }
        for ((covered, n, k, border), count) in hist {
            writeln!(quads, "{serial},{covered},{n},{k},{},{count}", border as u8).unwrap();
        }
        for (&(o, c, n), count) in &self.clips {
            writeln!(masks, "{serial},{o},{c},{n},{count}").unwrap();
        }
        let mut tri = [0u64; 10];
        let mut area = [0f64; 10];
        for (k, s) in &self.stats {
            let [a, b, c, d] = s.masks;
            let f = k.kind as usize;
            assert_eq!(a + 2 * b + 3 * c + 4 * d, s.winners);
            assert!(
                s.winners <= s.centers
                    && s.win_tri <= s.winners
                    && s.win_tri + s.zero_centers <= s.n
            );
            assert_eq!(
                s.common_reject + s.corner_reject,
                if f == 0 { s.n } else { 0 }
            );
            tri[f] += s.n;
            area[f] += s.area;
            writeln!(raw,"{serial},{},{},{},{},{},{},{},{:.12},{},{:.12},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{}",
                k.page,k.draw,k.tile,k.mat,FACES[f],BINS[f],s.n,s.area,s.clipped,s.clipped_area,s.side,s.near,s.far,s.common_reject,s.corner_reject,s.tiny,s.centers,s.zero_centers,s.winners,s.win_tri,a,b,c,d,s.ties).unwrap();
        }
        assert_eq!(tri.iter().sum::<u64>(), self.tris as u64);
        assert_eq!(self.clips.values().sum::<u64>(), self.tris as u64);
        assert_eq!(self.depth.iter().filter(|&&z| z > 0.).count(), pixels);
        println!("serial={serial} t={:.5} draws={} submitted={} CW={} CCW={} out={} degen={} facade_only_pixels={pixels} facade_only_winning_triangles={win} area={:.8} bins={tri:?}",
            frame_time(serial-1), self.draws.len(),self.tris,tri[2..6].iter().sum::<u64>(),tri[6..].iter().sum::<u64>(),tri[0],tri[1],area.iter().sum::<f64>());
        // Reversible binary ownership evidence. Little-endian page u8, face-bin
        // u8, material i8, draw u8, local first index u32 and depth32f, row-major.
        self.validate.print(serial);
        if matches!(serial, 325 | 565 | 595 | 601 | 610) {
            let mut out = flate2::write::ZlibEncoder::new(
                BufWriter::new(File::create_new(format!("owner-{serial}.le.z")).unwrap()),
                flate2::Compression::fast(),
            );
            for (o, d) in self.owners.iter().zip(&self.depth) {
                out.write_all(&[o.key.page, o.key.kind, o.key.mat as u8, o.key.draw])
                    .unwrap();
                out.write_all(&o.first.to_le_bytes()).unwrap();
                out.write_all(&d.to_le_bytes()).unwrap();
            }
            out.finish().unwrap().flush().unwrap();
        }
    }
}
fn audit(pages: &[Page], frames: &[Render]) {
    let mut draws = vec![vec![]; 691];
    for row in DRAWS.lines().skip(1) {
        let vals: Vec<_> = row.split(',').collect();
        let num = |i: usize| vals[i].parse::<usize>().unwrap();
        let page = &pages[num(2) - 1];
        let (a, b) = (num(3), num(4));
        assert!(a < b && b <= page.id.n as usize * 3 && a % 3 + b % 3 == 0);
        draws[num(0)].push(Parent {
            id: page.id,
            ix: Span {
                lo: (a / 3) as u32,
                hi: (b / 3) as u32,
                k: 0,
            },
        });
    }
    let mut out=csv_file("views.csv","serial,formal_frame,t,origin_x,origin_y,origin_z,eye_world_x,eye_world_y,eye_world_z,vp_f32_col_major_hex,draws,triangles");
    let mut errors = 0f64;
    let mut n = 0;
    for (j, (pose, whole)) in POSES.lines().zip(WHOLE.lines().skip(2)).enumerate() {
        let sn = j + 1;
        let v: Vec<f64> = pose.split(',').map(|x| x.parse().unwrap()).collect();
        let w: Vec<_> = whole.split(',').collect();
        assert_eq!(sn, v[0] as usize);
        assert_eq!(sn, w[0].parse::<usize>().unwrap());
        assert!((frame_time(j) as f64 - v[1]).abs() < 1e-5);
        let (view, vp) = make_view(sn);
        let eye = view.p + view.eye;
        for (value, stored) in view
            .p
            .to_array()
            .iter()
            .chain(eye.to_array().iter())
            .zip(&v[3..])
        {
            let error = (*value as f64 - *stored).abs();
            assert!(error < 0.00075);
            errors = errors.max(error);
        }
        reference::check(&view, pages, &draws[sn]);
        let tri = draws[sn]
            .iter()
            .map(|p| (p.ix.hi - p.ix.lo) as usize)
            .sum::<usize>();
        assert_eq!(tri, w[3].parse::<usize>().unwrap());
        assert_eq!(draws[sn].len(), w[7].parse::<usize>().unwrap());
        if let Some(frame) = frames.iter().find(|f| f.serial == sn) {
            assert_eq!(tri, frame.tris);
            if sn == 325 {
                assert_eq!((tri, draws[sn].len()), (6_341_445, 36));
            }
            if sn == 664 {
                assert_eq!(tri, 0);
            }
            let hex = vp
                .to_cols_array()
                .map(|f| format!("{:08x}", f.to_bits()))
                .join(" ");
            writeln!(
                out,
                "{sn},{},{:.5},{},{},{},{},{},{},{hex},{},{tri}",
                sn - 61,
                frame_time(j),
                view.p.x,
                view.p.y,
                view.p.z,
                eye.x,
                eye.y,
                eye.z,
                draws[sn].len()
            )
            .unwrap();
        }
        n += 1;
    }
    assert_eq!(n, 690);
    println!("PASS 690/690 all draw ranges in original order and pose XYZ, max abs XYZ position delta={errors:.9} m vs recorded decimals");
}
// ---- replaces D1 main(): classify the winning facade pixel at each pose ----
#[path = "../../route.rs"]
mod route;
const SUNS: [(&str, [f32; 3]); 2] = [("day", [0.63, 0.92, 0.42]), ("dusk", [-0.46, 0.162, -1.])];
const POSE: [usize; 8] = [211, 325, 407, 490, 530, 565, 595, 601];
#[derive(Clone, Copy, Default)]
struct Px { page: u8, mat: i8, p: [f32; 3], n: [f32; 3] }
fn cellf(x: f32) -> i32 { ((x + 24576.) / 64.).floor() as i32 }
fn main() {
    let mut frames: Vec<_> = POSE.into_iter().map(Render::new).collect();
    let mut px: Vec<Vec<Px>> = POSE.iter().map(|_| vec![Px::default(); W * H]).collect();
    let mut tops = vec![f32::NEG_INFINITY; 768 * 768];
    let mut log = csv_file("draws.tmp", "x");
    let mut page = 0;
    let mut routes = csv_file("route.csv", "page,sun,idle_share");
    for pack in PACKS.iter() {
        let bytes = std::fs::read(pack).unwrap();
        append_city(&mut Mesh::default(), true, &bytes, Some(&mut |m: Mesh| {
            page += 1;
            let packed: Vec<i8> = m.vertices.iter().map(|v| FacadeVertex::encode(v).normal_material[3]).collect();
            // trace.rs:building_surface: roads 24..28, paving 46, lamp heads 47, water 31/51/52 cast nothing.
            for t in m.indices.chunks_exact(3) {
                let k = packed[t[0] as usize];
                if matches!(k, 24..=28 | 31 | 46 | 47 | 51 | 52) { continue; }
                let q = [0, 1, 2].map(|j| Vec3::from(m.vertices[t[j] as usize].p));
                let lo = q[0].min(q[1]).min(q[2]) - Vec3::splat(0.125);
                let hi = q[0].max(q[1]).max(q[2]) + Vec3::splat(0.125);
                for z in cellf(lo.z).max(0)..=cellf(hi.z).min(767) { for x in cellf(lo.x).max(0)..=cellf(hi.x).min(767) {
                    let h = &mut tops[(x + z * 768) as usize]; *h = h.max(hi.y);
                } }
            }
            let rows: Vec<u8> = m.vertices.iter().zip(&packed).flat_map(|(v, &k)| {
                let e = FacadeVertex::encode(v).normal_material;
                let mut b = [0u8; route::STRIDE];
                for j in 0..3 { b[4 * j..4 * j + 4].copy_from_slice(&v.p[j].to_le_bytes()); b[12 + j] = e[j] as u8; }
                b[15] = k as u8;
                b
            }).collect();
            let wire: Vec<u8> = m.indices.iter().flat_map(|i| i.to_le_bytes()).collect();
            let glass = route::Glass::read(&rows, &wire, 4).expect("known upload");
            for (name, sun) in SUNS { writeln!(routes, "{page},{name},{:.5}", glass.idle_share(sun)).unwrap(); }
            let id = Identity { page, n: (m.indices.len() / 3) as u32, w: 4 };
            for (f, out) in frames.iter_mut().zip(&mut px) {
                f.page(id, &m, &packed, &mut log);
                let eye = f.view.p + f.view.eye;
                let inv = f.vp.inverse();
                for (i, o) in f.owners.iter().enumerate() {
                    if o.key.page as usize != page { continue; }
                    let t = [0, 1, 2].map(|j| m.indices[o.first as usize + j] as usize);
                    let q = t.map(|j| Vec3::from(m.vertices[j].p));
                    let v = &m.vertices[t[0]];
                    let geo = (q[1] - q[0]).cross(q[2] - q[0]).normalize_or_zero();
                    let c = inv * Vec4::new((i % W) as f32 / 768. + 1. / 1536. - 1., 1. - ((i / W) as f32 + 0.5) / 540.5, f.depth[i], 1.);
                    let p = f.view.p + c.truncate() / c.w;
                    let e = FacadeVertex::encode(v).normal_material;
                    // district_normal, then the 53.9..60.1 flip. All other stored normals stay as they are.
                    let flat = e[0] == 0 && e[1] == 0 && e[2] == 0;
                    let mut n = if flat { geo } else { Vec3::new(e[0] as f32, e[1] as f32, e[2] as f32).normalize() };
                    if (flat || matches!(o.key.mat, 54..=60)) && n.dot(p - eye) > 0. { n = -n; }
                    out[i] = Px { page: page as u8, mat: o.key.mat, p: p.into(), n: n.into() };
                }
            }
        }));
    }
    routes.flush().unwrap();
    // idle: predicate true (noise item). ray_idle: predicate true and F casts the city shadow ray (ray item).
    let mut out = csv_file("pool.csv", "serial,sun,by,key,pixels,idle,ray,ray_idle,quads,quads_idle,quads_ray,quads_ray_idle");
    for (name, sun) in SUNS {
        let sun = Vec3::from(sun).normalize();
        // Exact copy of trace.rs:sun_bounds projection (map-edge guard included).
        let mut cap = vec![0u16; 768 * 768];
        for (i, top) in tops.iter().copied().enumerate() {
            if top <= -8. { continue; }
            for step in 0..=18 {
                let o = sun * step as f32;
                let h = top + 8. - sun.y * ((step as f32 - 0.5) * 64.).max(0.);
                if h <= 0. { break; }
                let h = h.ceil().min(4095.) as u16;
                let x = i as i32 % 768 - o.x.round() as i32; let z = i as i32 / 768 - o.z.round() as i32;
                for j in (z - 1).max(0)..=(z + 1).min(767) { for k in (x - 1).max(0)..=(x + 1).min(767) {
                    let b = &mut cap[(k + j * 768) as usize]; *b = (*b).max(h);
                } }
            }
        }
        for (f, px) in frames.iter().zip(&px) {
            let eye = f.view.p + f.view.eye;
            let mut by: BTreeMap<(&str, i32), [u64; 4]> = BTreeMap::new();
            // Per pixel: 0 no such work, 1 kept, 2 left out. First the noise item, then the ray item.
            let mut st = [vec![0u8; W * H], vec![0u8; W * H]];
            for (i, q) in px.iter().enumerate() {
                if q.page == 0 { continue; }
                let p = Vec3::from(q.p);
                let idle = matches!(q.mat, 32 | 37 | 59 | 63) && Vec3::from(q.n).dot(sun) < -1e-5;
                let (x, z) = (cellf(p.x), cellf(p.z));
                let guard = x.min(z).min(767 - x).min(767 - z) < 20;
                let c = if guard { 4095. } else { cap[(x + z * 768) as usize] as f32 };
                let ray = (p - eye).length() <= 3250. && p.y < c - 8.;
                for key in [("all", 0), ("material", i32::from(q.mat)), ("page", i32::from(q.page))] {
                    let r = by.entry(key).or_default();
                    for (t, v) in r.iter_mut().zip([true, idle, ray, ray && idle]) { *t += u64::from(v); }
                }
                st[0][i] = 1 + u8::from(idle);
                if ray { st[1][i] = 1 + u8::from(idle); }
            }
            let mut quads = [0u64; 4];
            for (k, s) in st.iter().enumerate() {
                for y in (0..H - 1).step_by(2) { for x in (0..W).step_by(2) {
                    let v = [s[y * W + x], s[y * W + x + 1], s[(y + 1) * W + x], s[(y + 1) * W + x + 1]];
                    if v.iter().any(|&a| a > 0) { quads[2 * k] += 1; quads[2 * k + 1] += u64::from(v.iter().all(|&a| a != 1)); }
                } }
            }
            for ((kind, key), r) in &by {
                write!(out, "{},{name},{kind},{key},{},{},{},{}", f.serial, r[0], r[1], r[2], r[3]).unwrap();
                if *kind == "all" { writeln!(out, ",{},{},{},{}", quads[0], quads[1], quads[2], quads[3]).unwrap(); } else { writeln!(out, ",,,,").unwrap(); }
            }
        }
    }
    out.flush().unwrap();
}
