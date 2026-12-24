struct Pack<'a>(BufReader<ZlibDecoder<&'a [u8]>>);
impl<'a> Pack<'a> {
    fn open(b: &'a [u8]) -> Self {
        Self(BufReader::with_capacity(65536, ZlibDecoder::new(b)))
    }
    fn next<T: Pod>(&mut self) -> T {
        let mut v = T::zeroed();
        self.0.read_exact(bytemuck::bytes_of_mut(&mut v)).unwrap();
        v
    }
    fn append<T: Pod>(&mut self, dst: &mut Vec<T>) {
        let n = self.next::<u32>() as usize;
        let start = dst.len();
        dst.resize(start + n, T::zeroed());
        self.0
            .read_exact(bytemuck::cast_slice_mut(&mut dst[start..]))
            .unwrap();
    }
    fn slab<T: Pod>(&mut self) -> Vec<T> {
        let mut v = vec![];
        self.append(&mut v);
        v
    }
    fn done(&mut self) -> bool {
        self.0.fill_buf().unwrap().is_empty()
    }
}
fn flush(batch: &mut Mesh, emit: &mut dyn FnMut(Mesh)) {
    if batch.indices.is_empty() {
        return;
    }
    let mut page = std::mem::take(batch);
    page.cluster(0);
    page.casters = 0..page.indices.len() as u32;
    emit(page);
}

fn append_city(
    scene: &mut Mesh,
    instance: bool,
    bytes: &[u8],
    mut emit: Option<&mut dyn FnMut(Mesh)>,
) {
    let mut city = Pack::open(bytes);
    assert_eq!(&city.next::<[u8; 8]>(), b"KOVIK005");
    let [faces, nv, ni] = city.next::<[u32; 3]>();
    let mut batch = Mesh::default();
    let mut counts = (0, 0);
    #[cfg(test)]
    let clay = std::env::var_os("ATLAS_CLAY").is_some();
    for _ in 0..faces {
        let m = if let Some(push) = emit.as_deref_mut() {
            if batch.vertices.len() >= 1_000_000 {
                flush(&mut batch, push);
            }
            &mut batch
        } else {
            &mut *scene
        };
        let [n, detail, k, r, g, b] = city.next::<[u8; 6]>();
        let mut q = [[0f32; 3]; 4];
        let points = &mut q[..n as usize];
        city.0.read_exact(bytemuck::cast_slice_mut(points)).unwrap();
        assert!((3..=4).contains(&n) && detail <= 3);
        counts.0 += u32::from(n);
        counts.1 += (u32::from(n) - 2) * 3;
        let ribbon = (24..=27).contains(&k);
        #[cfg(test)]
        let (k, r, g, b) = if clay && !ribbon {
            (0, 184, 184, 184)
        } else {
            (k, r, g, b)
        };
        let [s, t, w] = if ribbon {
            city.next::<[f32; 3]>()
        } else {
            [0.; 3]
        };
        let [r, g, b] = [r, g, b].map(|c| (c as f32 / 255.).powi(2));
        let part = [3.5, 3.51, 3.52, 3.53][detail as usize];
        let i = m.vertices.len() as u32;
        // Window courses use a world-space tangent. Pixel derivatives of
        // the view-relative position jitter too much on distant façades.
        let mut normal = [0.6, -0.8, 0.];
        if (54..=60).contains(&k) {
            let a = Vec3::from(points[0]);
            let ab = Vec3::from(points[1]) - a;
            let ac = Vec3::from(points[2]) - a;
            if let Some(unit) = ab.cross(ac).try_normalize() {
                normal = unit.to_array();
            }
        }
        for (j, &p) in points.iter().enumerate() {
            let paint = if ribbon {
                [[s, s, t, t][j], [-0.5, 0.5, 0.5, -0.5][j] * w, w, k as f32]
            } else {
                [r, g, b, k as f32]
            };
            m.vertices.push(Vertex {
                p,
                n: normal,
                paint,
                part,
            });
        }
        m.indices.extend([i, i + 1, i + 2]);
        if n == 4 {
            m.indices.extend([i, i + 2, i + 3]);
        }
    }
    assert_eq!(counts, (nv, ni));
    if let Some(push) = emit {
        flush(&mut batch, push);
    }
}
