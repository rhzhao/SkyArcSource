//! Timing harness only (Realtime239 devfacade). One Renderer and one set of
//! buffers and bind groups, several sets of city colour pipelines.
//! real239::CHOICE picks the set for every city draw:
//!   8  the untouched scene module      9  the same pipelines again (noise)
//!   0  the Dev candidate, exactly the pipelines Renderer::build() makes
//!   1  split function, pages without the fixed part
//!   2  fixed part on pages, facade branch left in place
//!   7  negative control: common materials misrouted, must change the picture
//! Written and removed by jobs/devfacade/apply.py --trial.
#[cfg(not(test))]
compile_error!("town_trial is a timing harness, use jobs/devfacade/apply.py without --trial");

use super::*;

pub(super) struct Slot(Vec<(u32, [CityPipelines; 2])>);
impl std::ops::Deref for Slot {
    type Target = [CityPipelines; 2];
    fn deref(&self) -> &Self::Target {
        // Other tests build a Renderer without LAB_ARMS. They get the candidate.
        if self.0.len() == 1 {
            return &self.0[0].1;
        }
        let arm = match real239::CHOICE.get() {
            9 => 8,
            arm => arm,
        };
        let found = self.0.iter().find(|(a, _)| *a == arm);
        &found.unwrap_or_else(|| panic!("city arm {arm} was not built")).1
    }
}

const PAGES: &str = "\n@fragment fn page_fs(";
/// Complete module of an arm, and whether pages use their own entry.
fn text(arm: u32) -> (String, bool) {
    let scene = scene_source().into_owned();
    let town = town::source(&scene);
    match arm {
        8 => (scene, false),
        1 => (town, false),
        2 => {
            let pages = &town[town.find(PAGES).unwrap()..];
            (scene + pages, true)
        }
        7 => {
            let gate = "    if material>=32. {\n";
            assert_eq!(town.matches(gate).count(), 1);
            (town.replacen(gate, "    if material>=60. {\n", 1), true)
        }
        _ => panic!("unknown city arm {arm}"),
    }
}

type Make<'a> = &'a (dyn Fn(&w::ShaderModule, &str, &str, &[w::VertexBufferLayout], bool, u32) -> w::RenderPipeline
         + Sync);

pub(super) fn extend(
    d: &w::Device,
    samples: u32,
    make: Make<'_>,
    [survey, facade]: [&[w::VertexBufferLayout]; 2],
    candidate: [CityPipelines; 2],
) -> Slot {
    let started = std::time::Instant::now();
    let depth = [candidate[0].depth.clone(), candidate[1].depth.clone()];
    let mut arms = vec![(0, candidate)];
    let wanted = std::env::var("LAB_ARMS").unwrap_or_default();
    for arm in wanted.split(',').filter(|a| !a.is_empty()).map(|a| a.trim().parse::<u32>().expect("LAB_ARMS")) {
        let arm = if arm == 9 { 8 } else { arm };
        if arms.iter().any(|(a, _)| *a == arm) {
            continue;
        }
        let (source, fixed) = text(arm);
        let module = &d.create_shader_module(w::ShaderModuleDescriptor {
            label: Some("City arm"),
            source: w::ShaderSource::Wgsl(source.into()),
        });
        // Same rule as Renderer::build(): one-sample mirrors reuse the main PSO.
        let set = |vs: &str, layout: &[w::VertexBufferLayout], depth: &w::RenderPipeline| {
            let [plain, clipped] = town::entries(if fixed { vs } else { "settlement_vs" });
            let main = make(module, vs, plain, layout, false, samples);
            CityPipelines {
                mirror: MirrorPipelines {
                    opaque: if samples == 1 { main.clone() } else { make(module, vs, plain, layout, false, 1) },
                    clipped: make(module, vs, clipped, layout, false, 1),
                },
                depth: depth.clone(),
                main,
            }
        };
        let pair = std::thread::scope(|scope| {
            let mixed = scope.spawn(|| set("settlement_vs", survey, &depth[0]));
            let page = set("facade_vs", facade, &depth[1]);
            [mixed.join().unwrap(), page]
        });
        arms.push((arm, pair));
    }
    if arms.len() > 1 {
        let ids: Vec<u32> = arms.iter().map(|(a, _)| *a).collect();
        eprintln!("city arms {ids:?} (0=candidate, 8/9=base) in {:.2}s", started.elapsed().as_secs_f64());
    }
    Slot(arms)
}

#[test]
fn every_city_arm_is_a_different_valid_shader() {
    let texts = [8, 1, 2, 7].map(|arm| text(arm).0);
    for (i, text) in texts.iter().enumerate() {
        assert!(!texts[..i].contains(text));
        let module = naga::front::wgsl::parse_str(text).unwrap_or_else(|e| panic!("{}", e.emit_to_string(text)));
        naga::valid::Validator::new(naga::valid::ValidationFlags::all(), naga::valid::Capabilities::empty())
            .validate(&module)
            .unwrap_or_else(|e| panic!("{}", e.emit_to_string(text)));
    }
}
