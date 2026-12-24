// MC1, offline Rust 2021, std only. Draft. Schema and limitations in report.md.
// stdout is provisional until END and a successful exit. Never writes to the renderer.
use std::collections::{BTreeMap, BTreeSet};
use std::env;
use std::fs::File;
use std::io::{self, BufRead, BufReader, BufWriter, Write};

type Result<T> = std::result::Result<T, String>;
fn check(ok: bool, why: &str) -> Result<()> {
    if ok { Ok(()) } else { Err(why.to_owned()) }
}
fn io_err(e: io::Error) -> String { e.to_string() }
fn token(s: &str) -> bool {
    !s.is_empty() && s != "-" && s.len() <= 128 &&
        s.bytes().all(|b| b.is_ascii_alphanumeric() || b"_.:-".contains(&b))
}
fn uint(s: &str) -> Result<u32> {
    let v = s.parse::<u32>().map_err(|_| format!("expected u32, got {s}"))?;
    check(v.to_string() == s, "noncanonical integer")?;
    Ok(v)
}
fn fp(s: &str) -> Result<u32> {
    check(s.len() == 8 && s.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)),
          "expected 8 lowercase hex digits")?;
    let v = u32::from_str_radix(s, 16).map_err(|e| e.to_string())?;
    check(f32::from_bits(v).is_finite(), "nonfinite FP32")?;
    Ok(v)
}
fn vector(s: &str) -> Result<Vec<u32>> {
    if s == "-" { return Ok(Vec::new()); }
    s.split(',').map(fp).collect()
}
struct Capture {
    file: BufReader<File>,
    label: String,
    // MC1 role capture variant width height pass frozen frame probe snapshot main mirror shadow as table
    head: Vec<String>,
}
impl Capture {
    fn open(path: &str, role: &str) -> Result<Self> {
        let mut file = BufReader::new(File::open(path).map_err(io_err)?);
        let mut line = String::new();
        file.read_line(&mut line).map_err(io_err)?;
        let h: Vec<String> = line.trim_end_matches('\n').split('\t').map(str::to_owned).collect();
        check(h.len() == 16 && h[0] == "MC1" && h[1] == role && h.iter().all(|s| token(s)),
              "header, role or missing metadata")?;
        check(matches!(h[6].as_str(), "main" | "mirror"), "unsupported pass")?;
        check(h[11..].iter().all(|stamp| stamp == &h[10]), "mixed snapshot stamps")?;
        Ok(Self { file, label: role.into(), head: h })
    }
    fn row(&mut self, x: usize, y: usize) -> Result<Pixel> {
        let mut line = String::new();
        self.file.read_line(&mut line).map_err(io_err)?;
        Pixel::parse(line.trim_end_matches('\n'), x, y)
            .map_err(|e| format!("{} ({x},{y}) {e}", self.label))
    }
}
#[derive(PartialEq, Eq)]
struct Query {
    site: String,
    // "miss", "skip", or AS namespace + exact unsigned primitive + stable object.
    identity: String,
    distance: Option<u32>,
}
fn queries(s: &str, win: &str) -> Result<Vec<Query>> {
    let mut out = Vec::new();
    if s != "-" {
        for item in s.split(',') {
            let (site, value) = item.split_once('=').ok_or("query syntax")?;
            check(token(site) && out.iter().all(|q: &Query| q.site != site), "bad/duplicate site")?;
            let (identity, distance) = match value {
                "skip" | "miss" => (value.into(), None),
                _ => {
                    let f: Vec<_> = value.split('/').collect();
                    check(f.len() == 4 && matches!(f[0], "C" | "T" | "V") && token(f[2]),
                          "bad AS/primitive/object/distance")?;
                    uint(f[1])?;
                    let d = fp(f[3])?;
                    check(f32::from_bits(d) >= 0.0, "negative distance")?;
                    (f[..3].join("/"), Some(d))
                }
            };
            out.push(Query { site: site.into(), identity, distance });
        }
    }
    check(win == "-" || out.iter().any(|q| q.site == win && q.distance.is_some()),
          "winner has no hardware hit")?;
    Ok(out)
}
struct Pixel {
    rgba: [u32; 4],
    class: String,
    surface: String,
    branch: String,
    deriv: Vec<u32>,
    inputs: Vec<u32>,
    rays: Vec<Query>,
    win: String,
    mix: Vec<u32>,
    raw: String,
}
impl Pixel {
    fn parse(line: &str, x: usize, y: usize) -> Result<Self> {
        let c: Vec<_> = line.split('\t').collect();
        check(c.len() == 12 && uint(c[0])? as usize == x && uint(c[1])? as usize == y,
              "missing, duplicate or out-of-order pixel")?;
        let rgba = vector(c[2])?.try_into().map_err(|_| "RGBA size")?;
        check(matches!(c[3], "glass"|"terrain"|"lake"|"river"|"sea"|"other"|"background"),
              "unknown receiver")?;
        check(token(c[4]) && token(c[5]), "missing receiver key/path")?;
        let deriv = vector(c[6])?;
        let inputs = vector(c[7])?;
        let rays = queries(c[8], c[9])?;
        let mix = vector(c[10])?;
        if matches!(c[3], "glass" | "terrain" | "lake" | "river") {
            check(!deriv.is_empty() && !inputs.is_empty() && !mix.is_empty() && !rays.is_empty(),
                  "incomplete target receiver trace")?;
        }
        check(c[11] == "complete", "invalid, missing or overflowed probe")?;
        Ok(Self { rgba, class: c[3].into(), surface: c[4].into(), branch: c[5].into(),
                  deriv, inputs, rays, win: c[9].into(), mix, raw: c[2..11].join("|") })
    }
    fn winner(&self) -> Option<(&str, &str)> {
        self.rays.iter().find(|q| q.site == self.win)
            .map(|q| (q.site.as_str(), q.identity.as_str()))
    }
    fn boundary(&self, b: &Self) -> bool {
        self.class != b.class || self.surface != b.surface || self.branch != b.branch
    }
    fn flags(&self, b: &Self) -> u16 {
        let mut f = 0;
        if self.rgba != b.rgba { f |= 1; }
        if self.class != b.class || self.surface != b.surface { f |= 2; }
        if self.branch != b.branch { f |= 4; }
        if self.deriv != b.deriv { f |= 8; }
        if self.inputs != b.inputs { f |= 16; }
        if self.rays.iter().map(|q| (&q.site, &q.identity))
            .ne(b.rays.iter().map(|q| (&q.site, &q.identity))) { f |= 32; }
        if self.winner() != b.winner() { f |= 64; }
        if self.rays.iter().map(|q| (&q.site, q.distance))
            .ne(b.rays.iter().map(|q| (&q.site, q.distance))) { f |= 128; }
        if self.mix != b.mix { f |= 256; }
        f
    }
}
#[derive(Default)]
struct Score {
    aa: [f64; 4],
    bb: [f64; 4],
    peak: [f64; 4],
    gap: [f64; 4],
    above_a: u8,
    separated: u8,
    cross: u16,
    self_a: u16,
    self_b: u16,
}
fn compare([a, a1, b, b1]: [&Pixel; 4]) -> Score {
    let mut s = Score {
        cross: a.flags(b) | a.flags(b1) | a1.flags(b) | a1.flags(b1),
        self_a: a.flags(a1), self_b: b.flags(b1), ..Score::default()
    };
    for k in 0..4 {
        let [u,v,w,z] = [a,a1,b,b1].map(|p| f32::from_bits(p.rgba[k]) as f64);
        s.aa[k] = (u-v).abs();
        s.bb[k] = (w-z).abs();
        s.peak[k] = (u.max(v)-w.min(z)).abs().max((w.max(z)-u.min(v)).abs());
        s.gap[k] = 0f64.max(u.min(v)-w.max(z)).max(w.min(z)-u.max(v));
        if s.peak[k] > s.aa[k] { s.above_a |= 1 << k; }
        if s.gap[k] > s.aa[k].max(s.bb[k]) { s.separated |= 1 << k; }
    }
    s
}
#[derive(Default)]
struct Counts {
    total: u64, raw: u64, above: u64, separated: u64, unstable: u64,
    hit: u64, winner: u64, deriv: u64, edge: u64, silent: u64, max: f64,
}
impl Counts {
    fn update(&mut self, s: &Score, edge: bool) {
        self.total += 1;
        self.raw += u64::from(s.cross & 1 != 0);
        self.above += u64::from(s.above_a != 0);
        self.separated += u64::from(s.separated != 0);
        self.unstable += u64::from((s.self_a | s.self_b) != 0);
        self.hit += u64::from(s.cross & 32 != 0);
        self.winner += u64::from(s.cross & 64 != 0);
        self.deriv += u64::from(s.cross & 8 != 0);
        self.edge += u64::from(edge && s.cross != 0);
        self.silent += u64::from(s.cross != 0 && s.cross & 1 == 0);
        for v in s.peak { self.max = self.max.max(v); }
    }
}
fn run() -> Result<()> {
    let args: Vec<_> = env::args().skip(1).collect();
    check(matches!(args.len(), 2 | 4), "expected A0 B0 or A0 A1 B0 B1")?;
    let repeated = args.len() == 4;
    let roles: &[&str] = if repeated { &["A0","A1","B0","B1"] } else { &["A0","B0"] };
    let mut files: Vec<_> = args.iter().zip(roles).map(|(p,r)| Capture::open(p,r))
        .collect::<Result<_>>()?;
    let first = &files[0].head;
    let (w,h) = (uint(&first[4])? as usize, uint(&first[5])? as usize);
    check((1..=32768).contains(&w) && (1..=32768).contains(&h), "invalid dimensions")?;
    let mut ids = BTreeSet::new();
    for f in &files {
        check(ids.insert(f.head[2].clone()), "repeated capture ID")?;
        check(first[4..] == f.head[4..], "frame, probe, dimensions or snapshot mismatch")?;
        let anchor = if f.label.starts_with('A') { 0 } else { files.len()-1 };
        check(f.head[3] == files[anchor].head[3], "variant mismatch within arm")?;
    }
    let mut out = BufWriter::new(io::stdout().lock());
    writeln!(out, "MODE\t{}", if repeated { "repeats" } else { "strict_uncalibrated" }).map_err(io_err)?;
    for f in &files { writeln!(out, "INPUT\t{}", f.head.join("\t")).map_err(io_err)?; }
    writeln!(out, "FIELDS\tx\ty\tquad\tcross\tselfA\tselfB\tstableBits\taboveA\tseparated\tAA\tBB\tpeak\tgap\t{}",
             roles.join("\t")).map_err(io_err)?;
    let mut groups = BTreeMap::<String, Counts>::new();
    let mut all = Counts::default();
    // Two scanlines per file. Include both arms and both repeats in the boundary proxy.
    for top in (0..h).step_by(2) {
        let bottom = (top + 2).min(h);
        let mut bands = Vec::new();
        for f in &mut files {
            let mut band = Vec::with_capacity(w*(bottom-top));
            for y in top..bottom {
                for x in 0..w { band.push(f.row(x,y)?); }
            }
            bands.push(band);
        }
        for y in top..bottom {
            for x in 0..w {
                let i = (y-top)*w+x;
                let x0 = x & !1;
                let clipped = x0+1 >= w || bottom-top < 2;
                let boundary = bands.iter().any(|band| (0..bottom-top).any(|dy|
                    (x0..(x0+2).min(w)).any(|xx| band[i].boundary(&band[dy*w+xx]))));
                let quad = match (clipped, boundary) {
                    (true,true) => "partial-edge", (true,false) => "partial",
                    (false,true) => "edge", (false,false) => "interior",
                };
                let a = &bands[0][i];
                let b = &bands[if repeated {2} else {1}][i];
                let s = compare(if repeated { [a,&bands[1][i],b,&bands[3][i]] } else { [a,a,b,b] });
                all.update(&s, boundary);
                groups.entry(a.class.clone()).or_default().update(&s, boundary);
                if (s.cross | s.self_a | s.self_b) == 0 { continue; }
                let stable = if repeated { s.cross & !(s.self_a | s.self_b) } else { 0 };
                write!(out,"PIX\t{x}\t{y}\t{quad}\t{}\t{}\t{}\t{}\t{}\t{}\t{:?}\t{:?}\t{:?}\t{:?}",
                       s.cross,s.self_a,s.self_b,stable,s.above_a,s.separated,s.aa,s.bb,s.peak,s.gap).map_err(io_err)?;
                for band in &bands { write!(out, "\t{}", band[i].raw).map_err(io_err)?; }
                writeln!(out).map_err(io_err)?;
            }
        }
    }
    for f in &mut files {
        check(f.file.fill_buf().map_err(io_err)?.is_empty(), "trailing pixels or bytes")?;
    }
    groups.insert("ALL".into(), all);
    writeln!(out,"SUMMARY_FIELDS\tA0_class\ttotal\traw\taboveA\tseparated\tunstable\thit\twinner\tderiv\tedge\tsilent\tmax").map_err(io_err)?;
    for (name,c) in groups {
        writeln!(out,"SUMMARY\t{name}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{:?}",
                 c.total,c.raw,c.above,c.separated,c.unstable,c.hit,c.winner,c.deriv,c.edge,c.silent,c.max).map_err(io_err)?;
    }
    writeln!(out, "END\t{}", w*h).map_err(io_err)?;
    out.flush().map_err(io_err)
}
fn main() {
    if let Err(e) = run() {
        eprintln!("INVALID {e} — discard incomplete output");
        std::process::exit(2);
    }
}
