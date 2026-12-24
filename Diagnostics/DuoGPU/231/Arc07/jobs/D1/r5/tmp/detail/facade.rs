#[allow(private_interfaces)]
mod cpu {
    include!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/r3/scan.rs");
    fn crc<T: bytemuck::Pod>(slice: &[T]) -> u32 {
        let mut c = flate2::Crc::new();
        c.update(bytemuck::cast_slice(slice));
        c.sum()
    }
    pub fn run() {
        let mut ff = frames();
        let mut log = csv_file(
            "view_check.csv",
            "serial,px,py,pz,eye_x,eye_y,eye_z,vp_f32_hex,q_f32_hex",
        );
        let mut geo = csv_file("geo.csv", "page,vertices,v31,vcrc,icrc,indices,bytes");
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

                    let mut labels=Vec::with_capacity(m.indices.len()/3);
                    assert!(m.indices.len()%3==0 && m.indices.len()/3<=(1<<19));
                    for tri in m.indices.chunks_exact(3) {
                        let id=enc[tri[0]as usize].normal_material[3];
                        assert!((0..127).contains(&id));
                        assert!(tri.iter().all(|&i|enc[i as usize].normal_material[3]==id));
                        labels.push(id as u8);
                    }
                    let dst=File::create_new(format!("tags-{pg}.z")).unwrap();
                    let mut z=flate2::write::ZlibEncoder::new(BufWriter::new(dst),flate2::Compression::fast());
                    z.write_all(&labels).unwrap();z.finish().unwrap().flush().unwrap();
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
        let mut count = csv_file("count.csv", "serial,drawn,sampled_centers,cover_events");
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
