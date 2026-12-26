//! Seven legacy Web assets with the Blender fishing and passenger fleet.
//! Blade positions stay local to the hub. The shader advances them in simulation time.
mod marina;
use crate::world::{Mesh, Vertex};
use glam::{Quat, Vec3};
#[cfg(test)]
pub(crate) use marina::survey;
pub fn populate(m: &mut Mesh) {
    let bytes = include_bytes!("../assets/harbour.mesh");
    let mut data = bytes.as_slice();
    let mut take = |n| {
        let (a, b) = data.split_at(n);
        data = b;
        a
    };
    let mut kit = Vec::new();
    for _ in 0..7 {
        let nv = u32::from_le_bytes(take(4).try_into().unwrap());
        let ni = u32::from_le_bytes(take(4).try_into().unwrap());
        let v: Vec<Vertex> = take(nv as usize * 44)
            .chunks_exact(44)
            .map(bytemuck::pod_read_unaligned)
            .collect();
        let i: Vec<u32> = take(ni as usize * 4)
            .chunks_exact(4)
            .map(|a| u32::from_le_bytes(a.try_into().unwrap()))
            .collect();
        kit.push((v, i));
    }
    let mut add = |id: usize, offset: Vec3, angle: f32, kind: f32| {
        let start = m.indices.len();
        let q = Quat::from_rotation_y(angle);
        let base = m.vertices.len() as u32;
        let (v, i) = &kit[id];
        m.vertices.extend(v.iter().map(|a| {
            let p = q * Vec3::from_array(a.p) + if id == 1 { Vec3::ZERO } else { offset };
            let n = q * Vec3::from_array(a.n);
            let mut paint = a.paint;
            for channel in &mut paint[..3] {
                *channel = channel.powf(1.68);
            }
            Vertex {
                p: p.to_array(),
                n: n.to_array(),
                part: kind,
                paint,
            }
        }));
        m.indices.extend(i.iter().map(|j| base + j));
        m.sector(
            start,
            (id == 1).then_some(offset + Vec3::Y * 128.),
            if id == 1 { 9. } else { 4. },
        );
        if id >= 4 {
            crate::world::vessels::register(m, start);
        }
    };
    for (park, (x, z, n, k, dx, dz)) in [
        (-855, 8490, 3, 4, -448, -475),
        (1820, 9360, 3, 3, 421, 453),
        (-2690, 5280, 2, 3, 457, 480),
    ]
    .into_iter()
    .enumerate()
    {
        for i in 0..n {
            for j in 0..k {
                let u = x + i * dx + j * 31;
                let v = z + j * dz - i * 79;
                if sky_world::ground(u as f64, v as f64) > -18. {
                    continue;
                }
                add(0, Vec3::new(u as f32, 0., v as f32), 0.486, 5.);
                add(
                    1,
                    Vec3::new(u as f32, 0., v as f32),
                    0.,
                    10. + (park * 16 + i as usize * 4 + j as usize) as f32,
                );
            }
        }
    }
    for (id, sites) in [
        (
            2,
            [
                (-160, 8498),
                (-284, 7930),
                (-297, 7380),
                (-309, 6730),
                (-284, 6090),
                (-178, 5320),
                (-280, 4610),
            ],
        ),
        (
            3,
            [
                (70, 8522),
                (94, 7910),
                (105, 7370),
                (193, 6703),
                (226, 6077),
                (215, 5316),
                (254, 4610),
            ],
        ),
    ] {
        for (x, z) in sites {
            add(id, Vec3::new(x as f32, 0., z as f32), 0., 6.);
        }
    }
    for (id, x, z, a) in [
        (4, -410, 7620, 0.57),
        (4, 450, 5780, 1.31),
        (4, 648, 8700, -1.32),
        (4, -139, 2711, 0.89),
        (5, -815, 5160, 1.1),
        (5, -944, 9623, 1.33),
        (6, -328, 6850, 1.74),
        (6, 717, 2531, 1.88),
    ] {
        if sky_world::ground(x as f64, z as f64) < -5. {
            add(id, Vec3::new(x as f32, 0., z as f32), a, 5.);
        }
    }
    marina::place(m);
}
