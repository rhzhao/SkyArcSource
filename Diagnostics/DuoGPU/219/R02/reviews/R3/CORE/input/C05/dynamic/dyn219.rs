//! C05 R3 · `--dynamic219` source-mesh revision of the proven building
//! K06-340 (atlas152/06 records 465473..=467098, 3245 triangles, 843 at
//! detail 0, shell 340) for the 220 diagnostic build. Std only.
//!
//! The revision runs inside `world::kovik::append_city`, on decoded Kovik
//! records, before batching, `Mesh::cluster`, `Geometry::district`,
//! `TraceBuilder::add`, reflection blocks and sun corridors. Main view,
//! planar mirror, shadows, BLAS and hit table therefore all derive from the
//! same revised record stream in one whole-scene build. Nothing is edited at
//! run time and nothing is saved.
//!
//! Keep-old: `prescan` decides before any packet is decoded. During the real
//! decode the K06-340 records are buffered and released only after their raw
//! FNV matches again; any mismatch, refusal or `reject` releases the original
//! records unchanged. Every report line starts with `DYN219 ` and is one JSON
//! object.

#![allow(dead_code)]

use std::fmt::Write as _;
use std::io::Read;

pub const PACKET: u8 = 5;
pub const FIRST: u32 = 465_473;
pub const LAST: u32 = 467_098;
pub const RECORD_FNV: u64 = 0x1229_0b54_ac5e_e058;
pub const TRIANGLES: u32 = 3245;
pub const DETAIL0: u32 = 843;
pub const SHELL_INDEX: usize = 340;
/// Shell 340 centre, extent and axis, bit-exact (OWN11, rechecked on 220).
pub const SHELL_BITS: [u32; 8] = [
    0x44e3_c982,
    0x41f0_f379,
    0xc524_9a39,
    0x4087_faa3,
    0x40fa_8635,
    0x40fa_327b,
    0x3d3e_1345,
    0xbf7f_b966,
];
/// K06-340 record box (min, max), from the frozen packet.
pub const BOX: [f32; 6] = [1813.93, 20.67, -2637.82, 1831.32, 42.63, -2628.77];
pub const MARGIN: f32 = 2.5;
pub const ATTACH_R: f32 = 40.0;
pub const NOT_STRUCT: [u8; 10] = [24, 25, 26, 27, 28, 31, 46, 47, 51, 52];
/// Destinations clear of every district shell, structural face, lamp, tree
/// and light in all eight packets (dynamic/tools/sites.py, evidence/sites.log).
/// Ground, water, slope and settlement shells are checked at run time.
pub const MOVE_SITES: [[f32; 2]; 5] = [[60., 25.], [0., 40.], [40., 0.], [60., -25.], [80., 0.]];
pub const REBUILD_SITES: [[f32; 2]; 3] = [[400., -300.], [300., 300.], [-300., 300.]];
pub const PAINT: [u8; 3] = [255, 0, 255];
pub const PAINT_ALT: [u8; 3] = [0, 255, 255];
const FNV0: u64 = 0xcbf2_9ce4_8422_2325;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Mode {
    Base,
    Remove,
    Move,
    Rebuild,
    Paint,
    Undo,
    Reject,
}

impl Mode {
    pub fn name(self) -> &'static str {
        match self {
            Mode::Base => "base",
            Mode::Remove => "remove",
            Mode::Move => "move",
            Mode::Rebuild => "rebuild",
            Mode::Paint => "paint",
            Mode::Undo => "undo",
            Mode::Reject => "reject",
        }
    }
    fn from_name(s: &str) -> Option<Self> {
        [
            Mode::Base,
            Mode::Remove,
            Mode::Move,
            Mode::Rebuild,
            Mode::Paint,
            Mode::Undo,
            Mode::Reject,
        ]
        .into_iter()
        .find(|m| m.name() == s)
    }
    /// `--dynamic219 <mode>` counts only with `--duo photos` or
    /// `--duo nora-photos`. Missing, unknown, repeated or unpaired: None
    /// (original path). `ignored` explains why, for one DYN219 line.
    pub fn parse(args: &[String]) -> (Option<Mode>, Option<String>) {
        let value = |flag: &str| -> Result<Option<&str>, String> {
            let hits: Vec<usize> = args
                .iter()
                .enumerate()
                .filter(|(_, a)| *a == flag)
                .map(|(i, _)| i)
                .collect();
            match hits.as_slice() {
                [] => Ok(None),
                [i] => args
                    .get(i + 1)
                    .map(|v| Some(v.as_str()))
                    .ok_or(format!("{flag} without value")),
                _ => Err(format!("{flag} repeated")),
            }
        };
        let dyn_v = match value("--dynamic219") {
            Ok(None) => return (None, None),
            Ok(Some(v)) => v,
            Err(e) => return (None, Some(e)),
        };
        let Some(mode) = Mode::from_name(dyn_v) else {
            return (None, Some(format!("unknown mode {dyn_v:?}")));
        };
        match value("--duo") {
            Ok(Some("photos" | "nora-photos")) => (Some(mode), None),
            Ok(other) => (
                None,
                Some(format!(
                    "--dynamic219 needs --duo photos|nora-photos, got {other:?}"
                )),
            ),
            Err(e) => (None, Some(e)),
        }
    }
}

/// One decoded Kovik record exactly as `append_city` reads it.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Face {
    pub n: u8,
    pub detail: u8,
    pub k: u8,
    pub rgb: [u8; 3],
    pub q: [[f32; 3]; 4],
    pub ribbon: [f32; 3],
}

