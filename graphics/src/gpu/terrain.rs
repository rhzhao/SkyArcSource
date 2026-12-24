//! Switches for the terrain material experiment (Realtime239, group E).
//! Shipping builds compile the constants written in scene.wgsl. The desktop
//! test harness can pick any combination in one binary, so timing runs can
//! alternate without a rebuild: SKYARC_TERRAIN=0 none, 1 band, 2 demand, 3 both.
use std::borrow::Cow;

pub(super) fn variant(source: Cow<'static, str>) -> Cow<'static, str> {
    #[cfg(test)]
    if let Ok(mode) = std::env::var("SKYARC_TERRAIN") {
        let mode = mode.parse::<u8>().expect("SKYARC_TERRAIN must be 0..=3");
        return switched(&source, mode).into();
    }
    source
}

#[cfg(test)]
fn switched(source: &str, mode: u8) -> String {
    assert!(mode < 4, "SKYARC_TERRAIN must be 0..=3");
    let mut out = source.to_owned();
    for (bit, name) in [(1, "TERRAIN_BAND"), (2, "TERRAIN_DEMAND")] {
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

    #[test]
    fn every_terrain_switch_compiles() {
        let source = super::super::scene_source();
        for mode in 0..4 {
            let text = switched(&source, mode);
            let module = naga::front::wgsl::parse_str(&text)
                .unwrap_or_else(|e| panic!("mode {mode}: {}", e.emit_to_string(&text)));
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
    }

    /// The early return and the blend must keep the same start distance, and
    /// the shared canopy term is valid only past the local canopy pass.
    #[test]
    fn band_edges_agree() {
        let source = super::super::scene_source();
        assert_eq!(source.matches("smoothstep(3290.,5180.,dist)").count(), 1);
        assert!(source.contains("if TERRAIN_BAND && dist<=3290. {return foreground;}"));
        assert!(source.contains("if TERRAIN_BAND && dist>=CROWN_END {share.open=open;}"));
        assert!(source.contains("const CROWN_END:f32=1240.;"));
        let weight = |d: f32| {
            let t = ((d - 3290.) / (5180. - 3290.)).clamp(0f32, 1.);
            t * t * (3. - 2. * t)
        };
        assert_eq!(weight(3290.), 0.);
        assert_eq!(weight(2170.), 0.);
        assert!(weight(3290.001) >= 0. && weight(3291.) > 0.);
        // Terrain exists in both materials right up to the tile swap.
        assert_eq!(weight(5180.), 1.);
    }
}
