//! Synchronous Swift bridge. All borrowed buffers live only through the callback.
use super::*;
type Emit = extern "C" fn(*const f32, usize, *const u32, usize);
fn emit(data: &[f32], idx: &[u32], send: Emit) {
    send(data.as_ptr(), data.len(), idx.as_ptr(), idx.len())
}
fn read<'a>(ptr: *const f32, n: usize) -> Option<&'a [f32]> {
    if ptr.is_null() || n > 2000000 {
        return None;
    }
    // Swift pins exactly n initialized elements for this synchronous call.
    Some(unsafe { std::slice::from_raw_parts(ptr, n) })
}
#[no_mangle]
extern "C" fn sa_edit(
    ptr: *const f32,
    n: usize,
    points: *const f32,
    len: usize,
    mode: i32,
    density: usize,
    style: usize,
    send: Emit,
) -> bool {
    let Some(mut l) = read(ptr, n).and_then(Layer::decode) else {
        return false;
    };
    let Some(p) = read(points, len) else {
        return false;
    };
    if p.len() < 2
        || p.len() % 2 != 0
        || p.len() > 8192
        || density > 2
        || style > 2
        || p.iter().any(|v| !v.is_finite() || v.abs() > EDGE)
    {
        return false;
    }
    let poly: Vec<_> = p.chunks_exact(2).map(point).collect();
    let ok = match mode {
        1 => l.plan(&poly, density, style),
        11 => l.district(&poly, density, style, true),
        12 => l.reconnect(),
        20..=29 if p.len() >= 6 => l.sculpt(mode - 20, p),
        40..=85 => l.edit(poly[0],4,3+(mode-40) as usize),
        2..=4 => l.edit(poly[0], mode as usize, style),
        5 => {
            l.focus = poly[0];
            true
        }
        _ => false,
    };
    if !ok {
        return false;
    }
    let packet = l.encode();
    if Layer::decode(&packet).is_none() {
        return false;
    }
    emit(&packet, &[], send);
    true
}
#[no_mangle]
extern "C" fn sa_validate(ptr: *const f32, n: usize) -> bool {
    read(ptr, n).and_then(Layer::decode).is_some()
}
#[no_mangle]
extern "C" fn sa_ground(x: f32, z: f32) -> f32 {
    relief::floor(x.into(), z.into()) as f32
}

// Sample the first channel of the renderer's fixed noise table at z=0.
fn snow_cover(xz: Vec2, height: f32) -> f32 {
    if height <= 1140. { return 0.; }
    if height >= 1660. { return 1.; }
    let field = |p: Vec2| crate::vapour::noise(p.extend(0.));
    let mountain = field(xz / 815.);
    let bowl = field(xz / 173. + Vec2::new(17., -9.));
    let drift = field(xz / 39. + Vec2::new(-4., 56.));
    let offset = 100. * (3.1 * (0.58*mountain + 0.28*bowl + 0.14*drift - 0.5)).clamp(-1.,1.);
    let t = ((height - 1240. - offset) / 320.).clamp(0., 1.);
    t * t * (3. - 2. * t)
}

#[test]
fn snow_line_is_continuous_bounded_and_anchored() {
    let mut range = (1f32,0f32);
    for x in -64..64 {
        for z in -64..64 {
            let p=Vec2::new(x as f32,z as f32)*173.;
            let mid=snow_cover(p,1400.);
            range=(range.0.min(mid),range.1.max(mid));
            assert!(snow_cover(p,1300.)<=0.5 && snow_cover(p,1500.)>=0.5);
            assert_eq!((snow_cover(p,1140.),snow_cover(p,1660.)),(0.,1.));
            assert!((mid-snow_cover(p+Vec2::X,1400.)).abs()<0.02);
            let mut prev=0.;
            for y in (1140..=1660).step_by(10) {
                let now=snow_cover(p,y as f32);
                assert!((0.0..0.047).contains(&(now-prev)));
                prev=now;
            }
        }
    }
    assert!(range.0<0.15 && range.1>0.85);
}

