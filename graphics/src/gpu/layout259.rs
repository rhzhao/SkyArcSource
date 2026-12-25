//! D04 lab9, Mac Dev only and off by default. City pages with another
//! numbering of their vertices: equal ones are stored once, so that the GPU can
//! reuse them. Triangles, their order, their corners and all 24 bytes of each
//! corner stay as they are, which is checked for every corner. See `pack.rs`.
//!
//! SKY259_D04L       weld   equal vertices become one
//!                   near   only those used shortly before
//!                   order  control: other numbers, no vertex less
//!                   split  control: no vertex shared, much more memory
//!                   fault  tests only: a few corners are wrong, must be seen
//! SKY259_D04L_PLAN  layout.plan of the offline tool: only its pages, with its
//!                   arm. Without it every page is laid out by SKY259_D04L
//! SKY259_D04L_MB    most memory to lay out one page, 8 to 1024, normally 256
//! SKY259_D04L_MORE  most memory all pages may need on top, 0 to 1024 MB,
//!                   normally 0. Only `split` and `near` ever need any
//!
//! Stays off as soon as a switch of D01, D04, D04C or D04S is set: those hold
//! numbers of the shipping vertices.
#[allow(dead_code)]
mod pack;
use super::Mesh;
use crate::world::survey::{FacadeVertex, FACADE_STRIDE};
use pack::{cost, digest_page, lay, prove, read_plan, Arm, Layout, Recipe, V};
use std::sync::{Mutex, OnceLock};

const _: () = assert!(FACADE_STRIDE as usize == std::mem::size_of::<V>());
/// Switches of trials that keep their own indices of the vertices.
const OTHERS: [&str; 9] = [
    "SKY259_D01",
    "SKY259_D01_MIRROR",
    "SKY259_D01P",
    "SKY259_D01P_MIRROR",
    "SKY259_D01X",
    "SKY259_D01X_MIRROR",
    "SKY259_D04",
    "SKY259_D04C",
    "SKY259_D04S",
];
const OTHER_MIRROR: &str = "SKY259_D04S_MIRROR";

struct Setup {
    arm: Arm,
    fault: bool,
    plan: Option<Vec<Recipe>>,
    limit: u64,
    /// Bytes on the GPU that may still be added, over all pages.
    more: Mutex<u64>,
}
/// None is off. An error names the reason to stay off.
fn read(get: impl Fn(&str) -> Option<String>, file: impl Fn(&str) -> Result<String, String>) -> Result<Option<Setup>, String> {
    let Some(value) = get("SKY259_D04L") else { return Ok(None) };
    let fault = cfg!(test) && value == "fault";
    let arm = if fault { Some(Arm::Weld) } else { Arm::parse(&value) };
    let arm = arm.ok_or_else(|| format!("SKY259_D04L={value} is unknown"))?;
    if let Some(other) = OTHERS.iter().chain([&OTHER_MIRROR]).find(|o| get(o).is_some()) {
        return Err(format!("{other} is set as well"));
    }
    let megabytes = |name: &str, normal: u64, least: u64| match get(name) {
        None => Ok(normal * 1_000_000),
        Some(v) => match v.parse::<u64>() {
            Ok(n) if (least..=1024).contains(&n) => Ok(n * 1_000_000),
            _ => Err(format!("{name}={v} is not within {least} to 1024")),
        },
    };
    let plan = get("SKY259_D04L_PLAN").map(|p| file(&p).and_then(|t| read_plan(&t)).map_err(|e| format!("{p}: {e}")));
    Ok(Some(Setup {
        arm,
        fault,
        plan: plan.transpose()?,
        limit: megabytes("SKY259_D04L_MB", 256, 8)?,
        more: Mutex::new(megabytes("SKY259_D04L_MORE", 0, 0)?),
    }))
}
fn setup() -> Option<&'static Setup> {
    static SETUP: OnceLock<Option<Setup>> = OnceLock::new();
    SETUP
        .get_or_init(|| {
            if !cfg!(all(target_os = "macos", not(feature = "survey143"))) {
                return None;
            }
            let get = |name: &str| std::env::var_os(name).map(|v| v.to_string_lossy().into_owned());
            read(get, |p| std::fs::read_to_string(p).map_err(|e| e.to_string())).unwrap_or_else(|why| {
                eprintln!("D04L stays off: {why}");
                None
            })
        })
        .as_ref()
}

