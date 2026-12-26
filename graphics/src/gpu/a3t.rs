//! Retained-source Dev experiment. Only bright glass already in opaque depth
//! may be replayed. This pass never extends a page or replaces its depth.
use super::{array, w, FacadeVertex, Mesh, Tile};
use glam::Vec3;
use std::borrow::Cow;

const REACH: f32 = 2500.;
const RAMP: f32 = 96.;
const DELAY: f32 = 72.;
const MAX_VERTICES: usize = 1 << 19;

#[derive(Clone, Copy, Debug, PartialEq)]
enum Mode {
    Rise,
    Depth,
}
impl Mode {
    fn parse(v: &str) -> Option<Self> {
        match v {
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
    let glass = src.split_once(GLASS)?.1.split_once(RET)?.0;
    let glass = glass.strip_suffix("    ").unwrap_or(glass);
    let glass = glass.split_once("if framed {")?.0;
    let lighting = src.split_once(LS)?.1.split_once(END)?.0;
    let phase = if mode == Mode::Depth {
        // At a fixed eye the near side of the original sphere is first.
        // A continuous distance offset needs no room or screen quantisation.
        "clamp((dist-s.occlusion.y)*.5,0.,72.)"
    } else {
        "0."
    };
    let shader = format!(
        r#"
@vertex fn a3t_gain_vs(a:Facade,@location(4) parent:vec4f)->Surface{{
{pack}
    var s=place(unpack_survey(packed));
    let radius=parent.w;
    let nearest=length(parent.xyz-g.origin.xyz-g.eye.xyz)-radius;
    s.occlusion=vec2f(2500.-nearest,nearest);
    return s;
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
    let gain=smoothstep(delay,delay+96.,s.occlusion.x);
    let direct=a3t_gain_glass(p,n,c,light*vis,footprint,gain);
    return vec4f(tonemap(fog(direct,s.p)).rgb,1.);
}}
"#
    );
    Some(shader)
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
    // A1 R3 WINDOW/HOUSE only changes mixed page 00. B normally replaces district
    // submissions too, so allow the explicit B_BASE=only case alone.
    if on("SKY261_B") && get("SKY261_B_BASE").as_deref() != Some("only") {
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

pub(super) struct Plan {
    mode: Mode,
    v: Vec<FacadeVertex>,
    spans: Vec<Tile>,
}
impl Plan {
    pub(super) fn start(map: bool, drone: bool) -> Option<Self> {
        let mode = Mode::parse(&std::env::var("SKY261_A3T").ok()?)?;
        (!map
            && !drone
            && compatible(|k| std::env::var_os(k).map(|v| v.to_string_lossy().into_owned())))
        .then(|| Self::new(mode))
    }
    fn new(mode: Mode) -> Self {
        Self {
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
        limit: u64,
    ) -> (Option<Self>, Cow<'a, str>) {
        let Some(plan) = plan.filter(|p| {
            !p.spans.is_empty()
                && (std::mem::size_of_val(&p.v[..]) as u64) <= limit
                && p.spans.len() as u64 * 16 <= limit
        }) else {
            return (None, scene);
        };
        let Some(shader) = extra(scene.as_ref(), plan.mode) else {
            return (None, scene);
        };
        (Some(plan), Cow::Owned(scene.into_owned() + &shader))
    }
    pub(super) fn upload(self, d: &w::Device, pipe: w::RenderPipeline) -> Overlay {
        let parents: Vec<[f32; 4]> = self
            .spans
            .iter()
            .map(|t| t.center.extend(t.radius).to_array())
            .collect();
        #[cfg(test)]
        if std::env::var("SKY261_A3T_LOG").as_deref() == Ok("1") {
            eprintln!(
                "[A3T] {:?} tiles={} triangles={} bytes={}",
                self.mode,
                self.spans.len(),
                self.v.len() / 3,
                std::mem::size_of_val(&self.v[..]) + parents.len() * 16
            );
        }
        Overlay {
            v: array(
                d,
                "Retained occupied panes",
                &self.v,
                w::BufferUsages::VERTEX,
            ),
            parents: array(d, "Pane parent bounds", &parents, w::BufferUsages::VERTEX),
            mode: self.mode,
            pipe,
            spans: self.spans,
        }
    }
}
fn runs(
    mode: Mode,
    spans: &[Tile],
    seen: impl Fn(&Tile) -> bool,
    close: impl Fn(&Tile, f32) -> bool,
    mut emit: impl FnMut(u32, std::ops::Range<u32>),
) {
    // Give the inner CPU cutoff 1m of guard beyond saturation for f32 roundoff.
    let saturated = (REACH - mode.extent() - 1.) / REACH;
    for (i, t) in spans.iter().enumerate() {
        if close(t, 1.) && !close(t, saturated) && seen(t) {
            emit(i as u32, t.far.clone());
        }
    }
}
pub(super) struct Overlay {
    v: w::Buffer,
    parents: w::Buffer,
    mode: Mode,
    pipe: w::RenderPipeline,
    spans: Vec<Tile>,
}
impl Overlay {
    pub(super) fn draw(
        &self,
        p: &mut w::RenderPass,
        seen: impl Fn(&Tile) -> bool,
        close: impl Fn(&Tile, f32) -> bool,
    ) {
        let mut bound = false;
        #[cfg(test)]
        let mut submitted = 0;
        runs(self.mode, &self.spans, seen, close, |i, r| {
            if !bound {
                p.set_pipeline(&self.pipe);
                p.set_vertex_buffer(0, self.v.slice(..));
                p.set_vertex_buffer(1, self.parents.slice(..));
                bound = true;
            }
            #[cfg(test)]
            {
                submitted += r.len() / 3;
            }
            p.draw(r, i..i + 1);
        });
        #[cfg(test)]
        if std::env::var("SKY261_A3T_LOG").as_deref() == Ok("1") {
            eprintln!("[A3T] retained extra={submitted}");
        }
    }
}
