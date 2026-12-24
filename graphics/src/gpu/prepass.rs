//! Experiment, off unless `SKYARC_DEV_MSAA_PREPASS` is set and the main target
//! has more than one sample. The opaque survey, city and streamed ground write
//! their depth first, inside the same "coast" pass, with an empty fragment
//! entry. The unchanged material draws then only shade samples that survive
//! the full depth test. No geometry, order, sample, light or distance changes.
//!
//! Arms: `inv` only marks the position `@invariant` (the picture reference for
//! the other two), `land` adds the terrain depth, `all` adds terrain and city.

use super::*;
use std::borrow::Cow;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) enum Mode {
    Off,
    Invariant,
    Land,
    All,
}

impl Mode {
    fn parse(value: Option<&str>, samples: u32) -> Self {
        let mode = match value {
            None | Some("" | "off") => Self::Off,
            Some("inv") => Self::Invariant,
            Some("land") => Self::Land,
            Some("all") => Self::All,
            Some(other) => panic!("SKYARC_DEV_MSAA_PREPASS: unknown arm {other:?}"),
        };
        if samples > 1 { mode } else { Self::Off }
    }
    pub(super) fn pick(samples: u32) -> Self {
        let value = std::env::var("SKYARC_DEV_MSAA_PREPASS").ok();
        let mode = Self::parse(value.as_deref(), samples);
        if value.is_some() {
            eprintln!("msaa prepass={mode:?} samples={samples}");
        }
        mode
    }
}

const POSITION: &str = "struct Surface{\n @builtin(position) clip:vec4f";
const INVARIANT: &str = "struct Surface{\n @invariant @builtin(position) clip:vec4f";
/// Each entry repeats the position expression of its material entry.
const ENTRIES: &str = "
struct PrepassDepth{@invariant @builtin(position) clip:vec4f}
@vertex fn ridge_prepass_vs(input:Survey)->PrepassDepth{
 let v=unpack_survey(input);
 let p=v.p-g.origin.xyz;
 return PrepassDepth(g.vp*vec4f(p,1.));
}
@vertex fn land_prepass_vs(v:MeshIn)->PrepassDepth{
 let p=v.p-g.origin.xyz;
 return PrepassDepth(g.vp*vec4f(p,1.));
}
@vertex fn settlement_prepass_vs(input:Survey)->PrepassDepth{
 return PrepassDepth(place(unpack_survey(input)).clip);
}
@vertex fn facade_prepass_vs(a:Facade)->PrepassDepth{
 let packed=Survey(a.p,vec4i(a.normal_material.xyz,127),a.u,a.vw,f32(a.normal_material.w));
 return PrepassDepth(place(unpack_survey(packed)).clip);
}
@fragment fn prepass_fs(){}
";

pub(super) fn source(scene: Cow<'static, str>, mode: Mode) -> Cow<'static, str> {
    if mode == Mode::Off {
        return scene;
    }
    assert_eq!(scene.matches(POSITION).count(), 1, "prepass: struct Surface changed");
    (scene.replacen(POSITION, INVARIANT, 1) + ENTRIES).into()
}

pub(super) struct Prepass {
    ridge: w::RenderPipeline,
    near: w::RenderPipeline,
    /// Survey pages, then facade pages. Same order as `Renderer::city`.
    city: Option<[w::RenderPipeline; 2]>,
}

impl Prepass {
    pub(super) fn new<'a>(
        mode: Mode,
        packed: &'a [w::VertexBufferLayout<'a>],
        survey: &'a [w::VertexBufferLayout<'a>],
        facade: &'a [w::VertexBufferLayout<'a>],
        pipe: impl Fn(&str, &str, &'a [w::VertexBufferLayout<'a>], bool) -> w::RenderPipeline,
    ) -> Option<Self> {
        if !matches!(mode, Mode::Land | Mode::All) {
            return None;
        }
        Some(Self {
            ridge: pipe("ridge_prepass_vs", "prepass_fs", survey, false),
            near: pipe("land_prepass_vs", "prepass_fs", packed, false),
            city: (mode == Mode::All).then(|| {
                [
                    pipe("settlement_prepass_vs", "prepass_fs", survey, false),
                    pipe("facade_prepass_vs", "prepass_fs", facade, false),
                ]
            }),
        })
    }

    /// The predicates must be the ones of the material draws of this frame.
    /// A tile that is drawn here but not there would leave a hole.
    pub(super) fn draw(
        &self,
        p: &mut w::RenderPass,
        places: &[Geometry],
        land: &Geometry,
        active: &std::collections::HashMap<usize, Geometry>,
        page_visible: impl Fn(&Tile) -> bool,
        visible: impl Fn(&Tile) -> bool,
        fine: impl Fn(&Tile) -> bool,
    ) {
        if let Some(city) = &self.city {
            for page in places {
                p.set_pipeline(&city[page.facade as usize]);
                page.bind(p);
                runs(&page.scenery, |t| page_visible(t), |ix| p.draw_indexed(ix, 0, 0..1));
            }
        }
        let streamed = |t: &Tile| if fine(t) { active.get(&t.id) } else { None };
        p.set_pipeline(&self.ridge);
        land.bind(p);
        runs(&land.scenery, |t| visible(t), |ix| p.draw_indexed(ix, 0, 0..1));
        runs(
            &land.tiles,
            |t| visible(t) && streamed(t).is_none(),
            |ix| p.draw_indexed(ix, 0, 0..1),
        );
        p.set_pipeline(&self.near);
        for m in land.tiles.iter().filter(|t| visible(t)).filter_map(streamed) {
            m.draw(p, 0..m.cut);
        }
    }
}

#[test]
fn msaa_prepass_is_off_by_default_and_at_one_sample() {
    for arm in [None, Some("off"), Some("")] {
        assert_eq!(Mode::parse(arm, 4), Mode::Off);
    }
    for (arm, mode) in [("inv", Mode::Invariant), ("land", Mode::Land), ("all", Mode::All)] {
        assert_eq!(Mode::parse(Some(arm), 1), Mode::Off);
        assert_eq!(Mode::parse(Some(arm), 4), mode);
    }
    assert_eq!(source(scene_source(), Mode::Off), scene_source());
}

#[test]
fn msaa_prepass_shaders_are_valid_and_share_the_position() {
    let scene = scene_source();
    // The material entries still use the expressions repeated in ENTRIES.
    for (name, body) in [
        ("ridge_vs(input:Survey)", ["let v=unpack_survey(input);", "let p=v.p-g.origin.xyz;", "Surface(g.vp*vec4f(p,1.),"]),
        ("land_vs(v:MeshIn)", ["", "let p=v.p-g.origin.xyz;", "Surface(g.vp*vec4f(p,1.),"]),
        ("settlement_vs(input:Survey)", ["", "", "return place(unpack_survey(input));"]),
        ("facade_vs(a:Facade)", ["", "let packed=Survey(a.p,vec4i(a.normal_material.xyz,127),a.u,a.vw,f32(a.normal_material.w));", "return place(unpack_survey(packed));"]),
    ] {
        let start = scene.find(&format!("@vertex fn {name}")).unwrap();
        let text = &scene[start..start + scene[start..].find("\n}").unwrap_or(400).min(700)];
        assert!(body.iter().all(|b| text.contains(b)), "{name}");
    }
    let main = source(scene, Mode::All);
    for src in [main.to_string(), pages::source(&main)] {
        let module = naga::front::wgsl::parse_str(&src).unwrap();
        naga::valid::Validator::new(
            naga::valid::ValidationFlags::all(),
            naga::valid::Capabilities::empty(),
        )
        .validate(&module)
        .unwrap();
    }
}
