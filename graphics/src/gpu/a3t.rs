//! Diagnostic control. Taper only on the original, already visible side of the gate.
//! The mixed survey, near source draws, mirrors, casters and city rays are untouched.
use super::{array, w, FacadeVertex, Mesh, Tile};
use glam::Vec3;
use std::borrow::Cow;

const REACH: f32 = 2500.;
const FULL: f32 = 3200.;
const UNCHANGED:f32=2100.;
// Budget is a fallback guard, never a partial truncation.
const MAX_VERTICES: usize = 1 << 19;

const EXTRA: &str = r#"
@fragment fn a3t_fs(s:Surface)->@location(0) vec4f {
    // Same depth and geometry as the retained 37. At fp>=.56 the only
    // difference in the actual glass formula for 32 is the occupied term.
    var background=s;
    background.paint.w=32.;
    let unlit=landscape(background);
    let fp=length(fwidth(s.local));
    let w=smoothstep(2100.,2500.,length(s.p-g.eye.xyz))*smoothstep(.55,.56,fp);
    return vec4f(unlit.rgb,w);
}
"#;

fn compatible(get: impl Fn(&str) -> Option<String>) -> bool {
    let on = |key| {
        !matches!(
            get(key).as_deref(),
            None | Some("" | "0" | "off" | "false" | "base")
        )
    };
    if get("SKY261_A3T").as_deref() != Some("inside") {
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

#[derive(Default)]
pub(super) struct Plan {
    v: Vec<FacadeVertex>,
    spans: Vec<Tile>,
}
impl Plan {
    pub(super) fn start(map: bool, drone: bool) -> Option<Self> {
        (cfg!(test) && !map
            && !drone
            && compatible(|k| std::env::var_os(k).map(|v| v.to_string_lossy().into_owned())))
        .then(Self::default)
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
                // For any eye just on the source boundary, each point P is at
                // most reach+radius+|P-C| away. Prove the fade is fully opaque
                // there, including on both sides of a tile seam. Reject stale
                // geometry or overlarge parent spheres, never guess a new reach.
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
                        || REACH + t.radius + d + 1. > FULL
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
        let ready = plan
            .filter(|p| !p.spans.is_empty() && (std::mem::size_of_val(&p.v[..]) as u64) <= limit);
        if ready.is_none()
            || scene.contains("a3t_fs")
            || ![
                "fn landscape(s:Surface)->vec4f{",
                "return mix(glass,vec3f(.024,.036,.051),.67*mullion*(1.-smoothstep(.15,.56,fp)));",
                "@vertex fn facade_vs(a:Facade)->Surface{",
                "let occupied=smoothstep(.103,.131,tint.r)*sq(1.-g.sun.w);",
            ]
            .into_iter()
            .all(|s| scene.matches(s).count() == 1)
        {
            return (None, scene);
        }
        (ready, Cow::Owned(scene.into_owned() + EXTRA))
    }
    pub(super) fn upload(self, d: &w::Device, pipe: w::RenderPipeline) -> Overlay {
        #[cfg(test)]
        if std::env::var("SKY261_A3T_LOG").as_deref() == Ok("1") {
            eprintln!(
                "[A3T] inside tiles={} triangles={} bytes={}",
                self.spans.len(),
                self.v.len() / 3,
                std::mem::size_of_val(&self.v[..])
            );
        }
        Overlay {
            v: array(
                d,
                "Occupied district panes",
                &self.v,
                w::BufferUsages::VERTEX,
            ),
            pipe,
            spans: self.spans,
        }
    }
}

// All copies share one vertex stream in original page, tile and triangle order.
// A run is replayed only on the retained side, after opaque depth has settled.
fn runs(
    spans: &[Tile],
    seen: impl Fn(&Tile) -> bool,
    close: impl Fn(&Tile, f32) -> bool,
    emit: impl FnMut(std::ops::Range<u32>),
) {
    super::runs(
        spans,
        |t| close(t,1.) && (t.radius * 2. >= UNCHANGED - 1. || !close(t,(UNCHANGED-1.-2.*t.radius)/REACH)) && seen(t),
        emit,
    );
}
pub(super) struct Overlay {
    v: w::Buffer,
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
        runs(&self.spans, seen, close, |r| {
            if !bound {
                p.set_pipeline(&self.pipe);
                p.set_vertex_buffer(0, self.v.slice(..));
                bound = true;
            }
            #[cfg(test)]
            {
                submitted += r.len() / 3;
            }
            p.draw(r, 0..1);
        });
        #[cfg(test)]
        if std::env::var("SKY261_A3T_LOG").as_deref() == Ok("1") {
            eprintln!("[A3T] extra={submitted}");
        }
    }
}
