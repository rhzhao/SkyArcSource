{
    let (i, j) = (id % SIDE, id / SIDE);

    let x = i as f32 * 1024. - SPAN;
    let z = j as f32 * 1024. - SPAN;
    for a in 0..=64 {
        for b in 0..=64 {
            m.vertices
                .push(terrain_vertex(bake, x + b as f32 * 16., z + a as f32 * 16.));
        }
    }
    let height: Vec<_> = m.vertices.iter().map(|p| p.p[1]).collect();
    let refine = |a: usize| {
        sky_world::relief::refine(
            x + (a % 65) as f32 * 16.,
            z + (a / 65) as f32 * 16.,
            [height[a], height[a + 1], height[a + 65], height[a + 66]],
        )
    };
    let mut fans = vec![];
    for n in 0..64 {
        for k in 0..64 {
            let a = n * 65 + k;
            let h = [height[a], height[a + 1], height[a + 65], height[a + 66]];
            let max = h.into_iter().fold(f32::MIN, f32::max);

            if max < -9. {
                continue;
            }
            if refine(a) {
                let first = m.vertices.len() as u32;
                for v in 0..=8 {
                    for u in 0..=8 {
                        m.vertices.push(terrain_vertex(
                            bake,
                            x + k as f32 * 16. + u as f32 * 2.,
                            z + n as f32 * 16. + v as f32 * 2.,
                        ));
                    }
                }
                let m0 = usize::from(n == 0 || !refine(a - 65));
                let m1 = usize::from(k == 63 || !refine(a + 1));
                let m2 = usize::from(n == 63 || !refine(a + 65));
                let m3 = usize::from(k == 0 || !refine(a - 1));
                let mask = m0 + 2 * m1 + 4 * m2 + 8 * m3;
                let from = m.indices.len() as u32;
                m.indices
                    .extend(sky_world::relief::patch(mask).iter().map(|i| first + i));
                if fans.is_empty() {
                    fans.resize(64 * 64, 0..0);
                }
                fans[k + 64 * n] = from..m.indices.len() as u32;
            } else {
                let q = a as u32;
                m.indices.extend([q, q + 65, q + 1, q + 1, q + 65, q + 66]);
            }
        }
    }

    m.cut = m.indices.len() as u32;
}
