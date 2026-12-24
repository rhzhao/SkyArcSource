{
        let (cx, cz, y, rx, rz, angle) = (-6800., 4340., 738., 2870., 1690., 0.27f32);
        let (s, c) = angle.sin_cos();
        let center = Vec3::new(cx, y, cz);
        let edge = |n: u32| {
            let (sin, cos) = (n as f32 * std::f32::consts::TAU / 128.).sin_cos();
            Vec3::new(c * rx * cos + s * rz * sin, 0., c * rz * sin - s * rx * cos)
        };
            const RINGS: u32 = 80;
            const SECTORS: u32 = 256;
            let first = m.vertices.len() as u32;
            
            let vertex = |point: Vec3| Vertex {
                p: point.to_array(),
                n: Vec3::NEG_Y.to_array(),
                // Negative w encodes a fixed mountain mask. Positive w is
                // reserved for rapids. This avoids a ray per vertex per frame.
                paint: [0., 0., 0., -1.],
                part: 7.,
            };
            m.vertices.push(vertex(center));
            for ring in 1..=RINGS {
                let radius = ring as f32 / RINGS as f32;
                let row = m.vertices.len() as u32;
                for k in 0..SECTORS {
                    let e = edge(k / 2);
                    let offset = if k % 2 == 0 { e } else { e.lerp(edge(k / 2 + 1), 0.5) };
                    m.vertices.push(vertex(center + radius * offset));
                    let a = row + k;
                    let b = row + (k + 1) % SECTORS;
                    if ring == 1 {
                        m.indices.extend([first, a, b]);
                    } else {
                        m.indices.extend([a - SECTORS, a, b, a - SECTORS, b, b - SECTORS]);
                    }
                }
            }
}
