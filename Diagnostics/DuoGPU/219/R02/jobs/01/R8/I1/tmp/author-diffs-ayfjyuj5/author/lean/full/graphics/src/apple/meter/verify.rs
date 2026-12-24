//! M01 arithmetic and O01's full-lane validation. One immutable board per BLAS.
//! The layered fixture has <=3 faces per cell. Its construction and ray envelope
//! keep intersections inside that cell, so the oracle needs no image or frame.
use super::plan::{Job, Kind, Query, ITERS, N};
pub type Word = [u32; 4];
pub const NAMES: [&str; 10] = [
    "empty",
    "single",
    "dup2",
    "dup3",
    "depth3",
    "narrow",
    "coplanar",
    "biasBelow",
    "biasAbove",
    "far",
];
pub const BOUND: f32 = 2.36;
const BIAS: f32 = 0.11;
const TOL: f64 = 1e-5;
const STD: [[f32; 2]; 3] = [[0.02, 0.02], [0.98, 0.02], [0.5, 0.98]];
const ALT: [[f32; 2]; 3] = [[0.06, 0.04], [0.97, 0.10], [0.44, 0.97]];
const FACES: [usize; 10] = [0, 1, 2, 3, 3, 3, 2, 1, 2, 0];
const PLANES: [&[f32]; 10] = [
    &[],
    &[0.],
    &[0.; 2],
    &[0.; 3],
    &[-0.3, -0.15, 0.],
    &[-0.0025, -0.0015, 0.],
    &[0., 0.],
    &[0., 1.90],
    &[0., 1.88],
    &[-0.40],
];
const SEED: u32 = 0x1c104217;

pub fn source(i: usize) -> Word {
    let i = i as u32;
    [
        i ^ SEED,
        i.wrapping_mul(73),
        i.rotate_right(11),
        i.wrapping_mul(0x9e3779b9).wrapping_add(SEED),
    ]
}
fn addr(i: usize, n: usize) -> usize {
    ((i as u32).wrapping_mul(2654435761).wrapping_add(0x3abc91) as usize) & (n - 1)
}
pub fn expected(job: Job, i: usize) -> Word {
    match job.kind {
        Kind::Writes => {
            let x = i as u32;
            [x, x + 1, x + 2, x + 3]
        }
        Kind::Contiguous | Kind::Texlin => source(i),
        Kind::Scattered | Kind::Texrand => source(addr(i, job.n)),
        _ => [0; 4],
    }
}
pub fn alu(i: usize) -> Word {
    let mut x = source(i).map(|q| (q & 0xffff) as f32 / 65536.);
    for _ in 0..ITERS {
        x = [
            x[1].mul_add(0.99891, 0.001117),
            x[2].mul_add(0.99875, 0.001391),
            x[3].mul_add(0.99831, 0.001709),
            x[0].mul_add(0.99901, 0.000793),
        ];
    }
    x.map(f32::to_bits)
}
fn mix64(mut z: u64) -> u64 {
    z = z.wrapping_add(0x9e3779b97f4a7c15);
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
    z ^ (z >> 31)
}
fn signature(vals: &[Word], step: usize) -> String {
    let mut h = [
        0x243f6a8885a308d3u64,
        0x13198a2e03707344,
        0xa4093822299f31d0,
        0x082efa98ec4e6c89,
    ];
    for (i, v) in vals.iter().enumerate().skip(step - 1).step_by(step) {
        for l in 0..4 {
            h[l] = mix64(h[l] ^ (((v[l] as u64) << 32) | (i as u64 & 0xffff_ffff)))
                .rotate_left(1 + 7 * l as u32);
        }
    }
    for x in &mut h {
        *x = mix64(*x ^ vals.len() as u64);
    }
    format!("{:016x}{:016x}{:016x}{:016x}", h[0], h[1], h[2], h[3])
}
// Nothing left by the previous dispatch can pass the next test.
pub fn poison(job: Job, out: &mut [Word]) {
    for (w, v) in out.iter_mut().enumerate() {
        let nan = 0x7fc00000;
        *v = match job.kind {
            Kind::Alu => [nan; 4],
            Kind::Trace(..) => [nan, 0x80000000, nan, !(w as u32)],
            Kind::Layers(_) => [
                nan,
                0x80000000,
                nan,
                if w % 2 == 0 {
                    0x80000000
                } else {
                    !((w / 2) as u32)
                },
            ],
            _ => expected(job, w).map(|x| !x),
        };
    }
}