impl Face {
    fn is_ribbon(&self) -> bool {
        (24..=27).contains(&self.k)
    }
    fn structural(&self) -> bool {
        !NOT_STRUCT.contains(&self.k)
    }
    fn tris(&self) -> u32 {
        u32::from(self.n) - 2
    }
    /// Raw record bytes as stored in the packet (header, points, ribbon).
    fn fnv(&self, mut h: u64) -> u64 {
        let mut eat = |b: &[u8]| {
            for &x in b {
                h = (h ^ u64::from(x)).wrapping_mul(0x0100_0000_01b3);
            }
        };
        eat(&[
            self.n,
            self.detail,
            self.k,
            self.rgb[0],
            self.rgb[1],
            self.rgb[2],
        ]);
        for p in &self.q[..self.n as usize] {
            for x in p {
                eat(&x.to_le_bytes());
            }
        }
        if self.is_ribbon() {
            for x in &self.ribbon {
                eat(&x.to_le_bytes());
            }
        }
        h
    }
    /// Triangles that enter the always-resident RT tier: detail 0,
    /// structural, non-degenerate.
    fn rt0(&self) -> u32 {
        if self.detail != 0 || !self.structural() {
            return 0;
        }
        let mut n = 0;
        for t in [[0, 1, 2], [0, 2, 3]].iter().take(self.tris() as usize) {
            let [a, b, c] = t.map(|i| self.q[i]);
            let u = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
            let v = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
            let x = [
                u[1] * v[2] - u[2] * v[1],
                u[2] * v[0] - u[0] * v[2],
                u[0] * v[1] - u[1] * v[0],
            ];
            if x[0] * x[0] + x[1] * x[1] + x[2] * x[2] > 1e-10 {
                n += 1;
            }
        }
        n
    }
    fn shifted(mut self, o: [f32; 3]) -> Self {
        for p in &mut self.q[..self.n as usize] {
            *p = [p[0] + o[0], p[1] + o[1], p[2] + o[2]];
        }
        self
    }
}

fn mix(mut z: u64) -> u64 {
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
    z ^ (z >> 31)
}

/// Count and multiset signature of structural records whose first vertex
/// lies in a box (xz, with margin).
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Sig {
    pub faces: u32,
    pub tris: u32,
    pub sig: u64,
}
impl Sig {
    fn add(&mut self, f: &Face) {
        self.faces += 1;
        self.tris += f.tris();
        self.sig = self.sig.wrapping_add(mix(f.fnv(FNV0)));
    }
}

/// Whole stream: faces, triangles, RT tier-0 triangles, multiset digest.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Tally {
    pub faces: u64,
    pub tris: u64,
    pub rt0: u64,
    pub digest: u64,
}
impl Tally {
    fn add(&mut self, f: &Face) {
        self.faces += 1;
        self.tris += u64::from(f.tris());
        self.rt0 += u64::from(f.rt0());
        self.digest = self.digest.wrapping_add(mix(f.fnv(FNV0)));
    }
}

/// Run-time terrain queries, passed by the caller (sky_world::ground,
/// sky_world::water). The module never calls them outside `prescan`.
#[derive(Clone, Copy)]
pub struct Terrain {
    pub ground: fn(f64, f64) -> f64,
    pub water: fn(f64, f64) -> f64,
}

#[derive(Clone, Debug, Default)]
struct Plan {
    apply: bool,
    offset: [f32; 3],
    paint: Option<(u8, [u8; 3], [u8; 3])>,
    reason: String,
    expect_fnv: u64,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct View {
    pub name: &'static str,
    pub eye: [f32; 3],
    pub target: [f32; 3],
}

#[derive(Debug, Default)]
pub struct Report {
    pub ok: bool,
    pub lines: Vec<String>,
}

#[derive(Debug, Default)]
struct Counts {
    input: Tally,
    output: Tally,
    old_in: Sig,
    old_out: Sig,
    new_in: Sig,
    new_out: Sig,
    k06_records: u32,
    k06_tris: u32,
    k06_d0: u32,
    k06_fnv: u64,
    painted_k06: u32,
    painted_other: u32,
    shells_removed: u32,
    shells_moved: u32,
    shells_added: u32,
    shells_painted: u32,
    shell_seen: bool,
    restored_bitexact: Option<bool>,
}

pub struct Dyn219 {
    mode: Mode,
    plan: Option<Plan>,
    packet: Option<u8>,
    buf: Vec<Face>,
    tail: Vec<Face>,
    c: Counts,
    errors: Vec<String>,
    new_box: Option<[f32; 6]>,
    finished: bool,
}

fn in_box(b: &[f32; 6], p: [f32; 3]) -> bool {
    p[0] >= b[0] - MARGIN && p[0] <= b[3] + MARGIN && p[2] >= b[2] - MARGIN && p[2] <= b[5] + MARGIN
}
fn shell_bits(s: &[f32; 12]) -> [u32; 8] {
    [s[0], s[1], s[2], s[3], s[4], s[5], s[6], s[7]].map(f32::to_bits)
}
fn shell_radius(s: &[f32; 12]) -> f32 {
    (s[3] * s[3] + s[5] * s[5]).sqrt()
}
/// Footprint corners of an oriented shell, plus its centre (xz).
fn shell_points(s: &[f32; 12], dx: f32, dz: f32) -> [[f32; 2]; 5] {
    let (a, b) = (s[6], s[7]);
    let c = [s[0] + dx, s[2] + dz];
    let mut out = [c; 5];
    for (i, (u, v)) in [(1., 1.), (1., -1.), (-1., 1.), (-1., -1.)]
        .into_iter()
        .enumerate()
    {
        // local x along (a, b), local z along (b, -a), as survey.py::local.
        let lx = u * s[3];
        let lz = v * s[5];
        out[i] = [c[0] + lx * a + lz * b, c[1] + lx * b - lz * a];
    }
    out
}
fn read_u32(b: &[u8], p: &mut usize) -> Result<u32, String> {
    let v = b.get(*p..*p + 4).ok_or("truncated packet")?;
    *p += 4;
    Ok(u32::from_le_bytes(v.try_into().unwrap()))
}
fn read_f32s<const N: usize>(b: &[u8], p: &mut usize) -> Result<[f32; N], String> {
    let mut out = [0f32; N];
    for x in &mut out {
        *x = f32::from_bits(read_u32(b, p)?);
    }
    Ok(out)
}
fn hex(x: u64) -> String {
    format!("\"{x:016x}\"")
}
fn arr(v: &[f32]) -> String {
    let parts: Vec<String> = v.iter().map(|x| format!("{x:.3}")).collect();
    format!("[{}]", parts.join(","))
}
fn esc(s: &str) -> String {
    let mut o = String::with_capacity(s.len() + 2);
    o.push('"');
    for ch in s.chars() {
        match ch {
            '"' => o.push_str("\\\""),
            '\\' => o.push_str("\\\\"),
            c if (c as u32) < 0x20 => {
                let _ = write!(o, "\\u{:04x}", c as u32);
            }
            c => o.push(c),
        }
    }
    o.push('"');
    o
}
fn sig_json(s: &Sig) -> String {
    format!(
        "{{\"faces\":{},\"tris\":{},\"sig\":{}}}",
        s.faces,
        s.tris,
        hex(s.sig)
    )
}

impl Dyn219 {
    pub fn new(mode: Mode) -> Self {
        Self {
            mode,
            plan: None,
            packet: None,
            buf: vec![],
            tail: vec![],
            c: Counts::default(),
            errors: vec![],
            new_box: None,
            finished: false,
        }
    }
    pub fn mode(&self) -> Mode {
        self.mode
    }
    /// Packet set by the last `begin_packet` (None before districts).
    pub fn packet(&self) -> Option<u8> {
        self.packet
    }
    fn applying(&self) -> bool {
        self.plan.as_ref().is_some_and(|p| p.apply)
    }

