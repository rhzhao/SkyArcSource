fn class_of(reach: f32) -> usize {
    if !reach.is_finite() {
        0
    } else if reach > 7500. {
        1
    } else if reach > 3750. {
        2
    } else {
        3
    }
}

fn corners(m: &Mesh, tri: &[u32]) -> Option<[Vertex; 3]> {
    let get = |i: u32| m.vertices.get(i as usize).copied();
    Some([get(tri[0])?, get(tri[1])?, get(tri[2])?])
}

/// Finite, non-degenerate positions.
fn solid(v: &[Vertex; 3]) -> Option<[Vec3; 3]> {
    let p = v.map(|a| Vec3::from(a.p));
    if !p.iter().all(|q| q.is_finite()) {
        return None;
    }
    let area2 = (p[1] - p[0]).cross(p[2] - p[0]).length_squared();
    (area2 > 1e-10).then_some(p)
}

/// Ridge/cliff landmarks that shade like terrain.
fn rock(part: f32) -> bool {
    part == 86. || part == 89.
}

fn rock_surface(v: &[Vertex; 3], p: [Vec3; 3]) -> [f32; 4] {
    if v[0].part == 89. {
        let [r, g, b, _] = v[0].paint;
        [r, g, b, -1.]
    } else {
        terrain_surface(v, p)
    }
}

// Octahedral 8+8 bit normal and eight material bits fit exactly into the
// integer precision of float32. Reserve zero for the elevation field.
fn encode_face(normal: Vec3, finish: f32) -> f32 {
    let v = normal / normal.abs().element_sum();
    let mut q = v.truncate();
    if v.z < 0. {
        q = glam::Vec2::new(
            (1. - v.y.abs()).copysign(v.x),
            (1. - v.x.abs()).copysign(v.y),
        );
    }
    let b = ((q + glam::Vec2::ONE) * 127.5).round().as_uvec2();
    let k = (finish.round().clamp(-1., 253.) as i32 + 2) as u32;
    (b.x | (b.y << 8) | (k << 16)) as f32
}

fn building_surface(v: &[Vertex; 3], p: [Vec3; 3]) -> Option<[f32; 4]> {
    let part = v[0].part;
    if rock(part) {
        return Some(rock_surface(v, p));
    }
    // Kovik district faces: paint = squared sRGB (linear), w = material id.
    // Cluster restores detail tags 3.51..3.53 to 3.5; accept both.
    let district = (3.495..3.535).contains(&part);
    let architecture = matches!(part, 1. | 3. | 8. | 9. | 85. | 90.);
    if !district && !architecture {
        // 0 ground, 2 trees, 4 lamps, 5–7 water/animated, 10–84/87/88
        // animated or emissive props, 91+ hidden in optics passes.
        return None;
    }
    let k = v[0].paint[3];
    if district {
        // Roads/paths (UV ribbons), water/pools, emissive lamp heads,
        // apron/plaza paving.
        let road = (23.5..28.5).contains(&k);
        let water = k == 31. || k == 51. || k == 52.;
        if road || water || k == 47. || k == 46. {
            return None;
        }
    }
    if part == 90. && k == 4. {
        return None;
    }
    let mut c = Vec3::ZERO;
    for a in v {
        c += Vec3::new(a.paint[0], a.paint[1], a.paint[2]);
    }
    let c = (c / 3.).clamp(Vec3::ZERO, Vec3::ONE);
    if !c.is_finite() {
        return None;
    }
    let face = (p[1] - p[0]).cross(p[2] - p[0]);
    Some([
        c.x,
        c.y,
        c.z,
        encode_face(face, if district { k } else { -1. }),
    ])
}

fn smoothstep(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}

/// Noise-free mean of Dev's `ridge_color` + snow + beach blend.
fn terrain_surface(v: &[Vertex; 3], p: [Vec3; 3]) -> [f32; 4] {
    let centre = (p[0] + p[1] + p[2]) / 3.;
    let mut n = v
        .iter()
        .map(|a| Vec3::from(a.n))
        .sum::<Vec3>()
        .normalize_or_zero();
    if n == Vec3::ZERO || !n.is_finite() {
        n = (p[1] - p[0]).cross(p[2] - p[0]).normalize_or_zero();
    }
    let up = n.y.abs();
    let rock = smoothstep(0.166, 0.51, 1. - up + 0.08);
    // Mean grass/forest mix; tree clumps thin out above 700–1120 m.
    let grass = Vec3::new(0.046, 0.088, 0.042) * (0.78 + 0.17 * smoothstep(700., 1120., centre.y));
    let crag = Vec3::new(0.105, 0.098, 0.088);
    let mut c = grass.lerp(crag, rock);
    // SNOW_START = 1340 m, full by SNOW_BASE 1600 m; snow holds on gentle slopes.
    let snow = smoothstep(1340., 1600., centre.y) * smoothstep(0.35, 0.75, up);
    c = c.lerp(Vec3::new(0.72, 0.75, 0.80), snow);
    c = Vec3::new(0.50, 0.376, 0.198).lerp(c, smoothstep(0.55, 5.8, centre.y));
    [c.x, c.y, c.z, 0.]
}

