#[allow(private_interfaces)]
mod cpu {
    include!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/project.rs");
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
    for line in std::fs::read_to_string("targets.csv")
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
include!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/r4/micro4.rs");

    fn crc<T: bytemuck::Pod>(slice: &[T]) -> u32 {
        let mut c = flate2::Crc::new();
        c.update(bytemuck::cast_slice(slice));
        c.sum()
    }
    pub fn run() {
        let mut ff = frames();
        let mut log = csv_file(
            "micro_views.csv",
            "serial,px,py,pz,eye_x,eye_y,eye_z,vp_f32_hex,q_f32_hex",
        );
        let mut geo = csv_file("micro_geo.csv", "page,vertices,v31,vcrc,icrc,indices,bytes");
        let mut draw: BTreeMap<(usize, usize), Vec<(usize, usize, usize)>> = BTreeMap::new();
        for line in std::fs::read_to_string("expected_f.csv")
            .unwrap()
            .lines()
            .skip(1)
        {
            let a: Vec<usize> = line.split(',').map(|x| x.parse().unwrap()).collect();
            draw.entry((a[0], a[1]))
                .or_default()
                .push((a[8], a[2], a[3]));
        }
        let mut o = Stream::new("facade");
        for f in &ff {
            write!(
                log,
                "{},{},{},{},{},{},{},",
                f.s, f.v.p.x, f.v.p.y, f.v.p.z, f.v.eye.x, f.v.eye.y, f.v.eye.z
            )
            .unwrap();
            for c in f.vp.to_cols_array() {
                write!(log, "{:08x}", c.to_bits()).unwrap()
            }
            write!(log, ",").unwrap();
            let ticks = ((frame_time(f.s - 1) + LEAD) * 120.).round() as u32;
            for c in at(ticks as f32 / 120. - LEAD).q.to_array() {
                write!(log, "{:08x}", c.to_bits()).unwrap()
            }
            writeln!(log).unwrap()
        }
        let mut pg = 0;
        for pack in PACKS {
            let bytes = std::fs::read(pack).unwrap();
            append_city(
                &mut Mesh::default(),
                true,
                &bytes,
                Some(&mut |m| {
                    pg += 1;
                    assert!(FacadeVertex::supports(&m));
                    let enc: Vec<FacadeVertex> =
                        m.vertices.iter().map(FacadeVertex::encode).collect();
                    let width = if enc.len() <= 65536 { 2 } else { 4 };
                    let n31 = enc.iter().filter(|q| q.normal_material[3] == 31).count();
                    let icrc = if width == 4 {
                        crc(&m.indices)
                    } else {
                        crc(&m
                            .indices
                            .iter()
                            .map(|&n| u16::try_from(n).unwrap())
                            .collect::<Vec<_>>())
                    };
                    writeln!(
                        geo,
                        "{pg},{},{n31},{},{icrc},{},{width}",
                        enc.len(),
                        crc(&enc),
                        m.indices.len()
                    )
                    .unwrap();
                    for f in &mut ff {
                        if let Some(ss) = draw.get(&(f.s, pg)) {
                            for &(d, lo, hi) in ss {
                                for i in (lo..hi).step_by(3) {
                                    let idx = [m.indices[i], m.indices[i + 1], m.indices[i + 2]];
                                    let v = idx.map(|n| enc[n as usize]);
                                    let tag = v[0].normal_material[3];
                                    assert!(v.iter().all(|x| x.normal_material[3] == tag));
                                    f.tri(
                                        &mut o,
                                        "facade",
                                        pg,
                                        d,
                                        i,
                                        tag as i32,
                                        idx,
                                        v.map(|x| Vec3::from(x.xyz)),
                                        false,
                                    );
                                }
                            }
                        }
                    }
                }),
            );
        }
        assert_eq!(pg, 22);
        let mut count = csv_file("micro_counts.csv", "serial,drawn,sampled_centers,cover_events");
        for f in ff {
            writeln!(
                count,
                "{},{},{},{}",
                f.s,
                f.drawn,
                f.rows.iter().map(|r| r.len()).sum::<usize>(),
                f.covered
            )
            .unwrap()
        }
        o.finish();
    }
}
fn main() {
    cpu::run()
}
