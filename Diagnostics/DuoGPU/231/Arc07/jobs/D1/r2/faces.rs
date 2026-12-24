// CPU structural evidence only. No shader attribution from geometric registration.
#[allow(private_interfaces)]
mod cpu {
    include!("../project.rs");
    pub fn run() {
        assert_eq!(
            std::env::current_dir()
                .unwrap()
                .parent()
                .unwrap()
                .to_str()
                .unwrap(),
            "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/r2"
        );
        let req = std::fs::read_to_string("face-keys.csv").unwrap();
        let want: Vec<[usize; 3]> = req
            .lines()
            .skip(1)
            .map(|s| {
                s.split(',')
                    .map(|n| n.parse().unwrap())
                    .collect::<Vec<_>>()
                    .try_into()
                    .unwrap()
            })
            .collect();
        let mut got = 0;
        let mut out = csv_file(
            "face-inputs.csv",
            "serial,page,first,face_first,tag,tile0,i0,i1,i2,corner,index,x,y,z,sx,sy,depth,clip_w",
        );
        let mut page = 0;
        for pack in PACKS {
            let bytes = std::fs::read(pack).unwrap();
            append_city(
                &mut Mesh::default(),
                true,
                &bytes,
                Some(&mut |m| {
                    page += 1;
                    for &[sn, p, first] in &want {
                        if page != p {
                            continue;
                        }
                        let (view, vp) = make_view(sn);
                        let tile = m
                            .scenery
                            .iter()
                            .find(|t| t.far.contains(&(first as u32)))
                            .unwrap()
                            .id;
                        let ix = &m.indices;
                        let [i, j, k] = [ix[first], ix[first + 1], ix[first + 2]];
                        let f = if j == i + 2 { first - 3 } else { first };
                        assert_eq!(ix[f..f + 3], [i, i + 1, i + 2]);
                        let n = if ix.get(f + 3..f + 6) == Some(&[i, i + 2, i + 3]) {
                            4
                        } else {
                            3
                        };
                        let tag = m.vertices[i as usize].paint[3];
                        for c in 0..n {
                            let idx = i + c;
                            let a = &m.vertices[idx as usize];
                            assert_eq!(a.paint[3], tag);
                            let [x, y, z] = a.p;
                            let q = vp * (Vec3::from(a.p) - view.p).extend(1.);
                            assert!(q.w >= q.z);
                            let v = screen(q.as_dvec4());
                            writeln!(out,"{sn},{p},{first},{f},{tag},{tile},{i},{j},{k},{c},{idx},{x},{y},{z},{},{},{},{}",v.x,v.y,v.z,q.w).unwrap();
                        }
                        got += 1;
                    }
                }),
            );
            if got == want.len() {
                break;
            }
        }
        assert_eq!(got, want.len());
        out.flush().unwrap();
    }
}
fn main() {
    cpu::run()
}