    /// Before any packet is decoded. `packet` is the fully decompressed
    /// atlas152/06 (KOVIK005), `lights` its `.lights` entries, `existing`
    /// the shells already in the city mesh (settlements) as raw 12-float
    /// slabs. Returns whether the revision will be applied.
    pub fn prescan(
        &mut self,
        r: &mut dyn Read,
        lights: &[[f32; 4]],
        existing: &[[f32; 12]],
        t: Terrain,
    ) -> bool {
        let mut bytes = vec![];
        let plan = match r.read_to_end(&mut bytes).map_err(|e| e.to_string()) {
            Ok(_) => self.decide(&bytes, lights, existing, t),
            Err(e) => Err(e),
        };
        let plan = plan.unwrap_or_else(|reason| Plan {
            apply: false,
            reason,
            expect_fnv: RECORD_FNV,
            ..Plan::default()
        });
        if self.mode == Mode::Reject && !plan.apply {
            // reject must fail at the in-stream check, not earlier.
            self.errors
                .push(format!("reject: prescan already refused: {}", plan.reason));
        }
        let apply = plan.apply;
        self.plan = Some(plan);
        apply
    }

    fn decide(
        &mut self,
        b: &[u8],
        lights: &[[f32; 4]],
        existing: &[[f32; 12]],
        t: Terrain,
    ) -> Result<Plan, String> {
        if b.get(..8) != Some(b"KOVIK005".as_slice()) {
            return Err("packet magic".into());
        }
        let mut p = 8;
        let faces = read_u32(b, &mut p)?;
        p += 8;
        let (mut h, mut tris, mut d0, mut recs) = (FNV0, 0u32, 0u32, 0u32);
        let mut hist: Vec<((u8, [u8; 3]), u32)> = vec![];
        for j in 0..faces {
            let head = b.get(p..p + 6).ok_or("truncated record")?;
            let (n, k) = (head[0], head[2]);
            if !(3..=4).contains(&n) || head[1] > 3 {
                return Err(format!("record {j}: header {head:?}"));
            }
            let len = 6 + 12 * n as usize + if (24..=27).contains(&k) { 12 } else { 0 };
            if (FIRST..=LAST).contains(&j) {
                let rec = b.get(p..p + len).ok_or("truncated record")?;
                for &x in rec {
                    h = (h ^ u64::from(x)).wrapping_mul(0x0100_0000_01b3);
                }
                recs += 1;
                tris += u32::from(n) - 2;
                if head[1] == 0 {
                    d0 += u32::from(n) - 2;
                }
                if !NOT_STRUCT.contains(&k) {
                    let key = (k, [head[3], head[4], head[5]]);
                    match hist.iter_mut().find(|(q, _)| *q == key) {
                        Some((_, c)) => *c += u32::from(n) - 2,
                        None => hist.push((key, u32::from(n) - 2)),
                    }
                }
            }
            p += len;
        }
        if (h, tris, d0, recs) != (RECORD_FNV, TRIANGLES, DETAIL0, LAST - FIRST + 1) {
            return Err(format!(
                "K06-340 drifted: fnv {h:016x} tris {tris} d0 {d0} records {recs}"
            ));
        }
        let shells = read_u32(b, &mut p)? as usize;
        let mut shell = None;
        for i in 0..shells {
            let s: [f32; 12] = read_f32s(b, &mut p)?;
            if i == SHELL_INDEX {
                shell = Some(s);
            }
        }
        let shell = shell.ok_or("shell 340 missing")?;
        if shell_bits(&shell) != SHELL_BITS {
            return Err("shell 340 bits drifted".into());
        }
        let near = |x: f32, z: f32, cx: f32, cz: f32| {
            ((x - cx).powi(2) + (z - cz).powi(2)).sqrt() < ATTACH_R
        };
        let lamps = read_u32(b, &mut p)?;
        let mut lamp_xz = vec![];
        for _ in 0..lamps {
            let l: [f32; 4] = read_f32s(b, &mut p)?;
            lamp_xz.push([l[0], l[2]]);
        }
        let trees = read_u32(b, &mut p)?;
        let mut tree_xz = vec![];
        for _ in 0..trees {
            let tr: [f32; 9] = read_f32s(b, &mut p)?;
            tree_xz.push([tr[0], tr[2]]);
        }
        if p != b.len() {
            return Err(format!("packet tail {} bytes", b.len() - p));
        }
        let attached = |cx: f32, cz: f32| {
            lamp_xz
                .iter()
                .chain(&tree_xz)
                .any(|q| near(q[0], q[1], cx, cz))
                || lights.iter().any(|l| near(l[0], l[2], cx, cz))
        };
        if attached(shell[0], shell[2]) {
            return Err("lamp, tree or light within 40 m of K06-340".into());
        }
        self.c.k06_fnv = h;
        let mut plan = Plan {
            apply: true,
            expect_fnv: RECORD_FNV,
            ..Plan::default()
        };
        match self.mode {
            Mode::Base | Mode::Remove => {}
            Mode::Reject => plan.expect_fnv = RECORD_FNV ^ 1,
            Mode::Move | Mode::Undo | Mode::Rebuild => {
                let sites: &[[f32; 2]] = if self.mode == Mode::Rebuild {
                    &REBUILD_SITES
                } else {
                    &MOVE_SITES
                };
                let g = |q: [f32; 2]| (t.ground)(f64::from(q[0]), f64::from(q[1])) as f32;
                let dry = |q: [f32; 2]| {
                    (t.ground)(f64::from(q[0]), f64::from(q[1]))
                        > (t.water)(f64::from(q[0]), f64::from(q[1])) + 0.5
                };
                let src = shell_points(&shell, 0., 0.)[..4]
                    .iter()
                    .map(|&q| g(q))
                    .fold(f32::INFINITY, f32::min);
                let mut why = vec![];
                let mut chosen = None;
                for &[dx, dz] in sites {
                    let pts = shell_points(&shell, dx, dz);
                    if !pts.iter().all(|&q| dry(q)) {
                        why.push(format!("({dx},{dz}) wet"));
                        continue;
                    }
                    let hs: Vec<f32> = pts[..4].iter().map(|&q| g(q)).collect();
                    let lo = hs.iter().copied().fold(f32::INFINITY, f32::min);
                    let hi = hs.iter().copied().fold(f32::NEG_INFINITY, f32::max);
                    if hi - lo > 15. || !lo.is_finite() || !src.is_finite() {
                        why.push(format!("({dx},{dz}) slope {:.1}", hi - lo));
                        continue;
                    }
                    let (cx, cz) = (shell[0] + dx, shell[2] + dz);
                    let reach = shell_radius(&shell) + 8.;
                    if existing.iter().any(|s| {
                        ((s[0] - cx).powi(2) + (s[2] - cz).powi(2)).sqrt() < reach + shell_radius(s)
                    }) {
                        why.push(format!("({dx},{dz}) settlement shell"));
                        continue;
                    }
                    if attached(cx, cz) {
                        why.push(format!("({dx},{dz}) packet-6 attachment"));
                        continue;
                    }
                    chosen = Some([dx, lo - src, dz]);
                    break;
                }
                plan.offset = chosen.ok_or(format!("no destination: {}", why.join("; ")))?;
                plan.reason = why.join("; ");
                let o = plan.offset;
                self.new_box = Some([
                    BOX[0] + o[0],
                    BOX[1] + o[1],
                    BOX[2] + o[2],
                    BOX[3] + o[0],
                    BOX[4] + o[1],
                    BOX[5] + o[2],
                ]);
            }
            Mode::Paint => {
                hist.sort_by(|a, b| b.1.cmp(&a.1).then(a.0.cmp(&b.0)));
                let (k, rgb) = hist.first().ok_or("no structural paint")?.0;
                let to = if rgb == PAINT { PAINT_ALT } else { PAINT };
                plan.paint = Some((k, rgb, to));
            }
        }
        Ok(plan)
    }

