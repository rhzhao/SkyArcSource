// CPU-only registration against pre-existing readback coordinates.
// The second depth includes other facade primitives, never other scene passes.
#[allow(private_interfaces)]
mod cpu {
    include!("../project.rs");
    struct Context {
        f: Render,
        runner: Vec<f32>,
        edge: Vec<f32>,
        count: Vec<u16>,
        snap_z: Vec<f32>,
        snap_id: Vec<Owner>,
        sums: [u64; 2],
    }
    impl Context {
        fn new(sn: usize) -> Self {
            Self {
                f: Render::new(sn),
                runner: vec![0.; W * H],
                edge: vec![-1.; W * H],
                count: vec![0; W * H],
                snap_z: vec![0.; W * H],
                snap_id: vec![Owner::default(); W * H],
                sums: [0; 2],
            }
        }
        fn tri(&mut self, mut a: DVec3, mut b: DVec3, c: DVec3, o: Owner, clipped: bool) {
            let snap = |p: DVec3| {
                DVec3::new(
                    (p.x * 256.).round_ties_even() / 256.,
                    (p.y * 256.).round_ties_even() / 256.,
                    p.z,
                )
            };
            raster(
                snap(a),
                snap(b),
                snap(c),
                o,
                &mut self.snap_z,
                &mut self.snap_id,
            );
            let mut d = det(a, b, c);
            if d == 0. {
                return;
            }
            if d < 0. {
                std::mem::swap(&mut a, &mut b);
                d = -d;
            }
            let lo = a.min(b).min(c);
            let hi = a.max(b).max(c);
            let x0 = (lo.x - 0.5).ceil().max(0.) as usize;
            let x1 = ((hi.x - 0.5).floor() + 1.).min(W as f64) as usize;
            let y0 = (lo.y - 0.5).ceil().max(0.) as usize;
            let y1 = ((hi.y - 0.5).floor() + 1.).min(H as f64) as usize;
            if x0 >= x1 || y0 >= y1 {
                return;
            }
            let l = |a: DVec3, b: DVec3| (a - b).truncate().length();
            let (ab, bc, ca) = (l(a, b), l(b, c), l(c, a));
            for y in y0..y1 {
                for x in x0..x1 {
                    let p = DVec3::new(x as f64 + 0.5, y as f64 + 0.5, 0.);
                    let (u, v, w) = (det(b, c, p), det(c, a, p), det(a, b, p));
                    if !accepts(u, top_left(b, c))
                        || !accepts(v, top_left(c, a))
                        || !accepts(w, top_left(a, b))
                    {
                        continue;
                    }
                    let z = ((u * a.z + v * b.z + w * c.z) / d) as f32;
                    let j = y * W + x;
                    self.count[j] = self.count[j].checked_add(1).unwrap();
                    self.sums[0] += 1;
                    let win = self.f.depth[j];
                    if z >= win {
                        self.sums[1] += (z == win) as u64;
                        self.runner[j] = win;
                        self.f.depth[j] = z;
                        self.f.owners[j] = o;
                        self.edge[j] = if clipped {
                            -1.
                        } else {
                            (u / bc).min(v / ca).min(w / ab) as f32
                        };
                    } else {
                        self.runner[j] = self.runner[j].max(z);
                    }
                }
            }
        }
        fn page(&mut self, p: usize, m: &Mesh) {
            for (k, (page, start, end)) in self.f.draws.clone().into_iter().enumerate() {
                if p != page {
                    continue;
                }
                for i in (start..end).step_by(3) {
                    let a = [m.indices[i], m.indices[i + 1], m.indices[i + 2]]
                        .map(|j| m.vertices[j as usize]);
                    let s = clip(a.map(|v| {
                        (self.f.vp * (Vec3::from(v.p) - self.f.view.p).extend(1.)).as_dvec4()
                    }));
                    if s.kind < 2 {
                        continue;
                    }
                    let o = Owner {
                        key: Key {
                            page: p as u8,
                            draw: (k + 1) as u8,
                            tile: 0,
                            mat: a[0].paint[3] as i8,
                            kind: s.kind,
                        },
                        first: i as u32,
                    };
                    for j in 2..s.len {
                        self.tri(s.v[0], s.v[j - 1], s.v[j], o, s.or != 0)
                    }
                }
            }
        }
        fn write(&self) {
            let sn = self.f.serial;
            let mut stream = flate2::write::ZlibEncoder::new(
                BufWriter::new(File::create_new(format!("context-{sn}.z")).unwrap()),
                flate2::Compression::fast(),
            );
            let mut line = [0u8; 32];
            for j in 0..W * H {
                let (a, b) = (self.f.owners[j], self.snap_id[j]);
                line[..4].copy_from_slice(&[a.key.page, a.key.kind, a.key.mat as u8, a.key.draw]);
                line[4..8].copy_from_slice(&a.first.to_le_bytes());
                line[8..12].copy_from_slice(&self.f.depth[j].to_le_bytes());
                line[12..16].copy_from_slice(&self.runner[j].to_le_bytes());
                line[16..20].copy_from_slice(&self.edge[j].to_le_bytes());
                line[20..24].copy_from_slice(&b.first.to_le_bytes());
                line[24] = b.key.page;
                line[25] = b.key.mat as u8;
                line[26..28].copy_from_slice(&self.count[j].to_le_bytes());
                line[28..32].copy_from_slice(&self.snap_z[j].to_le_bytes());
                stream.write_all(&line).unwrap();
            }
            stream.finish().unwrap().flush().unwrap();
            println!("{sn},{},{}", self.sums[0], self.sums[1]);
        }
    }
    pub fn run() {
        let dir = std::env::current_dir().unwrap();
        assert_eq!(
            dir.parent().unwrap().to_str().unwrap(),
            "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/r2"
        );
        let mut frames = [211, 325, 490, 565, 610].map(Context::new);
        let mut page = 0;
        for pack in PACKS {
            let bytes = std::fs::read(pack).unwrap();
            append_city(
                &mut Mesh::default(),
                true,
                &bytes,
                Some(&mut |m| {
                    page += 1;
                    for f in frames.iter_mut() {
                        f.page(page, &m);
                    }
                }),
            );
        }
        assert_eq!(page, 22);
        for f in &frames {
            f.write();
        }
    }
}
fn main() {
    cpu::run()
}
