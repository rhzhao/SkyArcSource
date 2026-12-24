//! Timing harness only (Realtime239, group E). One Renderer, one set of
//! buffers, targets, tiles and bind groups, several terrain pipeline sets.
//! real239::CHOICE picks the set for every draw:
//!   8  the untouched shader     9  the same pipelines again (noise floor)
//!   0  derivative fix only      1  +BAND      3  +BAND+DEMAND
//!   5  +BAND+SHARE              7  +BAND+DEMAND+SHARE
//! Written and removed by jobs/terrain3/apply.py. land.py is the Dev version.
#[cfg(not(test))]
compile_error!("terrain_bank is a timing harness, land the result with jobs/terrain3/land.py");

use super::*;

pub(super) const BASE_ARM: u32 = 8;
const SCENE_FILE: &str = include_str!("../../shaders/scene.wgsl");
/// Complete scene.wgsl texts, the same bytes land.py writes for Dev.
const TEXTS: [(u32, &str); 5] = [
    (0, include_str!("terrain_arm_0.wgsl")),
    (1, include_str!("terrain_arm_1.wgsl")),
    (3, include_str!("terrain_arm_3.wgsl")),
    (5, include_str!("terrain_arm_5.wgsl")),
    (7, include_str!("terrain_arm_7.wgsl")),
];

/// The full shader for one arm. Only the scene.wgsl part differs.
pub(super) fn source(arm: u32) -> String {
    let whole = scene_source();
    if arm == BASE_ARM {
        return whole.into_owned();
    }
    let (_, text) = TEXTS.iter().find(|(a, _)| *a == arm).unwrap_or_else(|| panic!("no terrain arm {arm}"));
    assert_eq!(whole.matches(SCENE_FILE).count(), 1, "scene.wgsl is rewritten before the terrain harness");
    whole.replacen(SCENE_FILE, text, 1)
}

/// One pipeline (or group of pipelines) per arm. Existing draw code sees the
/// chosen one through Deref, so no draw call is edited.
pub(super) struct Slot<T>(Vec<(u32, T)>);

impl<T> std::ops::Deref for Slot<T> {
    type Target = T;
    fn deref(&self) -> &T {
        // Other tests build a Renderer without LAB_ARMS. They get the base.
        if self.0.len() == 1 {
            return &self.0[0].1;
        }
        let arm = match real239::CHOICE.get() {
            9 => BASE_ARM,
            arm => arm,
        };
        let found = self.0.iter().find(|(a, _)| *a == arm);
        &found.unwrap_or_else(|| panic!("terrain arm {arm} was not built")).1
    }
}

type Ground = (w::RenderPipeline, [CityPipelines; 2], w::RenderPipeline, MirrorPipelines);
type Slots = (
    Slot<w::RenderPipeline>,
    Slot<[CityPipelines; 2]>,
    Slot<w::RenderPipeline>,
    Slot<MirrorPipelines>,
);
type Make<'a> = &'a (dyn Fn(&w::ShaderModule, &str, &str, &[w::VertexBufferLayout], bool, u32) -> w::RenderPipeline
         + Sync);

/// Arms named in LAB_ARMS that need their own pipelines.
fn requested() -> Vec<u32> {
    let mut arms = Vec::new();
    if let Ok(list) = std::env::var("LAB_ARMS") {
        for arm in list.split(',').map(|a| a.trim().parse::<u32>().expect("LAB_ARMS")) {
            if arm != BASE_ARM && arm != 9 && !arms.contains(&arm) {
                arms.push(arm);
            }
        }
    }
    arms
}

/// `base` holds the pipelines the unpatched Renderer::build() made. Every
/// other arm repeats exactly those descriptors with its own shader module.
/// Depth-only pipelines have no terrain code and are shared.
pub(super) fn extend(
    d: &w::Device,
    samples: u32,
    make: Make<'_>,
    [packed, survey, facade]: [&[w::VertexBufferLayout]; 3],
    base: Ground,
) -> Slots {
    let started = std::time::Instant::now();
    let depth = [base.1[0].depth.clone(), base.1[1].depth.clone()];
    let mut land = vec![(BASE_ARM, base.0)];
    let mut city = vec![(BASE_ARM, base.1)];
    let mut ridge = vec![(BASE_ARM, base.2)];
    let mut mirror = vec![(BASE_ARM, base.3)];
    for arm in requested() {
        let shader = d.create_shader_module(w::ShaderModuleDescriptor {
            label: Some("Terrain arm"),
            source: w::ShaderSource::Wgsl(source(arm).into()),
        });
        let shader = &shader;
        // Same rule as Renderer::build(): one-sample mirrors reuse the main PSO.
        let pair = |vs: &str, fs: &str, clipped: &str, layout: &[w::VertexBufferLayout]| {
            let main = make(shader, vs, fs, layout, false, samples);
            let opaque = if samples == 1 { main.clone() } else { make(shader, vs, fs, layout, false, 1) };
            (main, MirrorPipelines { opaque, clipped: make(shader, vs, clipped, layout, false, 1) })
        };
        std::thread::scope(|scope| {
            let near = scope.spawn(|| make(shader, "land_vs", "land_fs", packed, false, samples));
            let town = scope.spawn(|| pair("settlement_vs", "land_fs", "mirror_land_fs", survey));
            let front = scope.spawn(|| pair("facade_vs", "land_fs", "mirror_land_fs", facade));
            let far = pair("ridge_vs", "ridge_fs", "mirror_ridge_fs", survey);
            let (town, front) = (town.join().unwrap(), front.join().unwrap());
            land.push((arm, near.join().unwrap()));
            city.push((arm, [
                CityPipelines { main: town.0, mirror: town.1, depth: depth[0].clone() },
                CityPipelines { main: front.0, mirror: front.1, depth: depth[1].clone() },
            ]));
            ridge.push((arm, far.0));
            mirror.push((arm, far.1));
        });
    }
    let arms: Vec<u32> = land.iter().map(|(a, _)| *a).collect();
    eprintln!("terrain arms {arms:?} (8=base, 9=base again, 0=derivative fix only) in {:.2}s", started.elapsed().as_secs_f64());
    (Slot(land), Slot(city), Slot(ridge), Slot(mirror))
}

#[path = "terrain_bank_tests.rs"]
mod tests;
