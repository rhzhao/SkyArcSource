/// One real wall triangle per building side. Each city owns its own set.
/// Geometry and owner IDs are from the same pages that demolition edits.
#[derive(Default)]
pub(super) struct WallMarks(Vec<[Option<Wall>; 4]>);

#[derive(Clone, Copy)]
struct Wall {
    center: Vec3,
    normal: Vec3,
    radius: f32,
    score: f32,
}

impl WallMarks {
    /// Keep only the inscribed circle of a representative vertical triangle
    /// that remains visible at every distance. Never use the inventory box
    /// as a surface: stadiums, towers and recessed walls can be metres away.
    pub(super) fn page(&mut self, page: &Mesh, ids: &[u32]) {
        let n = buildings().last().map_or(0, |b| b.id as usize + 1);
        self.0.resize(n, [None; 4]);
        let mut registry = vec![None; n];
        for b in buildings() {
            registry[b.id as usize] = Some(b);
        }
        for tile in page.scenery.iter().filter(|tile| tile.reach.is_infinite()) {
            for i in (tile.far.start as usize..tile.far.end as usize).step_by(3) {
                let id = ids[i / 3] as usize;
                let Some(&Some(b)) = registry.get(id) else { continue };
                let vertex = |j: usize| Vec3::from(page.vertices[page.indices[i+j] as usize].p);
                let (a, q, r) = (vertex(0), vertex(1), vertex(2));
                let cross = (q-a).cross(r-a);
                let Some(mut normal) = cross.try_normalize() else { continue };
                if normal.y.abs() > 0.22 { continue; }
                let sides = Vec3::new(q.distance(r), r.distance(a), a.distance(q));
                let perimeter = sides.element_sum();
                let radius = cross.length() / perimeter;
                if radius < 0.16 { continue; }
                let center = a + ((q-a)*sides.y + (r-a)*sides.z) / perimeter;
                let delta = center - b.center;
                let x = Vec3::new(b.axis.x, 0., b.axis.y);
                let z = x.cross(Vec3::Y);
                let (basis, half, side) = if normal.dot(z).abs() > normal.dot(x).abs() {
                    (z, b.half.z, 0)
                } else {
                    (x, b.half.x, 1)
                };
                let depth = delta.dot(basis);
                if depth.abs() < 0.24 * half { continue; }
                let index = if depth < 0. { side + 2 } else { side };
                let outward = basis * depth.signum();
                if normal.dot(outward) < 0. { normal = -normal; }
                // Prefer exposed, broad faces over internal partitions and trim.
                let score = radius.min(4.) * normal.dot(outward) * (depth.abs()/half).min(1.15);
                let best = &mut self.0[id][index];
                if best.as_ref().is_none_or(|old| old.score < score) {
                    *best = Some(Wall {center, normal, radius, score});
                }
            }
        }
    }

    /// Only registered, destructible buildings with a running collapse timeline
    /// lose their original walls. All other damage needs an actual wall anchor.
    pub(super) fn rubble(&self, wards: &[Ward]) -> Mesh {
        let mut m = Mesh::default();
        for w in wards {
            if !w.collapse.is_finite() || !w.damage.is_finite() {
                continue;
            }
            let Some(building) = buildings().iter().find(|b| b.id == w.id) else {
                continue;
            };
            let start = m.indices.len();
            if w.id <= 1571 && w.collapse > 0. {
                for block in blocks(building, w.collapse, w.seed) {
                    solid(&mut m, block);
                }
            } else if w.damage > 0. {
                if let Some(wall) = self.0.get(w.id as usize).and_then(|s| s[(w.seed & 3) as usize]) {
                    scar(&mut m, wall, w);
                }
            }
            m.sector(start, None, 0.);
        }
        // A city page has scenery sectors, no terrain tiles, no transparency
        // or tree instances. Shadow, mirror and main view share every index.
        m.cut = m.indices.len() as u32;
        m.glass_start = m.vertices.len() as u32;
        m.casters = 0..m.cut;
        m
    }
}

/// Project the whole fan into the supporting triangle, with just enough
/// offset to avoid fighting the wall in the depth buffer.
fn scar(m: &mut Mesh, wall: Wall, ward: &Ward) {
    let normal = wall.normal;
    let along = Vec3::Y.cross(normal).normalize();
    let up = normal.cross(along);
    let radius = (0.72 + 4.5 * ward.damage.min(1.).sqrt()).min(0.56 * wall.radius);
    let center = wall.center + normal * 0.025;
    let point = |p: Vec3, shade: f32| Vertex {
        p: p.to_array(),
        n: normal.to_array(),
        paint: [shade, shade * 0.85, shade * 0.68, 0.],
        part: MASONRY,
    };
    let base = m.vertices.len() as u32;
    m.vertices.push(point(center, 0.006));
    for i in 0..16 {
        let (s, c) = (std::f32::consts::TAU * i as f32 / 16.).sin_cos();
        let vary = phase(ward.seed as i32, i as i32).cos();
        let offset = along * c + up * (s + 0.7 * s.max(0.).powi(2));
        let p = center + offset * radius * (0.82 + 0.17 * vary);
        m.vertices.push(point(p, 0.058 + 0.027 * vary));
        m.indices.extend([base, base + 1 + i, base + 1 + (i + 1) % 16]);
    }
}

/// Standalone entry point for geometry tests without a GPU or a City.
#[cfg(test)]
pub(super) fn rubble(wards: &[Ward]) -> Mesh {
    #[cfg(not(feature = "survey143"))]
    if wards.iter().any(|w| w.damage > 0. && (w.id > 1571 || w.collapse <= 0.)) {
        return test_walls().rubble(wards);
    }
    WallMarks::default().rubble(wards)
}

#[cfg(all(test, not(feature = "survey143")))]
fn test_walls() -> &'static WallMarks {
    static MARKS: std::sync::OnceLock<WallMarks> = std::sync::OnceLock::new();
    MARKS.get_or_init(|| {
        let mut marks = WallMarks::default();
        crate::world::kovik::battle_districts(&mut Mesh::default(), |page, ids| {
            marks.page(&page, &ids);
        });
        marks
    })
}