    pub fn begin_packet(&mut self, packet: u8) {
        if !self.buf.is_empty() {
            self.errors
                .push("packet started with K06-340 records still buffered".into());
        }
        self.packet = Some(packet);
    }

    fn emit(&mut self, f: Face, out: &mut Vec<Face>) {
        self.c.output.add(&f);
        if f.structural() {
            if in_box(&BOX, f.q[0]) {
                self.c.old_out.add(&f);
            }
            if let Some(nb) = self.new_box {
                if in_box(&nb, f.q[0]) {
                    self.c.new_out.add(&f);
                }
            }
        }
        out.push(f);
    }

    fn paint(&mut self, mut f: Face, k06: bool) -> Face {
        if let Some(Some((k, rgb, to))) = self
            .applying()
            .then(|| self.plan.as_ref().and_then(|p| p.paint))
        {
            if f.k == k && f.rgb == rgb && !f.is_ribbon() {
                f.rgb = to;
                if k06 {
                    self.c.painted_k06 += 1;
                } else {
                    self.c.painted_other += 1;
                }
            }
        }
        f
    }

    /// One decoded record. Push the returned faces in order with the
    /// original vertex code. Without a plan (prescan not called) the record
    /// passes through and the run is reported invalid.
    pub fn face(&mut self, record: u32, f: Face, out: &mut Vec<Face>) {
        self.c.input.add(&f);
        if f.structural() {
            if in_box(&BOX, f.q[0]) {
                self.c.old_in.add(&f);
            }
            if let Some(nb) = self.new_box {
                if in_box(&nb, f.q[0]) {
                    self.c.new_in.add(&f);
                }
            }
        }
        let k06 = self.packet == Some(PACKET) && (FIRST..=LAST).contains(&record);
        if !k06 {
            let f = self.paint(f, false);
            self.emit(f, out);
            return;
        }
        self.buf.push(f);
        if record == LAST {
            self.release(out);
        }
    }

