//! Temporary static city acceleration structure, built on the iOS load worker.
//! Store only shadow weights after tracing: only the requested sun and ambient sky.
use super::{Mesh, Vec3};

#[cfg(all(target_os = "ios", not(target_abi = "sim")))]
extern "C" {
    fn arc_bake_city(
        triangles: *const [f32; 3],
        count: u32,
        points: *const [f32; 3],
        vertices: u32,
        result: *mut [u8; 4],
        day: u32,
    ) -> i32;
}

#[cfg(any(test, all(target_os = "ios", not(target_abi = "sim"))))]
fn blockers(city: &Mesh) -> Vec<[f32; 3]> {
    let mut triangles = Vec::new();
    for ids in city.indices[city.casters.start as usize..city.casters.end as usize].chunks_exact(3)
    {
        let v = &city.vertices[ids[0] as usize];
        // Ignore water, paint, lamps, animated props and window overlays.
        if !(v.part == 1.
            || v.part == 3.
            || (v.part == 3.5
                && (v.paint[3] <= 6.
                    || matches!(v.paint[3], 14. | 23.)
                    || (43.0..=45.0).contains(&v.paint[3]))))
        {
            continue;
        }
        let [a, b, c] = [0, 1, 2].map(|i| Vec3::from(city.vertices[ids[i] as usize].p));
        if (b - a).cross(c - a).length_squared() >= 100. {
            triangles.extend([a.to_array(), b.to_array(), c.to_array()]);
        }
    }
    triangles
}

#[cfg(all(target_os = "ios", not(target_abi = "sim")))]
pub(super) fn trace(city: &Mesh, bake: super::world::lighting::Bake) -> Option<Vec<[u8; 4]>> {
    let super::world::lighting::Bake::Sun(day) = bake else { return None; };
    let shells = blockers(city);
    if shells.is_empty() || shells.len() > 3 * 550_000 {
        return None;
    }
    let points: Vec<_> = city.vertices.iter().map(|v| v.p).collect();
    let mut light = vec![[0; 4]; points.len()];
    // SAFETY: synchronous Swift function copies packed float3 inputs; result
    // has exactly one uchar4 per input point. No pointer escapes the call.
    let ok = unsafe {
        arc_bake_city(
            shells.as_ptr(),
            (shells.len() / 3) as u32,
            points.as_ptr(),
            points.len() as u32,
            light.as_mut_ptr(),
            day as u32,
        )
    };
    (ok == 1
        && (day || light.iter().any(|x| x[1] > 0))
        && light.iter().any(|x| x[2] > 0))
    .then_some(light)
}

#[test]
fn city_ray_budget() {
    let city = super::world::flight_settlements(Default::default());
    let casters = blockers(&city);
    eprintln!(
        "{} blockers and {} receivers",
        casters.len() / 3,
        city.vertices.len()
    );
    assert!((1000..=550_000).contains(&(casters.len() / 3)));
    assert!(casters.iter().flatten().all(|f| f.is_finite()));
}