fn grid(layer: &Layer, center: Vec2, dist: f32, send: Emit) {
    let mut pts = Vec::new();
    let mut ids = Vec::new();
    let sun = Vec3::new(-0.42, 0.81, 0.39).normalize();
    let mut post = |p: Vec2, step: f32, border: Vec2| {
        let y = layer.bed(p);
        let water = layer.surface_level(p);
        let depth = y - water;
        let mut h = y.max(water);
        if border != Vec2::ZERO {
            let size = if step == 16. { 64. } else { 128. };
            let r = p.dot(border).rem_euclid(size);
            let a = p - border * r;
            let b = a + border * size;
            h = layer.bed(a).max(layer.level(a)) * (1. - r / size)
                + layer.bed(b).max(layer.level(b)) * r / size;
        }
        let slope = layer.grade(p, step);
        let n = Vec3::new(-slope.x, 1., -slope.y).normalize();
        let c = if depth <= 0. {
            Vec3::new(0.075, 0.43, 0.48)
                .lerp(Vec3::new(0.028, 0.139, 0.245), (-depth / 46.).clamp(0., 1.))
        } else {
            let stone = Vec3::new(0.32, 0.351, 0.36);
            let green = Vec3::new(0.124, 0.26, 0.17).lerp(
                Vec3::new(0.33, 0.415, 0.223),
                (0.5 + 0.25 * (p.x / 95.).sin() + 0.25 * (p.y / 170.).cos()).clamp(0., 1.),
            );
            let land = if depth < 4.5 {
                Vec3::new(0.65, 0.535, 0.32)
            } else {
                green.lerp(stone, ((1. - n.y) * 4. + y / 1580.).clamp(0., 1.))
            };
            land.lerp(Vec3::splat(0.92), snow_cover(p, y))
                * (0.34 + n.dot(sun).max(0.) * 0.88)
        };
        pts.extend([p.x, h, p.y, c.x, c.y, c.z, 1.]);
    };
    // Nested survey grids share coarse border heights so panning reveals no cracks.
    let mut inner: Option<(Vec2, Vec2, u32)> = None;
    for (spacing, radius) in [(16, 2048), (64, 7168), (128, 49152)] {
        if (spacing == 16 && dist > 9000.) || (spacing == 64 && dist > 27000.) {
            continue;
        }
        let c = (center / 128.).round().as_ivec2() * 128;
        let lo = (c - glam::IVec2::splat(radius)).max(glam::IVec2::splat(-24576));
        let hi = (c + glam::IVec2::splat(radius)).min(glam::IVec2::splat(24576));
        let nx = ((hi.x - lo.x) / spacing + 1) as u32;
        let mut off = if let Some((_, _, k)) = inner { k } else { 0u32 };
        for z in (lo.y..=hi.y).step_by(spacing as usize) {
            for x in (lo.x..=hi.x).step_by(spacing as usize) {
                let q = Vec2::new(x as f32, z as f32);
                let edge = if spacing < 128 && (x == lo.x || x == hi.x) {
                    Vec2::Y
                } else if spacing < 128 && (z == lo.y || z == hi.y) {
                    Vec2::X
                } else {
                    Vec2::ZERO
                };
                post(q, spacing as f32, edge);
                let i = off;
                off += 1;
                if x == hi.x || z == hi.y {
                    continue;
                }
                if let Some((min, max, _)) = inner {
                    if q.cmpge(min).all() && q.cmplt(max).all() {
                        continue;
                    }
                }
                ids.extend([i, i + nx, i + 1, i + 1, i + nx, i + nx + 1]);
            }
        }
        inner = Some((lo.as_vec2(), hi.as_vec2(), off));
    }
    emit(&pts, &ids, send);
}
fn scenery() -> &'static Mesh {
    static SCENE: OnceLock<Mesh> = OnceLock::new();
    SCENE.get_or_init(world::settlements)
}
fn geometry(l:&Layer, mesh: &Mesh, center: Vec2, dist: f32, base: bool, send: Emit) {
    let mut pts = Vec::new();
    let mut ids = Vec::new();
    let mut owners=Vec::<f32>::new();
    let mut remap = vec![u32::MAX; mesh.vertices.len()];
    let sun = Vec3::new(-0.42, 0.81, 0.39).normalize();
    let shift=l.edits.values().map(|c|c.delta.length()).fold(0f32,f32::max);
    let mut visit = |range: std::ops::Range<u32>, limit: f32| {
        for tri in mesh.indices[range.start as usize..range.end as usize].chunks_exact(3) {
            let [a, b, c] = [0, 1, 2].map(|k| Vec3::from_array(mesh.vertices[tri[k] as usize].p));
            let v = &mesh.vertices[tri[0] as usize];
            if base
                && (v.part > 9.
                    || v.part == 7.
                    || (Vec2::new(a.x, a.z)+l.edits.get(mesh.owners.get(tri[0] as usize).unwrap_or(&0)).map_or(Vec2::ZERO,|c|Vec2::new(c.delta.x,c.delta.z))).distance_squared(center) > limit * limit)
            {
                continue;
            }
            let raw=mesh.owners.get(tri[0] as usize).copied().unwrap_or(0);
            let owner=raw%20000;let edit=if raw>=20000{None}else{l.edits.get(&owner)};
            if edit.is_some_and(|e| e.hidden()){continue}
            owners.push(owner as f32);
            let normal = (b - a).cross(c - a).normalize_or_zero();
            let normal=edit.map_or(normal,|c|c.normal(normal));
            let light = 0.46 + 0.64 * normal.dot(sun).abs();
            for &ix in tri {
                let index = &mut remap[ix as usize];
                if *index == u32::MAX {
                    let mut v = mesh.vertices[ix as usize];
                    if let Some(c)=edit{v.p=c.point(v.p.into()).to_array();c.color(&mut v.paint);}
                    *index = (pts.len() / 7) as u32;
                    let [r, g, b, k] = v.paint;
                    let tint = if k == 27. {
                        Vec3::new(0.38, 0.34, 0.28)
                    } else if (24.0..=28.0).contains(&k) {
                        Vec3::new(0.08, 0.10, 0.12)
                    } else if matches!(k.round(), 32. | 37. | 49.) {
                        Vec3::new(0.061, 0.163, 0.238) + Vec3::new(r, g, b) * 0.39
                    } else {
                        Vec3::new(r, g, b).clamp(Vec3::splat(0.013), Vec3::ONE)
                    };
                    let tint = tint * light;
                    pts.extend(v.p);
                    pts.extend([tint.x, tint.y, tint.z, 1.]);
                }
                ids.push(*index);
            }
        }
    };
    if base {
        for cell in &mesh.scenery {
            let d = Vec2::new(cell.center.x, cell.center.z).distance(center);
            let limit = if cell.reach < 3000. {
                if dist < 2000. {
                    (dist * 0.7).clamp(370., 950.)
                } else {
                    0.
                }
            } else if cell.reach < 6000. {
                if dist < 7200. {
                    (dist * 0.98).clamp(750., 2600.)
                } else {
                    0.
                }
            } else {
                (dist * 1.2).clamp(1250., 55000.)
            };
            if limit > 0. && d < limit + cell.radius + shift {
                visit(cell.far.clone(), limit);
            }
        }
    } else {
        visit(0..mesh.indices.len() as u32, f32::INFINITY);
    }
    emit(&owners,&[],send);
    emit(&pts, &ids, send);
}
#[no_mangle]
extern "C" fn sa_preview(
    ptr: *const f32,
    n: usize,
    x: f32,
    z: f32,
    d: f32,
    part: i32,
    send: Emit,
) -> bool {
    let Some(l) = read(ptr, n).and_then(Layer::decode) else {
        return false;
    };
    let center = Vec2::new(x, z);
    if !valid(center) || !d.is_finite() {
        return false;
    }
    match part {
        0 => grid(&l, center, d, send),
        1 => geometry(&l,scenery(), center, d, true, send),
        2 => {
            let mut m = Mesh::default();
            l.mesh(&mut m);
            geometry(&l,&m, center, d, false, send);
        }
        4 => {
            let h = l.bed(center);
            emit(&[h, l.level(center), l.links.len() as f32,l.lakes.len() as f32], &[], send);
        }
        6 => {
            let data:Vec<_>=models().iter().flat_map(|m|[m.w,m.d,m.h]).collect();
            emit(&data,&[],send);
        }
        5 => {
            let data:Vec<f32>=l.lots.iter().flat_map(|&(p,yaw,id)|{
                let m=&models()[id];
                let a=Vec2::from_angle(yaw).abs();
                [p.x,p.y,l.bed(p),m.h,a.x*m.w+a.y*m.d,a.y*m.w+a.x*m.d]
            }).collect();
            emit(&data,&[],send);
        }
        3 => {
            let y: Vec<_> = l
                .lots
                .iter()
                .flat_map(|&(p, _, _)| [p.x, l.bed(p), p.y])
                .collect();
            emit(&y, &[], send);
        }
        _ => return false,
    }
    true
}
