// Sparse registration with original full-screen clip. Stored world positions are exact f32 bit patterns.
include!("../project.rs");
type Zip = flate2::write::ZlibEncoder<BufWriter<File>>;
fn zip(name: &str, cols: &str) -> Zip {
    let mut f = Zip::new(
        BufWriter::new(File::create_new(name).unwrap()),
        flate2::Compression::fast(),
    );
    writeln!(f, "{cols}").unwrap();
    f
}
struct Stream {
    tris: Zip,
    cover: Zip,
    id: u32,
}
impl Stream {
    fn new(label: &str) -> Self {
        Self {
            tris: zip(
                &format!("{label}-tris.csv.z"),
                "id,serial,kind,page,draw0,first,tag,i0,i1,i2,xyz_f32_hex,winding,area,clip_mask",
            ),
            cover: zip(
                &format!("{label}-cover.csv.z"),
                "id,x,y,mode,depth,depth_bits,edge,subtri",
            ),
            id: 0,
        }
    }
    fn finish(self) {
        self.tris.finish().unwrap().flush().unwrap();
        self.cover.finish().unwrap().flush().unwrap();
    }
}
struct Frame {
    s: usize,
    v: View,
    vp: Mat4,
    rows: Vec<Vec<usize>>,
    ys: Vec<usize>,
    drawn: u64,
    covered: u64,
}
fn frames() -> Vec<Frame> {
    let mut all: BTreeMap<usize, BTreeSet<(usize, usize)>> = BTreeMap::new();
    for line in std::fs::read_to_string("pixels.csv")
        .unwrap()
        .lines()
        .skip(1)
    {
        let t: Vec<usize> = line.split(',').map(|s| s.parse().unwrap()).collect();
        assert!(all.entry(t[0]).or_default().insert((t[1], t[2])));
    }
    let mut ff = vec![];
    for (s, xy) in all {
        let (v, vp) = make_view(s);
        let mut rows = vec![vec![]; H];
        for (x, y) in xy {
            assert!(x < W && y < H);
            rows[y].push(x)
        }
        let ys = (0..H).filter(|&y| !rows[y].is_empty()).collect();
        ff.push(Frame {
            s,
            v,
            vp,
            rows,
            ys,
            drawn: 0,
            covered: 0,
        });
    }
    ff
}
fn snap_xy(p: DVec3) -> DVec3 {
    DVec3::new(
        (p.x * 256.).round_ties_even() / 256.,
        (p.y * 256.).round_ties_even() / 256.,
        p.z,
    )
}
fn hit(p: DVec3, [mut a, mut b, c]: [DVec3; 3]) -> Option<(f32, f64)> {
    let mut d = det(a, b, c);
    if d == 0. {
        return None;
    }
    if d < 0. {
        std::mem::swap(&mut a, &mut b);
        d = -d
    }
    let (u, v, w) = (det(b, c, p), det(c, a, p), det(a, b, p));
    if !accepts(u, top_left(b, c)) || !accepts(v, top_left(c, a)) || !accepts(w, top_left(a, b)) {
        return None;
    }
    let z = ((u * a.z + v * b.z + w * c.z) / d) as f32;
    let r = |a: DVec3, b: DVec3| (a - b).truncate().length();
    let e = (u / r(b, c)).min(v / r(c, a)).min(w / r(a, b));
    Some((z, e))
}
impl Frame {
    fn tri(
        &mut self,
        o: &mut Stream,
        kind: &str,
        page: usize,
        draw: usize,
        i: usize,
        tag: i32,
        idx: [u32; 3],
        xyz: [Vec3; 3],
        relative: bool,
    ) {
        self.drawn += 1;
        let s = clip(xyz.map(|p| {
            let q = if relative { p } else { p - self.v.p };
            (self.vp * q.extend(1.)).as_dvec4()
        }));
        if s.kind < 2 {
            return;
        }
        let mut id = 0;
        for j in 2..s.len {
            let a = s.v[0];
            let b = s.v[j - 1];
            let c = s.v[j];
            let lo = a.min(b).min(c);
            let hi = a.max(b).max(c);
            // Broadphase includes exact and quantized (1/256) xy; it never changes the viewport.
            let x0 = (lo.x - 0.503).ceil().max(0.) as usize;
            let y0 = (lo.y - 0.503).ceil().max(0.) as usize;
            let x1 = (hi.x - 0.497).floor() as isize;
            let y1 = (hi.y - 0.497).floor() as isize;
            if x0 as isize > x1 || y0 as isize > y1 {
                continue;
            }
            let f = self.ys.partition_point(|&k| k < y0);
            for &y in &self.ys[f..] {
                if y as isize > y1 {
                    break;
                }
                let row = &self.rows[y];
                for &x in &row[row.partition_point(|&k| k < x0)..] {
                    if x as isize > x1 {
                        break;
                    }
                    let p = DVec3::new(x as f64 + 0.5, y as f64 + 0.5, 0.);
                    for (mode, vs) in [[a, b, c], [a, b, c].map(snap_xy)].into_iter().enumerate() {
                        if let Some((z, e)) = hit(p, vs) {
                            if id == 0 {
                                o.id += 1;
                                id = o.id;
                                write!(
                                    o.tris,
                                    "{id},{},{kind},{page},{draw},{i},{tag},{},{},{},",
                                    self.s, idx[0], idx[1], idx[2]
                                )
                                .unwrap();
                                for p in xyz {
                                    for n in p.to_array() {
                                        write!(o.tris, "{:08x}", n.to_bits()).unwrap()
                                    }
                                }
                                writeln!(
                                    o.tris,
                                    ",{},{:.15e},{}",
                                    FACES[s.kind as usize], s.a, s.or
                                )
                                .unwrap();
                            }
                            self.covered += u64::from(mode == 0);
                            writeln!(
                                o.cover,
                                "{id},{x},{y},{mode},{z},{},{:.10e},{}",
                                z.to_bits(),
                                if s.or == 0 { e } else { -1. },
                                j - 2
                            )
                            .unwrap()
                        }
                    }
                }
            }
        }
    }
}