/// Call after the last change of the order of the indices and before anything
/// keeps a number of a vertex. The mesh is as before unless all went well.
pub(super) fn apply(m: &mut Mesh, facade: bool) {
    let Some(setup) = setup().filter(|_| facade) else { return };
    let start = std::time::Instant::now();
    let triangles = m.indices.len() / 3;
    match arrange(m, setup) {
        Ok((before, after)) => eprintln!(
            "D04L page of {triangles} triangles: {before} -> {after} vertices, {:.1} -> {:.1} MB, {:.0} ms",
            before as f64 * 24e-6,
            after as f64 * 24e-6,
            start.elapsed().as_secs_f64() * 1e3
        ),
        Err(why) => eprintln!("D04L page of {triangles} triangles stays as shipped: {why}"),
    }
}
fn arrange(m: &mut Mesh, setup: &Setup) -> Result<(usize, usize), String> {
    let (vertices, corners) = (m.vertices.len(), m.indices.len());
    // The packed copy and the new list of vertices come on top of `cost`.
    let copies = |n: usize| (n * std::mem::size_of::<V>()) as u64;
    let room = |arm: Arm| cost(vertices, corners, arm) + copies(vertices);
    if room(setup.arm) > setup.limit {
        return Err(format!("needs {:.0} MB to be laid out", room(setup.arm) as f64 * 1e-6));
    }
    let packed: Vec<V> = m.vertices.iter().map(|v| bytemuck::cast(FacadeVertex::encode(v))).collect();
    let recipe = match &setup.plan {
        None => None,
        Some(list) => {
            let page = digest_page(&packed, &m.indices);
            Some(*list.iter().find(|r| r.page == page).ok_or("not in the plan")?)
        }
    };
    let arm = recipe.map_or(setup.arm, |r| r.arm);
    let mut new = lay(&packed, &m.indices, arm, setup.limit.saturating_sub(copies(vertices)))?;
    if let Some(r) = recipe {
        let made: Vec<V> = new.source.iter().map(|&s| packed[s as usize]).collect();
        if made.len() != r.vertices as usize || digest_page(&made, &new.index) != r.result {
            return Err("the plan announced something else".into());
        }
    }
    prove(&packed, &m.indices, &new)?;
    if setup.fault {
        spoil(&mut new);
    }
    let after = new.source.len();
    let more = copies(after).saturating_sub(copies(vertices));
    let mut left = setup.more.lock().unwrap_or_else(|e| e.into_inner());
    if more > *left {
        return Err(format!("{:.0} MB more on the GPU are not allowed", more as f64 * 1e-6));
    }
    *left -= more;
    m.vertices = new.source.iter().map(|&s| m.vertices[s as usize]).collect();
    m.indices = new.index;
    Ok((vertices, after))
}
/// One corner in every 5000th triangle goes to the vertex 100 places on.
fn spoil(l: &mut Layout) {
    let n = l.source.len() as u32;
    for i in l.index.iter_mut().step_by(15_000) {
        *i = (*i + 100) % n;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::world::Vertex;

    fn page() -> Mesh {
        let mut m = Mesh::default();
        for k in 0..600u32 {
            let i = m.vertices.len() as u32;
            // Quads of a strip, so that two corners agree with the one before.
            for (x, y) in [(0, 0.), (0, 1.), (1, 1.), (1, 0.)] {
                m.vertices.push(Vertex {
                    p: [(k + x) as f32, y, 0.],
                    n: [0.6, -0.8, 0.],
                    paint: [0.5, 0.25, 0.125, 38.],
                    part: 3.5,
                });
            }
            m.indices.extend([i, i + 1, i + 2, i, i + 2, i + 3]);
        }
        m
    }
    fn setup(arm: Arm, limit: u64, more: u64) -> Setup {
        Setup { arm, fault: false, plan: None, limit, more: Mutex::new(more) }
    }
    fn corners(m: &Mesh) -> Vec<V> {
        m.indices.iter().map(|&i| bytemuck::cast(FacadeVertex::encode(&m.vertices[i as usize]))).collect()
    }
    /// The renderer reads these only.
    fn same(a: &Mesh, b: &Mesh) -> bool {
        a.vertices.len() == b.vertices.len() && a.indices == b.indices && corners(a) == corners(b)
    }

    #[test]
    fn pages_keep_every_corner() {
        for (arm, left) in [(Arm::Weld, 1202), (Arm::Near, 1202), (Arm::Order, 2400), (Arm::Split, 3600)] {
            let mut m = page();
            assert_eq!(arrange(&mut m, &setup(arm, 1 << 30, 1 << 30)), Ok((2400, left)), "{arm:?}");
            assert_eq!(corners(&m), corners(&page()));
            assert!(FacadeVertex::supports(&m) || m.scenery.is_empty());
        }
    }
    #[test]
    fn pages_that_fail_stay_as_shipped() {
        let need = cost(2400, 3600, Arm::Weld) + 2400 * 24;
        let mut m = page();
        assert!(arrange(&mut m, &setup(Arm::Weld, need - 1, 0)).is_err());
        assert!(same(&m, &page()), "too little memory");
        assert!(arrange(&mut m, &setup(Arm::Split, 1 << 30, 1200 * 24 - 1)).is_err());
        assert!(same(&m, &page()), "too much on the GPU");
        // A plan for another page, and one that announces another result.
        let packed: Vec<V> = m.vertices.iter().map(|v| bytemuck::cast(FacadeVertex::encode(v))).collect();
        let l = lay(&packed, &m.indices, Arm::Weld, u64::MAX).unwrap();
        let made: Vec<V> = l.source.iter().map(|&s| packed[s as usize]).collect();
        let good = Recipe { page: digest_page(&packed, &m.indices), arm: Arm::Weld, vertices: 1202, result: digest_page(&made, &l.index) };
        for bad in [Recipe { page: 1, ..good }, Recipe { vertices: 1201, ..good }, Recipe { result: 0, ..good }, Recipe { arm: Arm::Order, ..good }] {
            assert!(arrange(&mut m, &Setup { plan: Some(vec![bad]), ..setup(Arm::Weld, 1 << 30, 0) }).is_err());
            assert!(same(&m, &page()), "{bad:?}");
        }
        assert_eq!(arrange(&mut m, &Setup { plan: Some(vec![good]), ..setup(Arm::Order, 1 << 30, 0) }), Ok((2400, 1202)));
        // Memory for all pages together.
        let shared = setup(Arm::Split, 1 << 30, 1200 * 24);
        assert!(arrange(&mut page(), &shared).is_ok() && arrange(&mut page(), &shared).is_err());
    }
    #[test]
    fn the_fault_is_one() {
        let mut m = page();
        arrange(&mut m, &Setup { fault: true, ..setup(Arm::Weld, 1 << 30, 0) }).unwrap();
        assert_ne!(corners(&m), corners(&page()));
    }
    #[test]
    fn switches() {
        let ask = |list: &[(&str, &str)]| {
            read(
                |n| list.iter().find(|(k, _)| *k == n).map(|(_, v)| v.to_string()),
                |p| if p == "good" { Ok("SKYLAYOUT1 0\n".into()) } else { Err("missing".into()) },
            )
        };
        assert!(ask(&[]).unwrap().is_none());
        assert!(ask(&[("SKY259_D04S", "1")]).unwrap().is_none());
        let s = ask(&[("SKY259_D04L", "near"), ("SKY259_D04L_MB", "8"), ("SKY259_D04L_PLAN", "good")]).unwrap().unwrap();
        assert_eq!((s.arm, s.limit, s.plan), (Arm::Near, 8_000_000, Some(vec![])));
        for (k, v) in [("SKY259_D04L_MB", "7"), ("SKY259_D04L_MORE", "1025"), ("SKY259_D04L_PLAN", "bad")] {
            assert!(ask(&[("SKY259_D04L", "weld"), (k, v)]).is_err(), "{k}");
        }
        assert!(ask(&[("SKY259_D04L", "1")]).is_err());
        for k in OTHERS.iter().chain([&OTHER_MIRROR]) {
            assert!(ask(&[("SKY259_D04L", "weld"), (*k, "1")]).is_err(), "{k}");
        }
    }
    /// The shader must not learn which vertex it is given.
    #[test]
    fn shader_reads_the_24_bytes_and_nothing_else() {
        let text = include_str!("../../shaders/facade.wgsl");
        assert!(!text.contains("@builtin(vertex_index)") && !text.contains("@builtin(instance_index)"));
        assert!(text.contains("@location(0) p:vec3f, @location(1) normal_material:vec4i,\n @location(2) u:f32, @location(3) vw:vec2i,"));
        assert!(text.contains("@vertex fn facade_vs(a:Facade)->Surface{") && text.contains("@vertex fn facade_depth_vs(a:Facade)->"));
        // The one flat value is the same for the whole page.
        let common = include_str!("../../shaders/common.wgsl");
        assert_eq!(common.matches("@interpolate(flat)").count(), 1);
        assert!(common.contains("@location(4) @interpolate(flat) part:f32"));
    }
    /// The page as the crate makes it, against the offline reader.
    #[test]
    #[ignore = "decodes the city, needs SKY259_D04L_PLAN"]
    fn the_plan_fits_the_pages_of_the_crate() {
        let path = std::env::var("SKY259_D04L_PLAN").unwrap();
        let plan = read_plan(&std::fs::read_to_string(path).unwrap()).unwrap();
        assert!(!plan.is_empty(), "no page gains. A result, not a fault");
        let mut left = plan.clone();
        crate::world::kovik::districts(&mut Mesh::default(), |mut m| {
            if !FacadeVertex::supports(&m) {
                return;
            }
            let before = corners(&m);
            let one = Setup { plan: Some(plan.clone()), ..setup(Arm::Weld, 1 << 30, 1 << 40) };
            let packed: Vec<V> = m.vertices.iter().map(|v| bytemuck::cast(FacadeVertex::encode(v))).collect();
            let page = digest_page(&packed, &m.indices);
            match arrange(&mut m, &one) {
                Ok((a, b)) => {
                    println!("{page:016x} {a} -> {b}");
                    left.retain(|r| r.page != page);
                }
                Err(why) => assert_eq!(why, "not in the plan"),
            }
            assert!(corners(&m) == before, "{page:016x}");
        });
        assert!(left.is_empty(), "pages of the plan that the crate does not have: {left:?}");
    }
}
