//! Switches for the terrain material experiment (Realtime239, group E, rev 2).
//! Builds without cfg(test) compile the constants written in scene.wgsl and
//! ignore the environment. The desktop test harness can alternate variants in
//! one binary:
//!   SKYARC_TERRAIN=base   the exact text of the unpatched shader
//!   SKYARC_TERRAIN=0..=7  1 band + 2 demand + 4 share
//! Mode 0 is NOT the baseline. It keeps the refactored function boundaries.
use std::borrow::Cow;

pub(super) fn variant(source: Cow<'static, str>) -> Cow<'static, str> {
    #[cfg(test)]
    if let Ok(mode) = std::env::var("SKYARC_TERRAIN") {
        let text = if mode == "base" {
            original(&source)
        } else {
            switched(&source, mode.parse().expect("SKYARC_TERRAIN: base or 0..=7"))
        };
        return text.into();
    }
    source
}

/// (before, after) pairs, written by apply.py from its own edit list.
#[cfg(test)]
const EDITS: &[(&str, &str)] = include!("terrain_edits.in");

#[cfg(test)]
fn original(source: &str) -> String {
    let mut out = switched(source, 7);
    for (before, after) in EDITS.iter().rev() {
        assert_eq!(out.matches(after).count(), 1, "terrain edit drift: {after}");
        out = out.replace(after, before);
    }
    assert!(!out.contains("TERRAIN_"));
    out
}

#[cfg(test)]
fn switched(source: &str, mode: u8) -> String {
    assert!(mode < 8, "SKYARC_TERRAIN: base or 0..=7");
    let mut out = source.to_owned();
    for (bit, name) in [(1, "TERRAIN_BAND"), (2, "TERRAIN_DEMAND"), (4, "TERRAIN_SHARE")] {
        let start = format!("const {name}=");
        assert_eq!(out.matches(&start).count(), 1, "missing switch {name}");
        let at = out.find(&start).unwrap() + start.len();
        let end = at + out[at..].find(';').unwrap();
        out.replace_range(at..end, if mode & bit != 0 { "true" } else { "false" });
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn check(label: &str, text: &str) {
        let module = naga::front::wgsl::parse_str(text)
            .unwrap_or_else(|e| panic!("{label}: {}", e.emit_to_string(text)));
        let info = naga::valid::Validator::new(
            naga::valid::ValidationFlags::all(),
            naga::valid::Capabilities::empty(),
        )
        .validate(&module)
        .unwrap();
        for name in ["land_fs", "ridge_fs", "mirror_ridge_fs"] {
            let entry = module.entry_points.iter().find(|e| e.name == name).unwrap();
            let options = naga::back::spv::PipelineOptions {
                shader_stage: entry.stage,
                entry_point: name.into(),
            };
            naga::back::spv::write_vec(&module, &info, &Default::default(), Some(&options))
                .unwrap();
        }
    }

    #[test]
    fn every_terrain_variant_compiles() {
        let source = super::super::scene_source();
        for mode in 0..8 {
            check(&format!("mode {mode}"), &switched(&source, mode));
        }
        let base = original(&source);
        assert!(base.contains("fn crags(p:vec3f,foot:f32)->vec3f{"));
        check("base", &base);
    }

    /// The early return, the shared terms and the blend use one start distance.
    /// landscape() takes its derivative once, before any varying branch.
    #[test]
    fn band_edges_and_derivatives_agree() {
        let source = super::super::scene_source();
        assert_eq!(source.matches("smoothstep(3290.,5180.,dist)").count(), 1);
        assert!(source.contains("if TERRAIN_BAND && dist<=3290. {return foreground;}"));
        assert!(source.contains("let blended=TERRAIN_SHARE && base && !airport && dist>3290.;"));
        assert!(source.contains("const CROWN_END:f32=1240.;"));
        let start = source.find("fn landscape(").unwrap();
        let body = &source[start..start + source[start..].find("\n}\n").unwrap()];
        assert_eq!(body.matches("fwidth(").count(), 1);
        assert!(body.find("fwidth(").unwrap() < body.find("return").unwrap());
        assert!(!body.contains("hills("));
        let weight = |d: f32| {
            let t = ((d - 3290.) / (5180. - 3290.)).clamp(0f32, 1.);
            t * t * (3. - 2. * t)
        };
        assert_eq!((weight(2170.), weight(3290.), weight(5180.)), (0., 0., 1.));
    }
}
