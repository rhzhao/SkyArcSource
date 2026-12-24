//! Timing and picture harness only (Realtime239 devfacade2). One Renderer, one
//! set of buffers and bind groups, several sets of city page pipelines.
//! real239::CHOICE picks the set for every city draw:
//!   8  the pipelines of the untouched Renderer::build(), created first
//!   9  the same text compiled once more, after them (compiler and order noise)
//!   2  fixed part on pages (arm 2 of jobs/devfacade)
//!   3  fixed part, position and normal keep the interpolated part
//!   7  negative control: arm 3 with a wrong position, must change the picture
//! Mixed pages, draw calls, their order and all other pipelines are the base's.
//! Written and removed by jobs/devfacade2/apply.py --trial.
#[cfg(not(test))]
compile_error!("pages_trial is a harness, use jobs/devfacade2/apply.py without --trial");

use super::*;

pub(super) struct Slot(Vec<(u32, [CityPipelines; 2])>);
impl std::ops::Deref for Slot {
    type Target = [CityPipelines; 2];
    fn deref(&self) -> &Self::Target {
        // Only other tests, which never set CHOICE, may run without LAB_ARMS.
        if self.0.len() == 1 && std::env::var_os("LAB_OUT").is_none() {
            return &self.0[0].1;
        }
        let arm = real239::CHOICE.get();
        let found = self.0.iter().find(|(a, _)| *a == arm);
        &found.unwrap_or_else(|| panic!("city arm {arm} was not built, set LAB_ARMS")).1
    }
}

/// Complete module of an arm and the entries its pages use.
fn text(arm: u32) -> (String, [&'static str; 2]) {
    let scene = scene_source();
    match arm {
        8 | 9 => (scene.into_owned(), ["land_fs", "mirror_land_fs"]),
        2 => (pages_plain::source(&scene), pages_plain::ENTRIES),
        3 => (pages::source(&scene), pages::ENTRIES),
        7 => {
            let right = pages::source(&scene);
            assert_eq!(right.matches("tagged(f,s.part)").count(), 2);
            (right.replace("tagged(f,s.part)", "tagged(f,0.)"), pages::ENTRIES)
        }
        _ => panic!("unknown city arm {arm}"),
    }
}

type Make<'a> = &'a dyn Fn(&w::ShaderModule, &str, &str, &[w::VertexBufferLayout], bool, u32) -> w::RenderPipeline;

pub(super) fn extend(
    d: &w::Device,
    samples: u32,
    make: Make<'_>,
    layout: &[w::VertexBufferLayout],
    base: [CityPipelines; 2],
) -> Slot {
    let started = std::time::Instant::now();
    let share = |c: &CityPipelines| CityPipelines {
        main: c.main.clone(),
        mirror: MirrorPipelines { opaque: c.mirror.opaque.clone(), clipped: c.mirror.clipped.clone() },
        depth: c.depth.clone(),
    };
    let (mixed, depth) = (share(&base[0]), base[1].depth.clone());
    let mut arms = vec![(8, base)];
    let wanted = std::env::var("LAB_ARMS").unwrap_or_default();
    for arm in wanted.split(',').filter(|a| !a.is_empty()).map(|a| a.trim().parse::<u32>().expect("LAB_ARMS")) {
        if arms.iter().any(|(a, _)| *a == arm) {
            continue;
        }
        let (source, [plain, clipped]) = text(arm);
        let module = d.create_shader_module(w::ShaderModuleDescriptor {
            label: Some("City arm"),
            source: w::ShaderSource::Wgsl(source.into()),
        });
        // Same rule as Renderer::build(): one-sample mirrors reuse the main PSO.
        let main = make(&module, "facade_vs", plain, layout, false, samples);
        let page = CityPipelines {
            mirror: MirrorPipelines {
                opaque: if samples == 1 { main.clone() } else { make(&module, "facade_vs", plain, layout, false, 1) },
                clipped: make(&module, "facade_vs", clipped, layout, false, 1),
            },
            depth: depth.clone(),
            main,
        };
        arms.push((arm, [share(&mixed), page]));
    }
    if arms.len() > 1 {
        let ids: Vec<u32> = arms.iter().map(|(a, _)| *a).collect();
        eprintln!("city arms {ids:?} (8=original, 9=recompiled) in {:.2}s", started.elapsed().as_secs_f64());
    }
    Slot(arms)
}

#[test]
fn every_city_arm_is_a_different_valid_shader() {
    let texts = [8, 2, 3, 7].map(|arm| text(arm).0);
    for (i, text) in texts.iter().enumerate() {
        assert!(!texts[..i].contains(text));
        let module = naga::front::wgsl::parse_str(text).unwrap_or_else(|e| panic!("{}", e.emit_to_string(text)));
        naga::valid::Validator::new(naga::valid::ValidationFlags::all(), naga::valid::Capabilities::empty())
            .validate(&module)
            .unwrap_or_else(|e| panic!("{}", e.emit_to_string(text)));
    }
}
