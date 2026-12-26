//! Main-view ownership of authored occupied district windows. Subsets of the
//! original geometry are copied once, only in a compatible flight Renderer.
use super::{array, w, FacadeVertex, Mesh, Tile};
use glam::Vec3;
use std::borrow::Cow;

mod ownership {
    include!("a3t_owner.rs");
}
use ownership::Mask;
pub(crate) use ownership::Tracker;
const OUTER: f32 = 4000.;
const FULL: f32 = 3200.;
const REACH: f32 = 2500.;
const RAMP: f32 = 96.;
const DELAY: f32 = 72.;
const MAX_VERTICES: usize = 1 << 19;

#[derive(Clone, Copy, Debug, PartialEq)]
enum Mode {
    Extend,
    Rise,
    Depth,
}
impl Mode {
    #[allow(dead_code)]
    fn parse(v: &str) -> Option<Self> {
        match v {
            "extend" => Some(Self::Extend),
            "rise" => Some(Self::Rise),
            "depth" => Some(Self::Depth),
            _ => None,
        }
    }
    fn extent(self) -> f32 {
        RAMP + if self == Self::Depth { DELAY } else { 0. }
    }
}

// Generate only the prefix that computes lighting for a retained glass pane.
// The original scene and its day-page HEAD are left verbatim.
fn composed(src:&str,mode:Mode) -> Option<String> {
    Some(src.to_owned()+&extra(src,mode)?)
}
fn extra(src: &str, mode: Mode) -> Option<String> {
    const VS: &str = "@vertex fn facade_vs(a:Facade)->Surface{";
    const LS: &str = "fn landscape(s:Surface)->vec4f{";
    const END: &str = "let light=select((.9+.1*shade)*sun_visibility(p),1.,nosun);";
    const GLASS: &str =
        "fn facade_glass(p:vec3f,n:vec3f,tint:vec3f,light:f32,fp:f32,framed:bool)->vec3f{";
    const OCC: &str = "let occupied=smoothstep(.103,.131,tint.r)*sq(1.-g.sun.w);";
    const RET: &str = "return glass+vec3f(.63,.34,.14)*occupied*(1.-fresnel);";
    const EXIT: &str =
        "return tonemap(fog(facade_glass(p,n,c,light*vis,footprint,material==37.),s.p));";
    if src.contains("a3t_gain")
        || ![VS, LS, END, GLASS, OCC, RET, EXIT]
            .into_iter()
            .all(|a| src.matches(a).count() == 1)
    {
        return None;
    }
    let vs_body = src.split_once(VS)?.1.split_once("\n}")?.0;
    let (pack, _) = vs_body.split_once("return place(unpack_survey(packed));")?;
    let mut common = String::new();
    if src.contains("a3t_owner") || src.contains("a3t_mask") || src.contains("a3t_far") {
        return None;
    }
    common.push_str(&format!(
        r#"
@group(2) @binding(1) var<storage, read> a3t_mask:array<u32>;
@vertex fn a3t_owner_vs(a:Facade,@builtin(vertex_index) i:u32)->Surface{{
{pack}
    var s=place(unpack_survey(packed));
    if a.normal_material.w==37 && a.u>.103 {{
        let word=i>>5u;
        let first=a3t_mask[0];
        if word>=first && word-first<arrayLength(&a3t_mask)-1u {{
            if (a3t_mask[1u+word-first] & (1u << (i&31u)))!=0u {{
                s.clip=vec4f(0.,0.,-1.,1.);
            }}
        }}
    }}
    return s;
}}
"#
    ));
    if mode == Mode::Extend {
        common.push_str(
            r#"
@fragment fn a3t_far_fs(s:Surface)->@location(0) vec4f{
    let original=landscape(s);
    let cover=1.-smoothstep(3200.,4000.,length(s.p-g.eye.xyz));
    return vec4f(original.rgb,cover);
}
"#,
        );
        return Some(common);
    }
    // Equal replay is confined to the non-pooled main view. Do not change
    // Surface, facade_vs, shadow or mirror entry points. Clone the validated
    // output layout and require invariant clip coordinates on both producers.
    const SURFACE:&str="struct Surface{\n @builtin(position) clip:vec4f,@location(0) p:vec3f,@location(1) n:vec3f,\n @location(2) paint:vec4f,@location(3) local:vec3f,@location(4) @interpolate(flat) part:f32, @location(5) occlusion:vec2f\n}";
    if src.matches(SURFACE).count()!=1 || src.contains("A3tStable") || src.contains("a3t_stable") {return None;}
    common.push_str(&SURFACE.replace("struct Surface","struct A3tStable").replace("@builtin(position)","@invariant @builtin(position)"));
    common.push_str(&format!(r#"
fn a3t_stable(s:Surface)->A3tStable{{
    return A3tStable(s.clip,s.p,s.n,s.paint,s.local,s.part,s.occlusion);
}}
@vertex fn a3t_stable_vs(a:Facade)->A3tStable{{
{pack}
    var s=place(unpack_survey(packed));
    return a3t_stable(s);
}}
"#));
    let glass = src.split_once(GLASS)?.1.split_once(RET)?.0;

    let glass = glass.split_once("if framed {")?.0;
    let lighting = src.split_once(LS)?.1.split_once(END)?.0;
    let phase = if mode == Mode::Depth {
        // At a fixed eye the near side of the original sphere is first.
        // A continuous distance offset needs no room or screen quantisation.
        "clamp((dist-s.occlusion.y)*.5,0.,72.)"
    } else {
        "0."
    };
    let energy=if mode==Mode::Depth {
        // A low, continuous early contribution avoids completely black rows
        // on a tangential pass. The delayed component still spreads the onset.
        "mix(smoothstep(0.,96.,s.occlusion.x),smoothstep(delay,delay+96.,s.occlusion.x),.65)"
    } else {
        "smoothstep(delay,delay+96.,s.occlusion.x)"
    };
    let shader = format!(
        r#"
@vertex fn a3t_gain_vs(a:Facade,@location(4) parent:vec4f)->A3tStable{{
{pack}
    var s=place(unpack_survey(packed));
    let radius=parent.w;
    let nearest=length(parent.xyz-g.origin.xyz-g.eye.xyz)-radius;
    s.occlusion=vec2f(2500.-nearest,nearest);
    return a3t_stable(s);
}}
fn a3t_gain_glass(p:vec3f,n:vec3f,tint:vec3f,light:f32,fp:f32,gain:f32)->vec3f{{
{glass}
    {OCC}
    return glass+vec3f(.63,.34,.14)*(occupied*gain)*(1.-fresnel);
}}
@fragment fn a3t_gain_fs(s:Surface)->@location(0) vec4f{{
{lighting}
    {END}
    let delay={phase};
    let gain={energy};
    let direct=a3t_gain_glass(p,n,c,light*vis,footprint,gain);
    return vec4f(tonemap(fog(direct,s.p)).rgb,1.);
}}
"#
    );
    Some(common + &shader)
}
fn compatible(get: impl Fn(&str) -> Option<String>) -> bool {
    let on = |key| {
        !matches!(
            get(key).as_deref(),
            None | Some("" | "0" | "off" | "false" | "base")
        )
    };
    if get("SKY261_A3T").as_deref().and_then(Mode::parse).is_none() {
        return false;
    }
    if on("SKY261_A3") && get("SKY261_A3").as_deref() != Some("analytic") {
        return false;
    }
    ![
        "SKY261_A",
        "SKY261_A1",
        "SKY261_A5",
        "SKY261_A6",
        "SKY261_A6R2",
        "SKY261_F",
        "SKY261_A6R3",
        "SKY261_C1_IO",
        "SKY261_C2",
        "SKY261_D2",
        "SKY261_C",
        "SKY261_C_SURVEY",
        "SKY261_C4",
        "SKY261_C4_IO",
        "SKY261_C5",
        "SKY261_C6",
        "SKY261_C6_B6",
        "SKY261_C6_PAGE",
        "SKY261_C6_KEY",
        "ATLAS_CLAY",
    ]
    .into_iter()
    .any(on)
}

fn selected() -> Option<Mode> {
    if !compatible(|k| std::env::var_os(k).map(|v| v.to_string_lossy().into_owned())) {
        return None;
    }
    Mode::parse(&std::env::var("SKY261_A3T").ok()?)
}
fn logging() -> bool {
    cfg!(all(test, target_os = "macos")) && std::env::var("SKY261_A3T_LOG").as_deref() == Ok("1")
}

pub(super) struct Plan {
    pages: usize,
    masks: Vec<Mask>,
    mode: Mode,
    v: Vec<FacadeVertex>,
    spans: Vec<Tile>,
}
impl Plan {
    pub(super) fn start(flight: bool) -> Option<Self> {
        if !cfg!(all(target_os = "macos", not(feature = "survey143"))) || !flight {
            return None;
        }
        selected().map(Self::new)
    }
    fn new(mode: Mode) -> Self {
        Self {
            pages: 0,
            masks: Vec::new(),
            mode,
            v: Vec::new(),
            spans: Vec::new(),
        }
    }
    // Read the immutable source once at publication. Never retain a page address,
    // an index into the live geometry, a frame counter, or a previous activation.
    pub(super) fn take(plan: &mut Option<Self>, m: &Mesh) {
        if plan.as_mut().is_some_and(|p| p.add(m).is_none()) {
            *plan = None;
        }
    }
    fn add(&mut self, m: &Mesh) -> Option<()> {
        if !FacadeVertex::supports(m) {
            return None;
        }
        self.pages += 1;
        let mut end = 0;
        for t in &m.scenery {
            let r = t.far.clone();
            if r.start < end
                || r.end < r.start
                || r.end as usize > m.indices.len()
                || r.start % 3 != 0
                || r.end % 3 != 0
            {
                return None;
            }
            end = r.end;
            if t.reach != REACH {
                continue;
            }
            let begin = self.v.len();
            for ids in m.indices[r.start as usize..r.end as usize].chunks_exact(3) {
                let a = m.vertices.get(ids[0] as usize)?;
                if a.part != 3.5 || a.paint[3] != 37. || a.paint[0] <= 0.103 {
                    continue;
                }
                let points = [
                    a,
                    m.vertices.get(ids[1] as usize)?,
                    m.vertices.get(ids[2] as usize)?,
                ];
                if !points
                    .iter()
                    .all(|v| v.part == 3.5 && v.paint[3] == 37. && v.paint[0] > 0.103)
                {
                    continue;
                }
                // The marker below is consumed only by the dedicated k=37 replay.
                // Reuse the source sphere, never extrapolate invalid bounds.
                if !t.center.is_finite()
                    || !t.radius.is_finite()
                    || t.radius <= 0.
                    || self.v.len() + 3 > MAX_VERTICES
                {
                    return None;
                }
                for v in points {
                    let d = Vec3::from(v.p).distance(t.center);
                    if !d.is_finite()
                        || d > t.radius
                        || (self.mode == Mode::Extend && REACH + t.radius + d + 1. > FULL)
                        || !v.paint.iter().chain(v.n.iter()).all(|f| f.is_finite())
                    {
                        return None;
                    }
                    self.v.push(FacadeVertex::encode(v));
                }
            }
            if begin != self.v.len() {
                self.spans.push(Tile {
                    center: t.center,
                    radius: t.radius,
                    reach: t.reach,
                    id: t.id,
                    far: begin as u32..self.v.len() as u32,
                });
            }
        }
        Some(())
    }
    pub(super) fn shader<'a>(
        plan: Option<Self>,
        scene: Cow<'a, str>,
        limits: &w::Limits,
        tracker: Option<&Tracker>,
    ) -> (Option<Self>, Cow<'a, str>) {
        let Some(mut p) = plan.filter(|p| {
            p.pages == 22
                && !p.spans.is_empty()
                && std::mem::size_of_val(&p.v[..]) as u64 <= limits.max_buffer_size
                && p.spans.len() as u64 * 16 <= limits.max_buffer_size
        }) else {
            return (None, scene);
        };
        if limits.max_bind_groups >= 3 && limits.max_storage_buffers_per_shader_stage >= 4 {
            p.masks = tracker
                .and_then(|t| {
                    t.publish(
                        p.pages,
                        p.v.len() / 3,
                        limits
                            .max_buffer_size
                            .min(limits.max_storage_buffer_binding_size as u64),
                    )
                })
                .unwrap_or_default();
        }
        let Some(shader) = composed(&scene, p.mode) else {
            return (None, scene);
        };
        (Some(p), Cow::Owned(shader))
    }
    pub(super) fn space(
        &self,
        d: &w::Device,
        base: &w::BindGroupLayout,
        sh: &w::BindGroupLayout,
    ) -> Option<Space> {
        if self.masks.is_empty() {
            return None;
        }
        let group = d.create_bind_group_layout(&w::BindGroupLayoutDescriptor {
            label: Some("A3T vertex ownership"),
            entries: &[w::BindGroupLayoutEntry {
                binding: 1,
                visibility: w::ShaderStages::VERTEX,
                ty: w::BindingType::Buffer {
                    ty: w::BufferBindingType::Storage { read_only: true },
                    has_dynamic_offset: false,
                    min_binding_size: None,
                },
                count: None,
            }],
        });
        let pipeline = d.create_pipeline_layout(&w::PipelineLayoutDescriptor {
            label: Some("A3T main districts"),
            bind_group_layouts: &[base, sh, &group],
            push_constant_ranges: &[],
        });
        Some(Space { group, pipeline })
    }
    pub(super) fn upload(
        self,
        d: &w::Device,
        space: Option<&Space>,
        facade: &[w::VertexBufferLayout],
        plain: &str,
        pipe: impl Fn(&str, &str, &[w::VertexBufferLayout], bool) -> w::RenderPipeline,
    ) -> Overlay {
        let mut groups = Vec::new();
        let district = space.map(|s| {
            for mask in &self.masks {
                let words = array(
                    d,
                    "A3T ownership words",
                    &mask.bits,
                    w::BufferUsages::STORAGE,
                );
                let group = d.create_bind_group(&w::BindGroupDescriptor {
                    label: Some("A3T resident owner"),
                    layout: &s.group,
                    entries: &[w::BindGroupEntry {
                        binding: 1,
                        resource: words.as_entire_binding(),
                    }],
                });
                groups.push((mask.owner, group));
            }
            pipe("a3t_owner_vs", plain, facade, false)
        });
        if logging() {
            eprintln!(
                "[A3T] {:?} pages={} source_tri={} masks={} words={} pooled={}",
                self.mode,
                self.pages,
                self.v.len() / 3,
                groups.len(),
                self.masks.iter().map(|m| m.bits.len()).sum::<usize>(),
                district.is_some()
            );
        }
        let (outer, inner, parents) = if self.mode == Mode::Extend {
            (pipe("facade_vs", "a3t_far_fs", facade, true), None, None)
        } else {
            let layout = [
                facade[0].clone(),
                w::VertexBufferLayout {
                    array_stride: 16,
                    step_mode: w::VertexStepMode::Instance,
                    attributes: &w::vertex_attr_array![4=>Float32x4],
                },
            ];
            let parents: Vec<[f32; 4]> = self
                .spans
                .iter()
                .map(|t| t.center.extend(t.radius).to_array())
                .collect();
            (
                pipe("a3t_gain_vs", "a3t_gain_fs", &layout, true),
                district
                    .as_ref()
                    .map(|_| pipe("a3t_gain_vs", "a3t_gain_fs", &layout, false)),
                Some(array(
                    d,
                    "A3T parent bounds",
                    &parents,
                    w::BufferUsages::VERTEX,
                )),
            )
        };
        Overlay {
            mode: self.mode,
            v: array(d, "A3T source glazing", &self.v, w::BufferUsages::VERTEX),
            spans: self.spans,
            groups,
            district,
            stable: (self.mode!=Mode::Extend).then(||pipe("a3t_stable_vs",plain,facade,false)),
            outer,
            inner,
            parents,
        }
    }
}
pub(super) struct Space {
    group: w::BindGroupLayout,
    pub(super) pipeline: w::PipelineLayout,
}
pub(super) struct Overlay {
    mode: Mode,
    v: w::Buffer,
    spans: Vec<Tile>,
    groups: Vec<(usize, w::BindGroup)>,
    district: Option<w::RenderPipeline>,
    stable: Option<w::RenderPipeline>,
    outer: w::RenderPipeline,
    inner: Option<w::RenderPipeline>,
    parents: Option<w::Buffer>,
}
#[derive(PartialEq, Eq, Debug, Clone, Copy)]
enum Route {
    Off,
    Ordinary,
    Inside,
    Outside,
    Retained,
}
fn route(mode: Mode, pooled: bool, t: &Tile, close: impl Fn(&Tile, f32) -> bool) -> Route {
    if !close(t, 1.) {
        return if mode == Mode::Extend && close(t, (OUTER + 1.) / REACH) {
            Route::Outside
        } else {
            Route::Off
        };
    }
    if mode != Mode::Extend && !close(t, (REACH - mode.extent() - 1.) / REACH) {
        if pooled {
            Route::Inside
        } else {
            Route::Retained
        }
    } else if pooled {
        Route::Ordinary
    } else {
        Route::Off
    }
}
impl Overlay {
    pub(super) fn supported(&self, pooled: bool) -> bool {
        !pooled || self.district.is_some()
    }
    pub(super) fn district(&self, page: usize, pooled: bool, p: &mut w::RenderPass) {
        if !pooled {
            if let Some(stable)=&self.stable {p.set_pipeline(stable);}
            return;
        }
        if let (Some(pipe), Some((_, g))) = (
            &self.district,
            self.groups.iter().find(|(id, _)| *id == page),
        ) {
            p.set_pipeline(pipe);
            p.set_bind_group(2, g, &[]);
        }
    }
    pub(super) fn draw(
        &self,
        p: &mut w::RenderPass,
        pooled: bool,
        opaque: Option<&w::RenderPipeline>,
        visible: impl Fn(&Tile) -> bool,
        close: impl Fn(&Tile, f32) -> bool,
    ) {
        if !self.supported(pooled)
            || (opaque.is_some() && !pooled)
            || (opaque.is_none() && pooled && self.mode != Mode::Extend)
        {
            return;
        }
        // Consecutive opaque or far originals share the same pipeline and stream.
        // In the transition interval each instance selects its exact parent.
        let mut first = true;
        let mut submitted = 0usize;
        let mut i = 0;
        while i < self.spans.len() {
            let t = &self.spans[i];
            let kind = route(self.mode, pooled, t, &close);
            let pipe = match (kind, opaque) {
                (Route::Ordinary, Some(plain)) => plain,
                (Route::Inside, Some(_)) => self.inner.as_ref().expect("paired opaque gain"),
                (Route::Outside | Route::Retained, None) => &self.outer,
                _ => {
                    i += 1;
                    continue;
                }
            };
            if !visible(t) {
                i += 1;
                continue;
            }
            if first {
                p.set_vertex_buffer(0, self.v.slice(..));
                if let Some(parent) = &self.parents {
                    p.set_vertex_buffer(1, parent.slice(..));
                }
                first = false;
            }
            p.set_pipeline(pipe);
            let mut r = t.far.clone();
            let slot = i as u32;
            i += 1;
            let instances = if matches!(kind, Route::Inside | Route::Retained) {
                slot..slot + 1
            } else {
                while let Some(t) = self.spans.get(i) {
                    if r.end != t.far.start
                        || route(self.mode, pooled, t, &close) != kind
                        || !visible(t)
                    {
                        break;
                    }
                    r.end = t.far.end;
                    i += 1;
                }
                0..1
            };
            submitted += r.len() / 3;
            p.draw(r, instances);
        }
        if logging() {
            eprintln!(
                "[A3T] {:?} pooled={pooled} opaque={} source={submitted}",
                self.mode,
                opaque.is_some()
            );
        }
    }
}