    fn release(&mut self, out: &mut Vec<Face>) {
        let buf = std::mem::take(&mut self.buf);
        let (mut h, mut tris, mut d0) = (FNV0, 0, 0);
        for f in &buf {
            h = f.fnv(h);
            tris += f.tris();
            if f.detail == 0 {
                d0 += f.tris();
            }
        }
        self.c.k06_records = buf.len() as u32;
        self.c.k06_tris = tris;
        self.c.k06_d0 = d0;
        let expect = self.plan.as_ref().map_or(RECORD_FNV, |p| p.expect_fnv);
        let complete = buf.len() as u32 == LAST - FIRST + 1;
        let verified = complete && h == expect && tris == TRIANGLES && d0 == DETAIL0;
        if !verified {
            if let Some(p) = self.plan.as_mut() {
                if p.apply {
                    p.apply = false;
                    p.reason = format!("in-stream check failed: fnv {h:016x} (expected {expect:016x}), {} records, {tris} tris, {d0} d0", buf.len());
                }
            }
        }
        if !self.applying() {
            for f in buf {
                self.emit(f, out);
            }
            return;
        }
        let o = self.plan.as_ref().map_or([0.; 3], |p| p.offset);
        match self.mode {
            Mode::Base | Mode::Reject => buf.into_iter().for_each(|f| self.emit(f, out)),
            Mode::Remove => {}
            Mode::Move => buf.into_iter().for_each(|f| self.emit(f.shifted(o), out)),
            Mode::Rebuild => self.tail = buf.into_iter().map(|f| f.shifted(o)).collect(),
            Mode::Paint => {
                for f in buf {
                    let f = self.paint(f, true);
                    self.emit(f, out);
                }
            }
            Mode::Undo => {
                // Apply the move, then restore each record from the journal
                // (the original value, never a subtraction).
                let journal = buf.clone();
                let moved: Vec<Face> = buf.into_iter().map(|f| f.shifted(o)).collect();
                let restored: Vec<Face> = moved.iter().zip(&journal).map(|(_, j)| *j).collect();
                let exact = restored
                    .iter()
                    .zip(&journal)
                    .all(|(a, b)| a.fnv(FNV0) == b.fnv(FNV0) && a == b)
                    && moved.iter().zip(&journal).all(|(m, j)| m != j);
                self.c.restored_bitexact = Some(exact);
                restored.into_iter().for_each(|f| self.emit(f, out));
            }
        }
    }

    /// End of one packet's records, before its `flush`.
    pub fn end_packet(&mut self, out: &mut Vec<Face>) {
        if !self.buf.is_empty() {
            self.errors.push(format!(
                "packet ended inside K06-340 ({} records buffered): released unchanged",
                self.buf.len()
            ));
            if let Some(p) = self.plan.as_mut() {
                p.apply = false;
                p.reason = "packet ended inside K06-340".into();
            }
            for f in std::mem::take(&mut self.buf) {
                self.emit(f, out);
            }
        }
        for f in std::mem::take(&mut self.tail) {
            self.emit(f, out);
        }
    }

    /// Raw shell slab of one packet, before `reflection::import`.
    pub fn shells(&mut self, packet: u8, raw: &mut Vec<[f32; 12]>) {
        if let Some(Some((k, rgb, to))) = self
            .applying()
            .then(|| self.plan.as_ref().and_then(|p| p.paint))
        {
            // Shell tint carries linear colour (byte/255)² and material k.
            let lin = |c: [u8; 3]| c.map(|x| (f32::from(x) / 255.).powi(2));
            let (from, into) = (lin(rgb), lin(to));
            for s in raw.iter_mut() {
                if s[11] == f32::from(k)
                    && [s[8], s[9], s[10]].map(f32::to_bits) == from.map(f32::to_bits)
                {
                    s[8..11].copy_from_slice(&into);
                    self.c.shells_painted += 1;
                }
            }
        }
        if packet != PACKET {
            return;
        }
        let Some(s) = raw.get(SHELL_INDEX).copied() else {
            self.errors.push("shell 340 missing in stream".into());
            return;
        };
        if shell_bits(&s) != SHELL_BITS {
            self.errors
                .push("shell 340 bits differ from prescan".into());
            return;
        }
        self.c.shell_seen = true;
        if !self.applying() {
            return;
        }
        let o = self.plan.as_ref().map_or([0.; 3], |p| p.offset);
        let shifted = |mut s: [f32; 12]| {
            s[0] += o[0];
            s[1] += o[1];
            s[2] += o[2];
            s
        };
        match self.mode {
            Mode::Remove => {
                raw.remove(SHELL_INDEX);
                self.c.shells_removed += 1;
            }
            Mode::Move => {
                raw[SHELL_INDEX] = shifted(s);
                self.c.shells_moved += 1;
            }
            Mode::Rebuild => {
                raw.remove(SHELL_INDEX);
                raw.push(shifted(s));
                self.c.shells_removed += 1;
                self.c.shells_added += 1;
            }
            _ => {}
        }
    }

    /// Raw lamp slab of one packet (checked only; never edited). A lamp
    /// within 40 m of the destination makes the run invalid.
    pub fn lamps(&mut self, packet: u8, raw: &[[f32; 4]]) {
        let Some(o) = self
            .plan
            .as_ref()
            .filter(|p| p.apply && p.offset != [0.; 3])
            .map(|p| p.offset)
        else {
            return;
        };
        let c = SHELL_BITS.map(f32::from_bits);
        let (cx, cz) = (c[0] + o[0], c[2] + o[2]);
        let n = raw
            .iter()
            .filter(|l| ((l[0] - cx).powi(2) + (l[2] - cz).powi(2)).sqrt() < ATTACH_R)
            .count();
        if n > 0 {
            self.errors.push(format!(
                "packet {packet}: {n} lamps within 40 m of the destination"
            ));
        }
    }

    /// Regions for C01 `Collector::new` (name, lo, hi), boxes with margin.
    /// Valid after `prescan`.
    pub fn regions(&self) -> Vec<(&'static str, [f32; 3], [f32; 3])> {
        let grow = |b: [f32; 6]| {
            (
                [b[0] - MARGIN, b[1] - MARGIN, b[2] - MARGIN],
                [b[3] + MARGIN, b[4] + MARGIN, b[5] + MARGIN],
            )
        };
        let mut v = vec![];
        let (lo, hi) = grow(BOX);
        v.push(("old", lo, hi));
        if let Some(nb) = self.new_box {
            let (lo, hi) = grow(nb);
            v.push(("new", lo, hi));
        }
        v
    }

    /// Expected triangle-count change per region for C01 `expect`, the same
    /// for main, mirror, shadow and BLAS inputs (all derive from this
    /// stream). Paint changes no count; only the material class changes.
    /// A refused plan expects no change anywhere.
    pub fn expectations(&self) -> Vec<(&'static str, i64)> {
        let t = i64::from(TRIANGLES);
        if !self.applying() {
            return vec![("old", 0)];
        }
        match self.mode {
            Mode::Base | Mode::Paint | Mode::Undo | Mode::Reject => vec![("old", 0)],
            Mode::Remove => vec![("old", -t)],
            Mode::Move | Mode::Rebuild => vec![("old", -t), ("new", t)],
        }
    }