fn kind(c: usize) -> usize {
    (c % 64 + 7 * (c / 64)) % 10
}
pub struct Board {
    pub points: Vec<[f32; 3]>,
    first: Vec<u32>,
}
pub fn board(layers: bool) -> Board {
    let mut points = Vec::new();
    let mut first = Vec::with_capacity(4096);
    for c in 0..4096 {
        first.push((points.len() / 3) as u32);
        let k = if layers {
            kind(c)
        } else if (c % 64 + c / 64) % 2 == 0 {
            2
        } else {
            0
        };
        for (p, &z) in PLANES[k].iter().enumerate() {
            let shape = if k == 6 && p == 1 { ALT } else { STD };
            points.extend(shape.map(|xy| [(c % 64) as f32 + xy[0], (c / 64) as f32 + xy[1], z]));
        }
    }
    Board { points, first }
}
pub fn rays(spread: bool) -> Vec<[f32; 4]> {
    let mut r = Vec::with_capacity(2 * N);
    for i in 0..N {
        let j = if spread { addr(i, N) } else { i };
        let c = j & 4095;
        let s = j >> 12;
        let h = mix64(j as u64 ^ 0x5eed0171) as u32;
        let tx = (c & 63) as f32 + 0.5 + ((s & 7) as f32 - 3.5) * 0.016;
        let ty = (c >> 6) as f32 + 0.40 + (((s >> 3) & 7) as f32 - 3.5) * 0.016;
        let (ox, oy) = if spread {
            (
                ((h & 15) as f32 - 7.5) * 0.008,
                (((h >> 4) & 15) as f32 - 7.5) * 0.008,
            )
        } else {
            (0.03f32, 0.05f32)
        };
        let l = (ox * ox + oy * oy + 4.0f32).sqrt();
        let dz = if s == 63 { 2.0 / l } else { -2.0 / l };
        r.push([tx - ox, ty - oy, 2.0, BOUND]);
        r.push([ox / l, oy / l, dz, BIAS]);
    }
    r
}

