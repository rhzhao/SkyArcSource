// Standalone D1 CPU replay. No renderer, device, pipeline or engine build.
#[allow(private_interfaces)]
mod cpu {
    include!("../project.rs");
    #[derive(Clone, Copy)]
    struct Pv {
        p: Vec3,
        mat: i8,
    }
    struct Geo {
        v: Vec<Pv>,
        i: Vec<u32>,
    }
    #[derive(Clone, Copy, Debug)]
    struct Draw {
        page: usize,
        start: usize,
        end: usize,
        parent: usize,
    }
    struct Image {
        ids: Vec<Owner>,
        z: Vec<f32>,
        n: usize,
        hits: u64,
        ties: u64,
    }
    fn read_rows(name: &str) -> Vec<Vec<usize>> {
        std::fs::read_to_string(name)
            .unwrap()
            .lines()
            .skip(1)
            .map(|l| l.split(',').map(|x| x.parse::<usize>().unwrap()).collect())
            .collect()
    }
    fn put(out: &mut impl Write, data: &[f32]) {
        for &v in data {
            out.write_all(&v.to_le_bytes()).unwrap()
        }
    }
    fn export_roi(geo: &[Geo]) {
        let (v, vp) = make_view(325);
        let mut out = BufWriter::new(File::create_new("sample-vp.f32").unwrap());
        put(&mut out, &v.p.to_array());
        put(&mut out, &v.eye.to_array());
        put(&mut out, &vp.to_cols_array());
        for row in read_rows("selected.csv") {
            let g = &geo[row[0] - 1];
            let id = &g.i[row[1]..row[1] + 3];
            let mut p = [Vec3::ZERO; 3];
            for j in 0..3 {
                assert_eq!(id[j] as usize, row[2 + j]);
                let t = g.v[id[j] as usize];
                assert_eq!(t.mat as usize, row[5]);
                p[j] = t.p;
            }
            for t in [p[0], p[1], p[2], (p[0] + p[2]) * 0.5] {
                let a = t - v.p;
                let q = vp * a.extend(1.);
                assert!(q.w > q.z && q.z > 0.);
                put(&mut out, &t.to_array());
                put(&mut out, &a.to_array());
                put(&mut out, &q.to_array());
            }
        }
        out.flush().unwrap();
    }
    fn draw(v: &View, vp: Mat4, geo: &[Geo], cmd: &[Draw], reject_only: bool) -> Image {
        let size = if reject_only { 0 } else { W * H };
        let mut img = Image {
            ids: vec![Owner::default(); size],
            z: vec![0.; size],
            n: 0,
            hits: 0,
            ties: 0,
        };
        for d in cmd {
            let g = &geo[d.page - 1];
            for i in (d.start..d.end).step_by(3) {
                let idx = [g.i[i], g.i[i + 1], g.i[i + 2]];
                let verts = idx.map(|j| g.v[j as usize]);
                let vv = verts.map(|a| (vp * (a.p - v.p).extend(1.)).as_dvec4());
                let s = clip(vv);
                img.n += 1;
                if reject_only {
                    assert_eq!(s.kind, 0, "removed triangle reached clip volume {d:?} {i}");
                    continue;
                }
                if s.kind < 2 {
                    continue;
                }
                let owner = Owner {
                    first: i as u32,
                    key: Key {
                        page: d.page as u8,
                        mat: verts[0].mat,
                        kind: s.kind,
                        draw: (d.parent + 1) as u8,
                        tile: 0,
                    },
                };
                for j in 2..s.len {
                    let (n, t) =
                        raster(s.v[0], s.v[j - 1], s.v[j], owner, &mut img.z, &mut img.ids);
                    img.hits += n;
                    img.ties += t;
                }
            }
        }
        img
    }
    fn check_history(serial: usize, img: &Image) {
        if !matches!(serial, 325 | 565 | 610) {
            return;
        }
        let path = format!(
            "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/data/owner-{serial}.le.z"
        );
        let mut data = vec![];
        ZlibDecoder::new(File::open(path).unwrap())
            .read_to_end(&mut data)
            .unwrap();
        assert_eq!(data.len(), 12 * W * H);
        for ((o, z), b) in img.ids.iter().zip(&img.z).zip(data.chunks_exact(12)) {
            assert_eq!(
                b[..4],
                [o.key.page, o.key.kind, o.key.mat as u8, o.key.draw]
            );
            assert_eq!(b[4..8], o.first.to_le_bytes());
            assert_eq!(b[8..12], z.to_le_bytes());
        }
    }
    fn altered_owner(f: &Image, q: &Image) -> [usize; 4] {
        let mut c = [0; 4];
        for j in 0..W * H {
            let (a, b) = (f.ids[j], q.ids[j]);
            c[0] += ((a.key.page == 0) != (b.key.page == 0)) as usize;
            c[1] += (a != b) as usize;
            c[2] += (a.key.mat != b.key.mat) as usize;
            c[3] += (f.z[j].to_bits() != q.z[j].to_bits()) as usize;
        }
        c
    }
    pub fn run() {
        let out = std::env::current_dir().unwrap();
        assert_eq!(
            out.parent().unwrap().to_str().unwrap(),
            "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/r2"
        );
        sanity();
        let mut geo = vec![];
        let mut pages = vec![];
        for pack in PACKS {
            let data = std::fs::read(pack).unwrap();
            append_city(
                &mut Mesh::default(),
                true,
                &data,
                Some(&mut |m| {
                    assert!(FacadeVertex::supports(&m));
                    let v: Vec<_> = m
                        .vertices
                        .iter()
                        .map(|a| {
                            let p = FacadeVertex::encode(a);
                            assert_eq!(p.xyz, a.p);
                            Pv {
                                p: p.xyz.into(),
                                mat: p.normal_material[3],
                            }
                        })
                        .collect();
                    let id = Identity {
                        page: pages.len() + 1,
                        n: (m.indices.len() / 3) as u32,
                        w: if v.len() <= 65536 { 2 } else { 4 },
                    };
                    for tr in m.indices.chunks_exact(3) {
                        assert!(tr
                            .iter()
                            .all(|&i| v[i as usize].mat == v[tr[0] as usize].mat));
                    }
                    pages.push(Page {
                        id,
                        tiles: m.scenery,
                    });
                    geo.push(Geo { v, i: m.indices });
                }),
            );
        }
        assert_eq!(geo.len(), 22);
        export_roi(&geo);
        let mut by_frame = BTreeMap::<usize, BTreeMap<usize, Vec<Draw>>>::new();
        for row in read_rows("stream.csv") {
            let [sn, arm, p, lo, hi, wd, offset, count, nt, order, parent, t0, t1] = row[..] else {
                panic!()
            };
            let pag = &pages[p - 1];
            assert_eq!(wd, pag.id.w as usize);
            assert!(lo < hi && hi <= geo[p - 1].i.len() && lo % 3 == 0 && hi % 3 == 0);
            assert_eq!((offset, count, nt), (lo * wd, hi - lo, (hi - lo) / 3));
            assert!(
                pag.tiles[t0].far.contains(&(lo as u32))
                    && pag.tiles[t1].far.contains(&(hi as u32 - 1))
            );
            let cmds = by_frame.entry(sn).or_default().entry(arm).or_default();
            assert_eq!(order, cmds.len());
            cmds.push(Draw {
                page: p,
                start: lo,
                end: hi,
                parent,
            });
        }
        let mut csv=csv_file("center.csv","serial,arm,draws,triangles,centers,equal_depth_writes,occupied,coverage_diff,owner_diff,tag_diff,depth_bit_diff,excluded_clipped_away");
        let mut bad=csv_file("positive-center.csv","serial,removed_f_draw0,page,lo,hi,removed_triangles,coverage_diff,owner_diff,tag_diff,depth_bit_diff");
        let fixed = [211, 325, 490, 565, 610];
        let mut order = fixed.to_vec();
        order.extend((289..=348).chain(520..=579).filter(|x| !fixed.contains(x)));
        assert_eq!(order.len(), 123);
        for sn in order {
            let (view, vp) = make_view(sn);
            let arms = by_frame.remove(&sn).unwrap();
            let base = &arms[&0];
            let pp = base
                .iter()
                .map(|d| Parent {
                    id: pages[d.page - 1].id,
                    ix: Span {
                        lo: (d.start / 3) as u32,
                        hi: (d.end / 3) as u32,
                        k: 0,
                    },
                })
                .collect::<Vec<_>>();
            reference::check(&view, &pages, &pp);
            let f = draw(&view, vp, &geo, base, false);
            check_history(sn, &f);
            let occ = f.ids.iter().filter(|o| o.key.page != 0).count();
            writeln!(
                csv,
                "{sn},F,{},{},{},{},{occ},0,0,0,0,0",
                base.len(),
                f.n,
                f.hits,
                f.ties
            )
            .unwrap();
            for (a, name) in [
                (0, "F2"),
                (1, "S1"),
                (2, "S10"),
                (3, "ST"),
                (4, "SQ"),
                (5, "W0"),
            ] {
                if (a == 4 && sn != 325) || ((a == 1 || a == 2) && !fixed.contains(&sn)) {
                    continue;
                }
                let cmd = arms.get(&a).map_or(&[][..], |v| &v[..]);
                let mut exclude = 0;
                if a == 5 {
                    let omitted: Vec<_> = base
                        .iter()
                        .copied()
                        .filter(|d| !cmd.iter().any(|e| e.parent == d.parent))
                        .collect();
                    exclude = draw(&view, vp, &geo, &omitted, true).n;
                }
                let b = draw(&view, vp, &geo, cmd, false);
                let delta = altered_owner(&f, &b);
                let [cov, id, tag, z] = delta;
                writeln!(
                    csv,
                    "{sn},{name},{},{},{},{},{},{cov},{id},{tag},{z},{exclude}",
                    cmd.len(),
                    b.n,
                    b.hits,
                    b.ties,
                    b.ids.iter().filter(|o| o.key.page != 0).count()
                )
                .unwrap();
                csv.flush().unwrap();
                assert_eq!(
                    (b.n + exclude, b.hits, b.ties),
                    (f.n, f.hits, f.ties),
                    "{sn} {name}"
                );
                assert_eq!(delta, [0; 4], "STOP {sn} {name}");
            }
            if sn == 325 {
                // Visible false rejection and an unapproved but actually off-screen exclusion.
                for k in [7, 1] {
                    let d = base[k];
                    let cmd: Vec<_> = base.iter().copied().filter(|e| e.parent != k).collect();
                    let b = draw(&view, vp, &geo, &cmd, false);
                    let [cov, id, tag, z] = altered_owner(&f, &b);
                    assert_eq!(id > 0, k == 7);
                    writeln!(
                        bad,
                        "325,{k},{},{},{},{},{cov},{id},{tag},{z}",
                        d.page,
                        d.start,
                        d.end,
                        f.n - b.n
                    )
                    .unwrap();
                }
            }
            println!(
                "serial={sn} F2 ST W0 identical, triangles={} centers={} occupied={occ}",
                f.n, f.hits
            );
        }
        csv.flush().unwrap();
        bad.flush().unwrap();
        assert!(by_frame.is_empty());
    }
}
fn main() {
    cpu::run()
}