    pub fn views(&self) -> Vec<View> {
        let shell = SHELL_BITS.map(f32::from_bits);
        let c = [shell[0], shell[1], shell[2]];
        let (a, b) = (shell[6], shell[7]);
        let d = 3. * shell[3].max(shell[5]) + 60.;
        let up = BOX[4] - c[1] + 20.;
        let mut v = vec![];
        let mut site = |name_f, name_b, c: [f32; 3]| {
            v.push(View {
                name: name_f,
                eye: [c[0] + a * d, c[1] + up, c[2] + b * d],
                target: c,
            });
            v.push(View {
                name: name_b,
                eye: [c[0] - a * d, c[1] + up, c[2] - b * d],
                target: c,
            });
        };
        site("old_front", "old_back", c);
        if let Some(o) = self
            .plan
            .as_ref()
            .filter(|p| p.offset != [0.; 3])
            .map(|p| p.offset)
        {
            site(
                "new_front",
                "new_back",
                [c[0] + o[0], c[1] + o[1], c[2] + o[2]],
            );
        }
        v
    }

    /// After `districts()` returns. One JSON object per line.
    pub fn finish(&mut self) -> Report {
        self.finished = true;
        let c = &self.c;
        let plan = self.plan.clone();
        let applied = plan.as_ref().is_some_and(|p| p.apply);
        let mut checks: Vec<(&str, bool)> = vec![
            ("prescan", plan.is_some()),
            ("shell_seen", c.shell_seen),
            ("k06_seen", c.k06_records == LAST - FIRST + 1),
            ("no_errors", self.errors.is_empty()),
        ];
        let same = c.input.digest == c.output.digest && c.input.tris == c.output.tris;
        let full = c.old_in.faces == LAST - FIRST + 1;
        match self.mode {
            Mode::Base => checks.extend([
                ("applied", applied),
                ("stream_equal", same),
                ("old_site_full", full),
            ]),
            Mode::Remove => checks.extend([
                ("applied", applied),
                ("old_site_empty", c.old_out.faces == 0),
                (
                    "tris_minus_k06",
                    c.output.tris + u64::from(TRIANGLES) == c.input.tris,
                ),
                ("shell_removed", c.shells_removed == 1),
            ]),
            Mode::Move | Mode::Rebuild => checks.extend([
                ("applied", applied),
                ("old_site_empty", c.old_out.faces == 0),
                ("new_site_was_empty", c.new_in.faces == 0),
                (
                    "new_site_full",
                    c.new_out.faces == LAST - FIRST + 1 && c.new_out.tris == TRIANGLES,
                ),
                ("tris_equal", c.output.tris == c.input.tris),
                ("rt0_equal", c.output.rt0 == c.input.rt0),
                (
                    "shell",
                    if self.mode == Mode::Move {
                        c.shells_moved == 1
                    } else {
                        c.shells_removed == 1 && c.shells_added == 1
                    },
                ),
            ]),
            Mode::Paint => checks.extend([
                ("applied", applied),
                ("painted_k06", c.painted_k06 > 0),
                ("tris_equal", c.output.tris == c.input.tris),
                ("stream_changed", c.input.digest != c.output.digest),
                ("old_site_count_kept", c.old_out.faces == c.old_in.faces),
            ]),
            Mode::Undo => checks.extend([
                ("applied", applied),
                ("restored_bitexact", c.restored_bitexact == Some(true)),
                ("stream_equal", same),
            ]),
            Mode::Reject => checks.extend([
                ("refused", !applied),
                ("stream_equal", same),
                ("old_site_full", full),
            ]),
        }
        let ok = checks.iter().all(|(_, v)| *v);
        let mut lines = vec![];
        let p = plan.unwrap_or_default();
        let paint = p.paint.map_or("null".into(), |(k, f, t)| {
            format!(
                "{{\"k\":{k},\"from\":[{},{},{}],\"to\":[{},{},{}]}}",
                f[0], f[1], f[2], t[0], t[1], t[2]
            )
        });
        lines.push(format!(
            "{{\"event\":\"plan\",\"mode\":\"{}\",\"applied\":{applied},\"offset\":{},\"paint\":{paint},\"note\":{}}}",
            self.mode.name(),
            arr(&p.offset),
            esc(&p.reason)
        ));
        lines.push(format!(
            "{{\"event\":\"k06\",\"id\":\"K06-340\",\"packet\":\"atlas152/06\",\"records\":{},\"tris\":{},\"detail0\":{},\"prescan_fnv\":{}}}",
            c.k06_records, c.k06_tris, c.k06_d0, hex(c.k06_fnv)
        ));
        lines.push(format!(
            "{{\"event\":\"sites\",\"old_box\":{},\"old_before\":{},\"old_after\":{},\"new_box\":{},\"new_before\":{},\"new_after\":{}}}",
            arr(&BOX),
            sig_json(&c.old_in),
            sig_json(&c.old_out),
            self.new_box.map_or("null".into(), |b| arr(&b)),
            sig_json(&c.new_in),
            sig_json(&c.new_out)
        ));
        lines.push(format!(
            "{{\"event\":\"stream\",\"faces_in\":{},\"faces_out\":{},\"tris_in\":{},\"tris_out\":{},\"rt0_in\":{},\"rt0_out\":{},\"digest_in\":{},\"digest_out\":{}}}",
            c.input.faces, c.output.faces, c.input.tris, c.output.tris, c.input.rt0, c.output.rt0, hex(c.input.digest), hex(c.output.digest)
        ));
        lines.push(format!(
            "{{\"event\":\"shells\",\"removed\":{},\"moved\":{},\"added\":{},\"painted\":{},\"painted_k06_faces\":{},\"painted_other_faces\":{}}}",
            c.shells_removed, c.shells_moved, c.shells_added, c.shells_painted, c.painted_k06, c.painted_other
        ));
        let views: Vec<String> = self
            .views()
            .iter()
            .map(|v| {
                format!(
                    "{{\"name\":\"{}\",\"eye\":{},\"target\":{}}}",
                    v.name,
                    arr(&v.eye),
                    arr(&v.target)
                )
            })
            .collect();
        lines.push(format!(
            "{{\"event\":\"views\",\"views\":[{}]}}",
            views.join(",")
        ));
        let cj: Vec<String> = checks.iter().map(|(k, v)| format!("\"{k}\":{v}")).collect();
        let ej: Vec<String> = self.errors.iter().map(|e| esc(e)).collect();
        lines.push(format!(
            "{{\"event\":\"verdict\",\"mode\":\"{}\",\"ok\":{ok},\"checks\":{{{}}},\"errors\":[{}]}}",
            self.mode.name(),
            cj.join(","),
            ej.join(",")
        ));
        Report {
            ok,
            lines: lines.into_iter().map(|l| format!("DYN219 {l}")).collect(),
        }
    }
}

// One revision per whole-scene build. The slot lets kovik.rs reach the
// instance without new parameters through Scene::build.
static SLOT: std::sync::Mutex<Option<Dyn219>> = std::sync::Mutex::new(None);

/// Install for the next scene build (replaces any stale instance).
pub fn arm(mode: Mode) {
    *SLOT.lock().unwrap_or_else(|e| e.into_inner()) = Some(Dyn219::new(mode));
}
pub fn active() -> bool {
    SLOT.lock().map(|s| s.is_some()).unwrap_or(false)
}
/// Runs `f` on the armed instance; None (no work) when not armed.
pub fn with<R>(f: impl FnOnce(&mut Dyn219) -> R) -> Option<R> {
    SLOT.lock()
        .unwrap_or_else(|e| e.into_inner())
        .as_mut()
        .map(f)
}
/// Take the instance after districts(); the next build must arm again.
pub fn disarm() -> Option<Dyn219> {
    SLOT.lock().unwrap_or_else(|e| e.into_inner()).take()
}

/// One line for an ignored or malformed `--dynamic219`.
pub fn ignored_line(why: &str) -> String {
    format!("DYN219 {{\"event\":\"ignored\",\"why\":{}}}", esc(why))
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Decompressed atlas152/06 (python zlib, evidence/raw06.sha256) and its
    /// lights. Real data only; no synthetic fallback.
    fn real() -> (Vec<u8>, Vec<[f32; 4]>) {
        let p = std::env::var("DYN219_RAW06").expect("DYN219_RAW06 = decompressed atlas152/06");
        let l = std::env::var("DYN219_LIGHTS06").expect("DYN219_LIGHTS06 = atlas152/06.lights");
        let lights = std::fs::read(l).unwrap();
        (
            std::fs::read(p).unwrap(),
            lights
                .chunks_exact(16)
                .map(|c| {
                    std::array::from_fn(|i| {
                        f32::from_le_bytes(c[i * 4..i * 4 + 4].try_into().unwrap())
                    })
                })
                .collect(),
        )
    }
    fn flat() -> Terrain {
        fn g(_: f64, _: f64) -> f64 {
            25.0
        }
        fn w(_: f64, _: f64) -> f64 {
            0.0
        }
        Terrain {
            ground: g,
            water: w,
        }
    }
    /// Replays append_city for packet 5 exactly: record decode, face(),
    /// end_packet(), then the shell slab.
    fn replay(d: &mut Dyn219, b: &[u8]) -> (Vec<Face>, Vec<[f32; 12]>) {
        let mut p = 8;
        let n = read_u32(b, &mut p).unwrap();
        p += 8;
        let mut out = vec![];
        let mut tmp = vec![];
        d.begin_packet(PACKET);
        for j in 0..n {
            let h = &b[p..p + 6];
            let mut f = Face {
                n: h[0],
                detail: h[1],
                k: h[2],
                rgb: [h[3], h[4], h[5]],
                q: [[0.; 3]; 4],
                ribbon: [0.; 3],
            };
            p += 6;
            for i in 0..f.n as usize {
                f.q[i] = read_f32s(b, &mut p).unwrap();
            }
            if f.is_ribbon() {
                f.ribbon = read_f32s(b, &mut p).unwrap();
            }
            d.face(j, f, &mut tmp);
            out.append(&mut tmp);
        }
        d.end_packet(&mut tmp);
        out.append(&mut tmp);
        let ns = read_u32(b, &mut p).unwrap();
        let mut shells: Vec<[f32; 12]> = (0..ns).map(|_| read_f32s(b, &mut p).unwrap()).collect();
        d.shells(PACKET, &mut shells);
        (out, shells)
    }
    fn run(mode: Mode) -> (Report, Vec<Face>, Vec<[f32; 12]>, Dyn219) {
        let (raw, lights) = real();
        let mut d = Dyn219::new(mode);
        d.prescan(&mut raw.as_slice(), &lights, &[], flat());
        let (out, shells) = replay(&mut d, &raw);
        let r = d.finish();
        for l in &r.lines {
            println!("{l}");
        }
        (r, out, shells, d)
    }

    #[test]
    fn slot_arms_once() {
        assert!(!active());
        assert!(with(|_| ()).is_none());
        arm(Mode::Base);
        assert!(active() && with(|d| d.mode()) == Some(Mode::Base));
        assert_eq!(disarm().map(|d| d.mode()), Some(Mode::Base));
        assert!(!active());
    }

    #[test]
    fn expectations_follow_the_plan() {
        let mut d = Dyn219::new(Mode::Move);
        assert_eq!(
            d.expectations(),
            vec![("old", 0)],
            "no plan: nothing changes"
        );
        d.plan = Some(Plan {
            apply: true,
            offset: [60., 0., 25.],
            ..Plan::default()
        });
        d.new_box = Some([
            BOX[0] + 60.,
            BOX[1],
            BOX[2] + 25.,
            BOX[3] + 60.,
            BOX[4],
            BOX[5] + 25.,
        ]);
        assert_eq!(d.expectations(), vec![("old", -3245), ("new", 3245)]);
        assert_eq!(d.regions().len(), 2);
    }

    #[test]
    fn parse_requires_photos() {
        let a = |v: &[&str]| v.iter().map(|s| s.to_string()).collect::<Vec<_>>();
        assert_eq!(
            Mode::parse(&a(&["--duo", "nora-photos", "--dynamic219", "move"])).0,
            Some(Mode::Move)
        );
        assert_eq!(
            Mode::parse(&a(&["--dynamic219", "paint", "--duo", "photos"])).0,
            Some(Mode::Paint)
        );
        assert_eq!(Mode::parse(&a(&["--duo", "nora-photos"])), (None, None));
        assert!(
            Mode::parse(&a(&["--duo", "nora-stages", "--dynamic219", "move"]))
                .1
                .is_some()
        );
        assert!(
            Mode::parse(&a(&["--duo", "photos", "--dynamic219", "explode"]))
                .1
                .is_some()
        );
        assert!(Mode::parse(&a(&[
            "--duo",
            "photos",
            "--dynamic219",
            "move",
            "--dynamic219",
            "base"
        ]))
        .1
        .is_some());
        assert!(Mode::parse(&a(&["--duo", "photos", "--dynamic219"]))
            .1
            .is_some());
        assert!(ignored_line("a\"b").starts_with("DYN219 {"));
    }

    #[test]
    #[ignore = "needs DYN219_RAW06 and DYN219_LIGHTS06"]
    fn no_prescan_keeps_original() {
        let (raw, _) = real();
        let mut d = Dyn219::new(Mode::Remove);
        let (out, shells) = replay(&mut d, &raw);
        let r = d.finish();
        assert!(!r.ok);
        assert_eq!(out.len() as u64, d.c.input.faces);
        assert_eq!(d.c.input.digest, d.c.output.digest);
        assert_eq!(shells.len(), 1330);
    }

    #[test]
    #[ignore = "needs DYN219_RAW06 and DYN219_LIGHTS06"]
    fn real_modes() {
        let (base, bo, bs, bd) = run(Mode::Base);
        assert!(base.ok, "{:?}", base.lines);
        assert_eq!(bd.c.old_in.faces, 1626);
        for m in [
            Mode::Remove,
            Mode::Move,
            Mode::Rebuild,
            Mode::Paint,
            Mode::Undo,
            Mode::Reject,
        ] {
            let (r, o, s, d) = run(m);
            assert!(r.ok, "{m:?}: {:?}", r.lines);
            assert!(r
                .lines
                .iter()
                .all(|l| l.starts_with("DYN219 {") && l.ends_with('}')));
            match m {
                Mode::Remove => {
                    assert_eq!(o.len(), bo.len() - 1626);
                    assert_eq!(s.len(), bs.len() - 1);
                    assert!(!s.iter().any(|x| shell_bits(x) == SHELL_BITS));
                }
                Mode::Move => {
                    assert_eq!(o.len(), bo.len());
                    // Same slots: every non-K06 record identical in place.
                    let diff = o.iter().zip(&bo).filter(|(a, b)| a != b).count();
                    assert_eq!(diff, 1626);
                    assert_eq!(s.len(), bs.len());
                }
                Mode::Rebuild => {
                    assert_eq!(o.len(), bo.len());
                    assert_eq!(s.len(), bs.len());
                    // Copies sit at the tail of the packet, in source order.
                    let tail = &o[o.len() - 1626..];
                    let o_off = d.plan.as_ref().unwrap().offset;
                    let src: Vec<Face> = bo
                        .iter()
                        .filter(|f| in_box(&BOX, f.q[0]) && f.structural())
                        .copied()
                        .collect();
                    assert_eq!(src.len(), 1626);
                    assert!(tail.iter().zip(&src).all(|(t, s)| *t == s.shifted(o_off)));
                }
                Mode::Paint => {
                    assert_eq!(o.len(), bo.len());
                    assert!(d.c.painted_k06 > 0);
                }
                Mode::Undo | Mode::Reject => {
                    assert_eq!(o, bo, "{m:?} must equal base");
                    assert_eq!(s, bs);
                }
                Mode::Base => {}
            }
        }
    }

    #[test]
    #[ignore = "needs DYN219_RAW06 and DYN219_LIGHTS06"]
    fn real_refusals_keep_old() {
        let (raw, lights) = real();
        // Wet everywhere: move must refuse in prescan and keep the original.
        fn g(_: f64, _: f64) -> f64 {
            0.0
        }
        fn w(_: f64, _: f64) -> f64 {
            10.0
        }
        let mut d = Dyn219::new(Mode::Move);
        assert!(!d.prescan(
            &mut raw.as_slice(),
            &lights,
            &[],
            Terrain {
                ground: g,
                water: w
            }
        ));
        let (o, _) = replay(&mut d, &raw);
        let r = d.finish();
        assert!(!r.ok && r.lines.iter().any(|l| l.contains("no destination")));
        assert_eq!(d.c.input.digest, d.c.output.digest);
        assert_eq!(o.len() as u64, d.c.input.faces);
        // A settlement shell at every destination refuses too.
        let blockers: Vec<[f32; 12]> = MOVE_SITES
            .iter()
            .map(|s| {
                let mut x = [0f32; 12];
                x[0] = 1822.3 + s[0];
                x[2] = -2633.6 + s[1];
                x[3] = 5.;
                x[5] = 5.;
                x
            })
            .collect();
        let mut d = Dyn219::new(Mode::Move);
        assert!(!d.prescan(&mut raw.as_slice(), &lights, &blockers, flat()));
        // A corrupted packet is refused before anything is decoded.
        let mut bad = raw.clone();
        let mut p = 20;
        for _ in 0..FIRST + 7 {
            p += 6
                + 12 * bad[p] as usize
                + if (24..=27).contains(&bad[p + 2]) {
                    12
                } else {
                    0
                };
        }
        bad[p + 9] ^= 1; // a coordinate byte of K06-340 record FIRST+7
        let mut d = Dyn219::new(Mode::Remove);
        assert!(!d.prescan(&mut bad.as_slice(), &lights, &[], flat()));
    }
}