#[derive(Default, Clone, Copy, Debug)]
pub struct Cell {
    pub rays: u64,
    pub hits: u64,
    pub misses: u64,
    pub errors: u64,
    pub high: u64,
}
#[derive(Default, Debug)]
pub struct Check {
    pub hits: u64,
    pub misses: u64,
    pub errors: u64,
    pub max_abs: f64,
    pub first: Option<String>,
    pub sig: String,
    pub gated_sig: String,
    pub cells: [Cell; 10],
}
impl Check {
    pub fn bad(&mut self, i: usize, msg: &str) {
        self.errors += 1;
        if self.first.is_none() {
            self.first = Some(format!("{i}: {msg}"))
        }
    }
    fn compare(&mut self, x: f64, y: f64, tol: f64) -> bool {
        let err = (x - y).abs();
        if !err.is_finite() {
            return false;
        }
        self.max_abs = self.max_abs.max(err);
        err <= tol
    }
    fn miss(&mut self, i: usize, d: u32, id: u32) {
        if d == BOUND.to_bits() && id == u32::MAX {
            self.misses += 1
        } else {
            self.bad(i, "miss sentinel")
        }
    }
    fn standard(&mut self, i: usize, v: Word, spread: bool, q: Query) {
        let j = if spread { addr(i, N) } else { i };
        let c = j & 4095;
        let (x, y) = if spread {
            (
                (((j >> 1) & 15) as i32 - 7) as f32 * 0.089,
                (((j >> 5) & 15) as i32 - 7) as f32 * 0.089,
            )
        } else {
            (0.05f32, 0.15f32)
        };
        let distance = (4. + (x as f64).powi(2) + (y as f64).powi(2)).sqrt();
        let dz = f32::from_bits(v[2]) as f64;
        if v[3] != i as u32 || !dz.is_finite() || (dz + 2. / distance).abs() > 2e-6 {
            self.bad(i, "direction/index echo")
        }
        if (c % 64 + c / 64) % 2 != 0 {
            self.miss(i, v[0], v[1]);
            return;
        }
        let low = (c / 2 * 2) as u32;
        if v[1] != low && (v[1] != low + 1 || q == Query::Narrow) {
            self.bad(i, "wrong primitive/tie");
            return;
        }
        if !self.compare(f32::from_bits(v[0]) as f64, distance, TOL) {
            self.bad(i, "wrong distance");
            return;
        }
        self.hits += 1;
    }
    fn layer(&mut self, i: usize, spread: bool, out: &[Word], rays: &[[f32; 4]], grid: &Board) {
        let c = (if spread { addr(i, N) } else { i }) & 4095;
        let k = kind(c);
        let first = grid.first[c];
        let (o, d) = (rays[2 * i], rays[2 * i + 1]);
        let (a, b) = (out[2 * i], out[2 * i + 1]);
        let before = (self.hits, self.misses, self.errors);
        if b[3] != i as u32 || b[2] != d[2].to_bits() {
            self.bad(i, "layer echo")
        }
        // O01 CPU oracle. All triangles are horizontal. Check each actual
        // triangle and the ray margins, in addition to the per-kind counts.
        let mut faces = [(0f64, 0u32); 3];
        let mut count = 0;
        for (offset, &z) in PLANES[k].iter().enumerate() {
            let t = (z as f64 - o[2] as f64) / d[2] as f64;
            if t < d[3] as f64 || t > o[3] as f64 {
                continue;
            }
            let id = first + offset as u32;
            let p = &grid.points[3 * id as usize..][..3];
            let x = o[0] as f64 + t * d[0] as f64;
            let y = o[1] as f64 + t * d[1] as f64;
            if (0..3).any(|e| {
                let (u, v) = (p[e], p[(e + 1) % 3]);
                let (dx, dy) = (v[0] as f64 - u[0] as f64, v[1] as f64 - u[1] as f64);
                dx * (y - u[1] as f64) - dy * (x - u[0] as f64) <= 1e-4
            }) {
                self.bad(i, "ambiguous boundary");
            }
            faces[count] = (t, id);
            count += 1;
        }
        if count != if d[2] > 0. { 0 } else { FACES[k] } {
            self.bad(i, "fixture face count");
        }
        let faces = &mut faces[..count];
        faces.sort_unstable_by(|x, y| x.0.total_cmp(&y.0).then(x.1.cmp(&y.1)));
        for (q, bits, id) in [
            (Query::Any, a[0], a[1]),
            (Query::Closest, a[2], a[3]),
            (Query::Narrow, b[0], b[1]),
        ] {
            if count == 0 {
                self.miss(i, bits, id);
                continue;
            }
            let Some(&(t, _)) = faces.iter().find(|f| f.1 == id) else {
                self.bad(i, "layer primitive");
                continue;
            };
            if !self.compare(f32::from_bits(bits) as f64, t, TOL)
                || (q != Query::Any && t != faces[0].0)
            {
                self.bad(i, "layer depth");
                continue;
            }
            if q == Query::Narrow
                && (id != faces[0].1 && k != 6
                    || f32::from_bits(bits) > f32::from_bits(a[2]) + 1e-6)
            {
                self.bad(i, "narrow tie/order");
                continue;
            }
            if q == Query::Closest && id != faces[0].1 {
                self.cells[k].high += 1
            }
            self.hits += 1;
        }
        let cell = &mut self.cells[k];
        cell.rays += 1;
        cell.hits += self.hits - before.0;
        cell.misses += self.misses - before.1;
        cell.errors += self.errors - before.2;
    }
}

