//! CPU checks for the depth prepass and the terrain entries in one build. The
//! colour draw passes `GreaterEqual` against depth written by another vertex
//! entry, so both must keep the invariant position in every combination.
use super::{near, prepass, prepass::Mode, scene_source};

const MODES: [Mode; 4] = [Mode::Off, Mode::Invariant, Mode::Land, Mode::All];

fn checked(text: &str) -> naga::Module {
    let module = naga::front::wgsl::parse_str(text).unwrap();
    naga::valid::Validator::new(naga::valid::ValidationFlags::all(), naga::valid::Capabilities::empty())
        .validate(&module)
        .unwrap();
    module
}
fn invariant(module: &naga::Module, vs: &str) -> bool {
    let entry = module.entry_points.iter().find(|e| e.name == vs).unwrap();
    let out = entry.function.result.as_ref().unwrap().ty;
    let naga::TypeInner::Struct { members, .. } = &module.types[out].inner else {
        panic!("{vs}: no output struct")
    };
    members.iter().any(|m| {
        matches!(m.binding, Some(naga::Binding::BuiltIn(naga::BuiltIn::Position { invariant: true })))
    })
}

#[test]
fn joint4_keeps_every_drawn_position_invariant() {
    for mode in MODES {
        let module = checked(&prepass::source(scene_source(), mode));
        for vs in ["ridge_vs", "land_vs", "settlement_vs", "facade_vs"] {
            assert_eq!(invariant(&module, vs), mode != Mode::Off, "{mode:?} {vs}");
        }
        if mode != Mode::Off {
            for vs in ["ridge_prepass_vs", "land_prepass_vs", "settlement_prepass_vs", "facade_prepass_vs"] {
                assert!(invariant(&module, vs), "{mode:?} {vs}");
            }
        }
    }
}
#[test]
fn joint4_near_entries_do_not_depend_on_the_prepass() {
    let plain = near::source(&scene_source()).unwrap();
    let added = &plain[scene_source().len()..];
    for mode in MODES {
        let scene = prepass::source(scene_source(), mode);
        let text = near::source(&scene).unwrap();
        assert_eq!(text.strip_prefix(&*scene).unwrap(), added, "{mode:?}");
        let module = checked(&text);
        assert_eq!(invariant(&module, "land_vs"), mode != Mode::Off, "{mode:?}");
        for e in near::ENTRIES {
            assert_eq!(module.entry_points.iter().filter(|p| p.name == e).count(), 1);
        }
    }
}
#[test]
fn joint4_pipelines_share_the_vertex_module() {
    let host = include_str!("../gpu.rs");
    for once in [
        // Every pipeline, near ones included, takes its vertex entry from `shader`.
        "                        module: &shader,\n                        entry_point: Some(vs),\n",
        "source: w::ShaderSource::Wgsl(prepass::source(scene_source(), prepass_mode)),",
        "pages::source(&prepass::source(scene_source(), prepass_mode)).into(),",
        "near::module(samples, &prepass::source(scene_source(), prepass_mode))",
        "near::ENTRIES.map(|fs| pipe(\"land_vs\", fs, &packed, false))",
        // One colour draw per streamed tile, one prepass call.
        "m.draw(&mut p, 0..m.cut);",
        "prepass.draw(",
    ] {
        assert_eq!(host.matches(once).count(), 1, "{once}");
    }
}