pub fn verify(
    job: Job,
    out: &[Word],
    alu_ref: &[Word],
    layers: Option<(&[[f32; 4]], &Board)>,
    inject: bool,
) -> Check {
    let mut check = Check::default();
    if job.words() == 0 {
        return check;
    }
    if out.len() != job.words() {
        check.bad(0, "wrong word count");
        return check;
    }
    check.sig = signature(out, 1);
    // Any/closest may choose a different equal-depth member. Gate the O01
    // second word (narrow + echoes) and report the complete digest separately.
    check.gated_sig = if matches!(job.kind, Kind::Layers(_)) {
        signature(out, 2)
    } else if job.stable() {
        check.sig.clone()
    } else {
        String::new()
    };
    for i in 0..job.n {
        let v = out[i];
        match job.kind {
            Kind::Alu => {
                for (actual, want) in v.into_iter().zip(alu_ref[i]) {
                    let x = f32::from_bits(actual);
                    if !(0.0..=1.6).contains(&x)
                        || !check.compare(x as f64, f32::from_bits(want) as f64, TOL)
                    {
                        check.bad(i, "FP32 lane")
                    }
                }
            }
            Kind::Trace(spread, q) => check.standard(i, v, spread, q),
            Kind::Layers(spread) => {
                if let Some((rays, grid)) = layers {
                    check.layer(i, spread, out, rays, grid)
                } else {
                    check.bad(i, "missing fixture");
                    break;
                }
            }
            _ => {
                let mut e = expected(job, i);
                if inject && i == 0 {
                    e[0] ^= 1;
                } // Negative control changes exactly one CPU expectation.
                if v != e {
                    check.bad(i, "memory lane")
                }
            }
        }
    }
    if matches!(job.kind, Kind::Trace(..)) && (check.hits != 131072 || check.misses != 131072) {
        check.bad(0, "standard census")
    }
    if matches!(job.kind, Kind::Layers(_)) {
        for k in 0..10 {
            let cell = check.cells[k];
            let want = if FACES[k] == 0 {
                0
            } else {
                (cell.rays / 64) * 63 * 3
            };
            if cell.rays == 0
                || cell.rays % 64 != 0
                || cell.hits != want
                || cell.misses + cell.hits != cell.rays * 3
            {
                check.bad(k, "O01 census")
            }
        }
    }
    check
}

// The experimental host path keeps the warmup output, never a view into a
// shared Metal allocation. Every later ALU output must match all four words
// of every lane bit for bit. The numerical oracle runs after the final submit.
#[derive(Default)]
pub struct Capture {
    data: Vec<Word>,
    pub outputs: usize,
}
impl Capture {
    pub fn observe(&mut self, out: &[Word]) -> Result<Check, String> {
        if out.is_empty() || (self.outputs > 0 && self.data.len() != out.len()) {
            return Err("ALU capture length changed".into());
        }
        let mut check = Check::default();
        if self.outputs == 0 {
            self.data
                .try_reserve_exact(out.len())
                .map_err(|_| "ALU capture allocation")?;
            self.data.extend_from_slice(out);
        }
        for (i, (value, first)) in out.iter().zip(&self.data).enumerate() {
            if value != first
                || value
                    .iter()
                    .any(|v| !(0.0..=1.6).contains(&f32::from_bits(*v)))
            {
                check.bad(i, "ALU nonfinite, range or repeat mismatch");
            }
        }
        check.sig = signature(out, 1);
        check.gated_sig = check.sig.clone();
        self.outputs += 1;
        Ok(check)
    }
    pub fn audit(
        &self,
        expected: usize,
        mut running: impl FnMut() -> Result<(), String>,
    ) -> Result<Check, String> {
        if self.data.len() != expected || self.outputs == 0 {
            return Err("missing ALU capture".into());
        }
        let mut check = Check::default();
        for (i, value) in self.data.iter().enumerate() {
            if i % 4096 == 0 {
                running()?;
            }
            // Same CPU oracle and tolerance as the unmodified linear path.
            for (actual, want) in value.iter().copied().zip(alu(i)) {
                let x = f32::from_bits(actual);
                if !(0.0..=1.6).contains(&x)
                    || !check.compare(x as f64, f32::from_bits(want) as f64, TOL)
                {
                    check.bad(i, "FP32 lane");
                }
            }
        }
        Ok(check)
    }
}
