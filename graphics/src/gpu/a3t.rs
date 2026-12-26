//! Main-view ownership of authored occupied district windows. Subsets of the
//! original geometry are copied once, only in a compatible flight Renderer.
use super::{array, w, FacadeVertex, Mesh, Tile};
use glam::Vec3;
use std::borrow::Cow;

mod trim {
    // Collect original trim and solid faces adjacent to the occupied glazing.
// A small two-axis grid is temporary. Full 3D separation decides membership.
// Bind an independent compact stream so B's remapping and fallback never
// change the interpretation of an index.
use super::{array, w, FacadeVertex, Mesh, Tile, Vec3, MAX_VERTICES};
use std::ops::Range;
const MARGIN: f32 = 0.105;
// A broad phase only. Keep original positions, material and depth.
// The larger band is reserved for projecting k48 ledges.
const FRONT: f32 = 0.375;
const X: usize = 48;
const Y: usize = 24;
const MAX_LINKS: usize = 1 << 20;
#[derive(Clone, Copy)]
struct Bounds {
    lo: Vec3,
    hi: Vec3,
}
impl Bounds {
    fn points([a, b, c]: [Vec3; 3]) -> Self {
        Self {
            lo: a.min(b).min(c),
            hi: a.max(b).max(c),
        }
    }
    fn close(self, b: Self, margin: f32) -> bool {
        (self.lo - b.hi)
            .max(b.lo - self.hi)
            .max(Vec3::ZERO)
            .length_squared()
            <= margin * margin
    }
}
struct Grid {
    lo: Vec3,
    scale: Vec3,
    axis: usize,
    whole: Bounds,
    bins: Vec<Vec<Bounds>>,
}
impl Grid {
    fn span(&self, b: Bounds) -> (usize, usize, usize, usize) {
        let lo = (b.lo - self.lo) * self.scale;
        let hi = (b.hi - self.lo) * self.scale;
        (
            (lo[self.axis] as usize).min(X - 1),
            (hi[self.axis] as usize).min(X - 1),
            (lo.y as usize).min(Y - 1),
            (hi.y as usize).min(Y - 1),
        )
    }
    fn new(panes: &[FacadeVertex], distance: f32) -> Option<Self> {
        if panes.is_empty() || panes.len() % 3 != 0 {
            return None;
        }
        let p = panes.iter().map(|v| Vec3::from(v.xyz));
        let lo = p.clone().fold(Vec3::splat(f32::INFINITY), Vec3::min);
        let hi = p.fold(Vec3::splat(f32::NEG_INFINITY), Vec3::max);
        let extent = (hi - lo).max(Vec3::splat(1.));
        let scale = Vec3::new(X as f32, Y as f32, X as f32) / extent;
        let axis = if extent.x >= extent.z { 0 } else { 2 };
        let mut grid = Self {
            lo,
            scale,
            axis,
            whole: Bounds { lo, hi },
            bins: vec![vec![]; X * Y],
        };
        let mut links = 0;
        let margin = Vec3::splat(distance + 0.002);
        for t in panes.chunks_exact(3) {
            let b = Bounds::points([t[0], t[1], t[2]].map(|x| Vec3::from(x.xyz)));
            let (l, r, d, u) = grid.span(Bounds {
                lo: b.lo - margin,
                hi: b.hi + margin,
            });
            links += (r - l + 1) * (u - d + 1);
            if links > MAX_LINKS {
                return None;
            }
            for y in d..=u {
                for x in l..=r {
                    grid.bins[y * X + x].push(b);
                }
            }
        }
        Some(grid)
    }
    fn near(&self, b: Bounds, margin: f32) -> bool {
        if !self.whole.close(b, margin) {
            return false;
        }
        let (l, r, d, u) = self.span(b);
        (d..=u).any(|y| (l..=r).any(|x| self.bins[y * X + x].iter().any(|&a| a.close(b, margin))))
    }
}
// Link finite support to nearby authored pane spans in this page.
// This metadata is rebuilt with the immutable page, never from a stale handle.
#[derive(Clone)]
pub(super) struct Tie {
    pub(super) source: usize,
    pub(super) hosts: Vec<usize>,
    extra: bool,
    pub(super) ix: Range<u32>,
}
impl Source {
    fn tie(&mut self, source:usize, face:Bounds, target:&[FacadeVertex], spans:&[Tile], gap:f32, extra:bool) {
        // Keep the two immutable admission budgets independent. On overflow
        // drop only that category's links. Its original source ranges remain.
        let work = if extra {&mut self.extra_work} else {&mut self.tie_work};
        if *work > MAX_LINKS { return; }
        *work += target.len()/3;
        if *work > MAX_LINKS {
            self.ties.retain(|link| link.extra != extra);
            return;
        }
        let start=spans.last().map_or(0,|t| t.far.end as usize).saturating_sub(target.len());
        let mut hosts=Vec::new();
        for (id,t) in spans.iter().enumerate().rev() {
            if t.far.end as usize<=start {break;}
            let Some(base)=(t.far.start as usize).checked_sub(start) else {continue;};
            let Some(panes)=target.get(base..t.far.end as usize-start) else {continue;};
            if panes.chunks_exact(3).any(|v|{
                let tri=[v[0],v[1],v[2]].map(|x|Vec3::from(x.xyz));
                face.close(Bounds::points(tri),gap)
            }) {hosts.push(id);}
        }
        if hosts.is_empty() {return;}
        let begin=self.i.len() as u32;
        if let Some(last)=self.ties.last_mut() {
            if last.extra==extra && last.source==source && last.ix.end==begin && last.hosts==hosts {
                last.ix.end+=3;
                return;
            }
        }
        self.ties.push(Tie{source,hosts,extra,ix:begin..begin+3});
    }
}
// Only linked fallback fragments reach this predicate. Accept the same
// visible pane in fog and at range retirement, but honor a proven side cut.
pub(super) fn far_host(
    mode: super::Mode,
    source: &Tile,
    pane: &Tile,
    visible: impl Fn(&Tile) -> bool,
    in_sides: impl Fn(&Tile) -> bool,
) -> bool {
    matches!(mode,super::Mode::Solid|super::Mode::Depth) && visible(pane) && in_sides(source)
}
// Original slots stay ordered. A live source consumes every slot exactly once.
// Otherwise only adjacent frame runs whose target survived the same pass remain.
pub(super) fn runs(
    spans:&[Tile], ranges:&[Range<u32>], ties:&[Tie],
    accept:impl Fn(&Tile)->bool, host:impl Fn(&Tile,usize)->bool,
    mut emit:impl FnMut(Range<u32>),
){
    let mut run:Range<u32>=0..0;
    let mut push=|ix:&Range<u32>|{
        if run.end!=ix.start {
            if !run.is_empty(){emit(run.clone());}
            run.start=ix.start;
        }
        run.end=ix.end;
    };
    let mut next=0;
    for (source,(part,ix)) in spans.iter().zip(ranges).enumerate(){
        let first=next;
        while next<ties.len() && ties[next].source==source {next+=1;}
        if ix.is_empty(){continue;}
        if accept(part){push(ix);}
        else {
            for tie in &ties[first..next] {
                if tie.hosts.iter().copied().any(|id| host(part,id)){push(&tie.ix);}
            }
        }
    }
    if !run.is_empty(){emit(run);}
}
#[derive(Default)]
pub(super) struct Source {
    pub(super) ties: Vec<Tie>,
    pub(super) tie_work: usize,
    pub(super) extra_work: usize,
    pub(super) v: Vec<FacadeVertex>,
    pub(super) i: Vec<u32>,
    pub(super) ranges: Vec<Range<u32>>,
}
impl Source {
    pub(super) fn add(
        &mut self,
        m: &Mesh,
        t: &Tile,
        panes: &[FacadeVertex],
        map: &mut Vec<u32>,
        used: &mut Vec<bool>,
    ) -> Option<()> {
        let begin = self.i.len();
        let grid = Grid::new(panes, MARGIN)?;
        if map.is_empty() {
            map.resize(m.vertices.len(), u32::MAX);
        }
        for (i, ids) in m
            .indices
            .get(t.far.start as usize..t.far.end as usize)?
            .chunks_exact(3)
            .enumerate()
        {
            let a = m.vertices.get(ids[0] as usize)?;
            if !matches!(a.paint[3], 0. | 33.) {
                continue;
            }
            let raw = [
                a,
                m.vertices.get(ids[1] as usize)?,
                m.vertices.get(ids[2] as usize)?,
            ];
            let pos = raw.map(|v| Vec3::from(v.p));
            if !pos.iter().all(|p| p.is_finite()) {
                return None;
            }
            if !grid.near(Bounds::points(pos), MARGIN) {
                continue;
            }
            if used.is_empty() {
                used.resize(m.indices.len() / 3, false);
            }
            *used.get_mut(t.far.start as usize / 3 + i)? = true;
            if self.i.len() + 3 > MAX_VERTICES {
                return None;
            }
            for (&index, v) in ids.iter().zip(raw) {
                if v.paint[3] != a.paint[3]
                    || !v.n.iter().chain(v.paint.iter()).all(|x| x.is_finite())
                    || Vec3::from(v.p).distance(t.center) > t.radius
                {
                    return None;
                }
                let slot = map.get_mut(index as usize)?;
                if *slot == u32::MAX {
                    *slot = u32::try_from(self.v.len()).ok()?;
                    self.v.push(FacadeVertex::encode(v));
                }
                self.i.push(*slot);
            }
        }
        self.ranges.push(begin as u32..self.i.len() as u32);
        Some(())
    }
    // A pane selects nearby original geometry, never its lifetime. Publish each
    // source slot once under its own validated bounds. This includes the k33
    // faces adjacent to several pane tiles without choosing a first owner.
    pub(super) fn neighbors(
        &mut self,
        sources: &mut Vec<Tile>,
        m: &Mesh,
        target: &[FacadeVertex],
        targets: &[Tile],
        exterior: &[FacadeVertex],
        used: &[bool],
        mode: super::Mode,
    ) -> Option<()> {
        let compact = mode == super::Mode::Cross;
        let target_grid = Grid::new(target, MARGIN)?;
        let outside = if exterior.is_empty() {
            None
        } else {
            Some(Grid::new(exterior, FRONT)?)
        };
        let mut map = Vec::new();
        for t in &m.scenery {
            let start = self.i.len();
            for (j, ids) in m
                .indices
                .get(t.far.start as usize..t.far.end as usize)?
                .chunks_exact(3)
                .enumerate()
            {
                let slot = t.far.start as usize / 3 + j;
                if !used.is_empty() && *used.get(slot)? {
                    continue;
                }
                let a = m.vertices.get(ids[0] as usize)?;
                let k = a.paint[3];
                let frame = matches!(k, 0. | 33.);
                let occluder = matches!(k, 40. | 42. | 43. | 48. | 60.);
                if !frame && !occluder {
                    continue;
                }
                let raw = [
                    a,
                    m.vertices.get(ids[1] as usize)?,
                    m.vertices.get(ids[2] as usize)?,
                ];
                let pos = raw.map(|v| Vec3::from(v.p));
                if !pos.iter().all(|p| p.is_finite()) {
                    return None;
                }
                let bounds = Bounds::points(pos);
                // Tight exterior bands exclude unrelated facade fittings. The broad
                // distance test (camera to glass) never chooses support material.
                let outer_gap = match k {
                    33. if t.reach == super::REACH => if compact {0.20} else {2. * MARGIN},
                    48. if !compact => FRONT,
                    _ => 0.04,
                };
                // Equal-range frame slots not claimed by trim.add may
                // support a target in a different tile of this same page.
                let margin = match k {
                    33. if t.reach >= super::REACH => Some(MARGIN),
                    0. if t.reach == super::REACH => Some(MARGIN),
                    43. | 48. if !compact && t.reach > super::REACH => Some(0.02),
                    _ => None,
                };
                let linked = margin.filter(|&gap|target_grid.near(bounds,gap));
                let inside = linked.is_some();
                if !inside && !outside.as_ref().is_some_and(|q| q.near(bounds, outer_gap)) {
                    continue;
                }
                if !(t.reach > 0.)
                    || !t.center.is_finite()
                    || !t.radius.is_finite()
                    || t.radius <= 0.
                    || self.i.len() + 3 > MAX_VERTICES
                {
                    return None;
                }
                if let Some(gap)=linked.filter(|_|t.reach.is_finite()) {
                    let extra = k != 33. || t.reach == super::REACH;
                    self.tie(sources.len(),bounds,target,targets,gap,extra);
                }
                if map.is_empty() {
                    map.resize(m.vertices.len(), u32::MAX);
                }
                for (&index, v) in ids.iter().zip(raw) {
                    if v.paint[3] != k
                        || !v.n.iter().chain(v.paint.iter()).all(|f| f.is_finite())
                        || Vec3::from(v.p).distance(t.center) > t.radius
                    {
                        return None;
                    }
                    let key = map.get_mut(index as usize)?;
                    if *key == u32::MAX {
                        *key = u32::try_from(self.v.len()).ok()?;
                        self.v.push(FacadeVertex::encode(v));
                    }
                    self.i.push(*key);
                }
            }
            if start < self.i.len() {
                let far = start as u32..self.i.len() as u32;
                self.ranges.push(far.clone());
                sources.push(Tile {
                    center: t.center,
                    radius: t.radius,
                    reach: t.reach,
                    id: t.id,
                    far,
                });
            }
        }
        Some(())
    }

    pub(super) fn fits(&self, count: usize, limit: u64) -> bool {
        self.ranges.len() == count
            && std::mem::size_of_val(&self.v[..]) as u64 <= limit
            && std::mem::size_of_val(&self.i[..]) as u64 <= limit
    }
    pub(super) fn upload(&self, d: &w::Device) -> Option<Resident> {
        if self.i.is_empty() {
            return None;
        }
        Some(Resident {
            v: array(d, "A3T local trim", &self.v, w::BufferUsages::VERTEX),
            i: array(d, "A3T local trim indices", &self.i, w::BufferUsages::INDEX),
            ranges: self.ranges.clone(),
            ties: self.ties.clone(),
        })
    }
}
pub(super) struct Resident {
    v: w::Buffer,
    i: w::Buffer,
    ranges: Vec<Range<u32>>,
    ties: Vec<Tie>,
}
impl Resident {
    pub(super) fn draw(
        &self,
        p: &mut w::RenderPass,
        pipe: &w::RenderPipeline,
        spans: &[Tile],
        accept: impl Fn(&Tile) -> bool,
        host: impl Fn(&Tile,usize)->bool,
    ) {
        let mut bound = false;
        runs(spans,&self.ranges,&self.ties,accept,host,|run| {
            if !bound {
                p.set_pipeline(pipe);
                p.set_vertex_buffer(0, self.v.slice(..));
                p.set_index_buffer(self.i.slice(..), w::IndexFormat::Uint32);
                bound = true;
            }
            p.draw_indexed(run, 0, 0..1);
        });
    }
}

}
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
    Solid,
    Cross,
    Extend,
    Rise,
    Depth,
}
impl Mode {
    #[allow(dead_code)]
    fn parse(v: &str) -> Option<Self> {
        match v {
            "solid" => Some(Self::Solid),
            "cross" => Some(Self::Cross),
            "extend" => Some(Self::Extend),
            "rise" => Some(Self::Rise),
            "depth" => Some(Self::Depth),
            _ => None,
        }
    }
    fn solid(self) -> bool {
        matches!(self, Self::Solid | Self::Cross)
    }
    fn support(self) -> bool {
        self.solid() || self == Self::Depth
    }
    fn extent(self) -> f32 {
        RAMP + if self == Self::Depth { DELAY } else { 0. }
    }
}

// Generate only the prefix that computes lighting for a retained glass pane.
// The original scene and its day-page HEAD are left verbatim.
fn composed(src: &str, mode: Mode) -> Option<String> {
    Some(src.to_owned() + &extra(src, mode)?)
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
        || src.contains("a3t_solid")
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
    let glass = src.split_once(GLASS)?.1.split_once(RET)?.0;

    let glass = glass.split_once("if framed {")?.0;
    let lighting = src.split_once(LS)?.1.split_once(END)?.0;
    // Equal replay is confined to the non-pooled main view. Do not change
    // Surface, facade_vs, shadow or mirror entry points. Clone the validated
    // output layout and require invariant clip coordinates on both producers.
    const SURFACE:&str="struct Surface{\n @builtin(position) clip:vec4f,@location(0) p:vec3f,@location(1) n:vec3f,\n @location(2) paint:vec4f,@location(3) local:vec3f,@location(4) @interpolate(flat) part:f32, @location(5) occlusion:vec2f\n}";
    if src.matches(SURFACE).count() != 1
        || src.contains("A3tStable")
        || src.contains("a3t_stable")
        || src.contains("a3t_trim")
    {
        return None;
    }
    common.push_str(
        &SURFACE
            .replace("struct Surface", "struct A3tStable")
            .replace("@builtin(position)", "@invariant @builtin(position)"),
    );
    common.push_str(&format!(
        r#"
fn a3t_stable(s:Surface)->A3tStable{{
    return A3tStable(s.clip,s.p,s.n,s.paint,s.local,s.part,s.occlusion);
}}
@vertex fn a3t_stable_vs(a:Facade)->A3tStable{{
{pack}
    var s=place(unpack_survey(packed));
    return a3t_stable(s);
}}
"#
    ));
    if mode.support() {
        // All producers of the same source vertices have invariant position.
        // A distinct entry selects strict reversed-Z for opaque support only.
        common.push_str(&format!(
            r#"
@vertex fn a3t_trim_vs(a:Facade)->A3tStable{{
{pack}
    var s=place(unpack_survey(packed));
    return a3t_stable(s);
}}
"#
        ));
        common = common
            .replacen("i:u32)->Surface{", "i:u32)->A3tStable{", 1)
            .replacen("    return s;", "    return a3t_stable(s);", 1);
    }
    if mode.solid() {
        // Keep the original opaque pane. Fade only the authored emission
        // before the original Fresnel term, atmospheric transport and tone map.
        common.push_str(&format!(
            r#"
fn a3t_solid_glass(p:vec3f,n:vec3f,tint:vec3f,light:f32,fp:f32,gain:f32)->vec3f{{
{glass}
    {OCC}
    return glass+vec3f(.63,.34,.14)*(occupied*gain)*(1.-fresnel);
}}
@fragment fn a3t_solid_fs(s:Surface)->@location(0) vec4f{{
{lighting}
    {END}
    let gain=1.-smoothstep(3200.,4000.,dist);
    let direct=a3t_solid_glass(p,n,c,light*vis,footprint,gain);
    return tonemap(fog(direct,s.p));
}}
"#
        ));
        return Some(common);
    }
    let phase = if mode == Mode::Depth {
        // At a fixed eye the near side of the original sphere is first.
        // A continuous distance offset needs no room or screen quantisation.
        "clamp((dist-s.occlusion.y)*.5,0.,72.)"
    } else {
        "0."
    };
    let energy = if mode == Mode::Depth {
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
fn selected()->Option<Mode>{Some(Mode::Solid)}
fn logging()->bool{false}
fn require_b()->bool{false}
pub(super) struct Plan {
    owns: bool,
    external: Vec<FacadeVertex>,
    other: Vec<Tile>,
    trim: trim::Source,
    neighbors: trim::Source,
    sources: Vec<Tile>,
    pages: usize,
    masks: Vec<Mask>,
    mode: Mode,
    v: Vec<FacadeVertex>,
    spans: Vec<Tile>,
}
impl Plan {
    pub(super) fn solid(&self) -> bool {
        self.mode.solid()
    }
    pub(super) fn start(flight: bool) -> Option<Self> {
        if !cfg!(all(target_os = "macos", not(feature = "survey143"))) || !flight {
            return None;
        }
        selected().map(Self::new)
    }
    fn new(mode: Mode) -> Self {
        Self {
            owns: false,
            external: Vec::new(),
            other: Vec::new(),
            pages: 0,
            trim: trim::Source::default(),
            neighbors: trim::Source::default(),
            sources: Vec::new(),
            masks: Vec::new(),
            mode,
            v: Vec::new(),
            spans: Vec::new(),
        }
    }
    // A district owner can be absent (including base-only), ready or
    // incompatible. Decide before a single fallback stream is collected.
    pub(super) fn request(plan: &mut Option<Self>, tracking: Option<bool>) {
        let Some(p) = plan.as_mut() else { return };
        match tracking {
            None if require_b() => {
                eprintln!("[A3T] rejected requested B districts without a scene");
                *plan = None;
            }
            None => p.owns = false,
            Some(true) => p.owns = true,
            Some(false) => {
                eprintln!("[A3T] rejected B district mode without shared GPU batches");
                *plan = None;
            }
        }
    }
    // Check the actual B publication, which may change during settle.
    pub(super) fn settle(plan: &mut Option<Self>, owns: bool) {
        let Some(p) = plan.as_mut() else { return };
        if owns && !p.owns {
            eprintln!("[A3T] rejected B district owner without registered tracker");
            *plan = None;
        } else if !owns && p.owns {
            p.owns = false;
            p.external = Vec::new();
            p.other = Vec::new();
            p.sources = Vec::new();
            p.neighbors = trim::Source::default();
            if !p.solid() {
                p.trim = trim::Source::default();
            }
            eprintln!("[A3T] B districts unpublished, using original tile path");
        }
    }
    // Read the immutable source once at publication. Never retain a page address,
    // an index into the live geometry, a frame counter, or a previous activation.
    pub(super) fn take(plan: &mut Option<Self>, m: &Mesh) {
        if plan.as_mut().is_some_and(|p| p.add(m).is_none()) {
            eprintln!("[A3T] rejected malformed source or geometry budget");
            *plan = None;
        }
    }
    fn add(&mut self, m: &Mesh) -> Option<()> {
        if !FacadeVertex::supports(m) {
            return None;
        }
        self.pages += 1;
        let mut remap = Vec::new();
        let first = self.v.len();
        let exterior = self.external.len();
        let mut used = Vec::new();
        let retain = self.solid() || (self.owns && self.mode == Mode::Depth);
        for target in [true, false] {
            if !target && (!self.owns || self.v.len() == first) {
                break;
            }
            let (output, spans) = if target {
                (&mut self.v, &mut self.spans)
            } else {
                (&mut self.external, &mut self.other)
            };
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
                if (t.reach == REACH) != target {
                    continue;
                }
                let begin = output.len();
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
                        return None;
                    }
                    // The marker below is consumed only by the dedicated k=37 replay.
                    // Reuse the source sphere, never extrapolate invalid bounds.
                    if !t.center.is_finite()
                        || !(t.reach > 0.)
                        || !t.radius.is_finite()
                        || t.radius <= 0.
                        || output.len() + 3 > MAX_VERTICES
                    {
                        return None;
                    }
                    for v in points {
                        let d = Vec3::from(v.p).distance(t.center);
                        if !d.is_finite()
                            || d > t.radius
                            || (target
                                && matches!(self.mode, Mode::Extend | Mode::Solid | Mode::Cross)
                                && REACH + t.radius + d + 1. > FULL)
                            || !v.paint.iter().chain(v.n.iter()).all(|f| f.is_finite())
                        {
                            return None;
                        }
                        output.push(FacadeVertex::encode(v));
                    }
                }
                if begin != output.len() {
                    if target && retain {
                        self.trim
                            .add(m, t, &output[begin..], &mut remap, &mut used)?;
                    }
                    spans.push(Tile {
                        center: t.center,
                        radius: t.radius,
                        reach: t.reach,
                        id: t.id,
                        far: begin as u32..output.len() as u32,
                    });
                }
            }
        }
        if self.owns && self.mode.support() && first != self.v.len() {
            self.neighbors.neighbors(
                &mut self.sources,
                m,
                &self.v[first..],
                &self.spans,
                &self.external[exterior..],
                &used,
                self.mode,
            )?;
        }
        if self.v.len() + self.external.len() > MAX_VERTICES {
            return None;
        }
        Some(())
    }
    pub(super) fn shader<'a>(
        plan: Option<Self>,
        scene: Cow<'a, str>,
        limits: &w::Limits,
        tracker: Option<&Tracker>,
    ) -> (Option<Self>, Cow<'a, str>) {
        let Some(mut p) = plan else {
            return (None, scene);
        };
        let bytes =
            std::mem::size_of_val(&p.v[..]) as u64 + std::mem::size_of_val(&p.external[..]) as u64;
        if p.pages != 22
            || p.spans.is_empty()
            || ((p.solid() || p.owns && p.mode == Mode::Depth)
                && !p.trim.fits(p.spans.len(), limits.max_buffer_size))
            || !p.neighbors.fits(p.sources.len(), limits.max_buffer_size)
            || bytes > limits.max_buffer_size
            || p.spans.len() as u64 * 16 > limits.max_buffer_size
        {
            eprintln!("[A3T] rejected source page count, empty selection or buffer limit");
            return (None, scene);
        }
        if p.owns {
            let ready = tracker
                .filter(|t| t.precise() && t.external() == p.external.len() / 3)
                .filter(|_| {
                    limits.max_bind_groups >= 3 && limits.max_storage_buffers_per_shader_stage >= 4
                })
                .and_then(|t| {
                    t.publish(
                        p.pages,
                        p.v.len() / 3,
                        limits
                            .max_buffer_size
                            .min(limits.max_storage_buffer_binding_size as u64),
                    )
                });
            let Some(masks) = ready.filter(|m| !m.is_empty()) else {
                eprintln!(
                    "[A3T] rejected B districts without complete ownership masks or binding budget"
                );
                return (None, scene);
            };
            p.masks = masks;
        }
        let Some(shader) = composed(&scene, p.mode) else {
            eprintln!("[A3T] rejected unexpected main material source");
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
        mut self,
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
                "[A3T] {:?} pages={} source_tri={} external_tri={} masks={} words={} pooled={}",
                self.mode,
                self.pages,
                self.v.len() / 3,
                self.external.len() / 3,
                groups.len(),
                self.masks.iter().map(|m| m.bits.len()).sum::<usize>(),
                district.is_some()
            );
        }
        let (outer, inner, parents) = if self.solid() {
            (
                pipe("a3t_stable_vs", "a3t_solid_fs", facade, false),
                None,
                None,
            )
        } else if self.mode == Mode::Extend {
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
        // The untouched outside panes share the same vertex stream, with
        // independent original visibility, reach and material. Only B owns
        // them. Base-only/unpooled never needs this stream.
        for t in &mut self.other {
            t.far.start += self.v.len() as u32;
            t.far.end += self.v.len() as u32;
        }
        self.v.append(&mut self.external);
        Overlay {
            support: (district.is_some()
                && self.mode.support()
                && (!self.trim.i.is_empty() || !self.neighbors.i.is_empty()))
            .then(|| pipe("a3t_trim_vs", plain, facade, false)),
            neighbors: self.neighbors.upload(d),
            sources: self.sources,
            other: self.other,
            mode: self.mode,
            trim: self.trim.upload(d),
            v: array(d, "A3T source glazing", &self.v, w::BufferUsages::VERTEX),
            spans: self.spans,
            groups,
            stable: (matches!(self.mode, Mode::Depth | Mode::Rise)
                || self.mode.solid() && district.is_some())
            .then(|| pipe("a3t_stable_vs", plain, facade, false)),
            district,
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
    support: Option<w::RenderPipeline>,
    other: Vec<Tile>,
    trim: Option<trim::Resident>,
    neighbors: Option<trim::Resident>,
    sources: Vec<Tile>,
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
    if mode.solid() {
        // B loses all its warm proxies. Preserve the unlit skin there;
        // the original tile path needs neither glass nor frames past OUTER.
        return if !close(t, 1.) {
            if pooled || close(t, OUTER / REACH) {
                Route::Outside
            } else {
                Route::Off
            }
        } else if pooled {
            Route::Ordinary
        } else {
            Route::Off
        };
    }
    if !close(t, 1.) {
        // Depth retires emission, not the authored glazing. B has already
        // surrendered every proxy of these panes. The same gain shader
        // clamps to zero for a non-positive distance inside the boundary.
        if pooled && mode == Mode::Depth {
            return Route::Inside;
        }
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
fn support(t: &Tile, pooled: bool, close: impl Fn(&Tile, f32) -> bool) -> bool {
    // The pooled glass shell already survives its emission. Keep only its
    // adjacent original frames as long as that same shell is visible.
    pooled || (close(t, OUTER / REACH) && !close(t, 1.))
}
fn local(mode: Mode, t: &Tile, pooled: bool, close: impl Fn(&Tile, f32) -> bool) -> bool {
    if mode.solid() {
        support(t, pooled, close)
    } else {
        mode == Mode::Depth && pooled
    }
}
impl Overlay {
    pub(super) fn solid(&self) -> bool {
        self.mode.solid()
    }
    pub(super) fn supported(&self, pooled: bool) -> bool {
        !pooled || self.district.is_some()
    }
    pub(super) fn district(&self, page: usize, pooled: bool, p: &mut w::RenderPass) {
        if !pooled {
            if self.solid() {
                return;
            }
            if let Some(stable) = &self.stable {
                p.set_pipeline(stable);
            }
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
        in_sides: impl Fn(&Tile) -> bool,
    ) {
        if !self.supported(pooled)
            || (self.solid() && opaque.is_none())
            || (!self.solid() && opaque.is_some() && !pooled)
            || (opaque.is_none() && pooled && self.mode != Mode::Extend)
        {
            return;
        }
        if let Some(plain) = opaque.filter(|_| self.mode.support()) {
            // A present B surface wins equal depth. Ordinary tile fallback
            // never publishes the supplementary material or outside stream.
            let pipe = if pooled {
                self.support.as_ref()
            } else {
                Some(plain)
            };
            if let Some(trim) = &self.trim {
                trim.draw(p, pipe.expect("paired support"), &self.spans, |t| {
                    visible(t) && local(self.mode, t, pooled, &close)
                }, |_,_| false);
            }
            if pooled {
                if let Some(casing) = &self.neighbors {
                    casing.draw(p, pipe.expect("paired neighbors"), &self.sources, |t| {
                        visible(t) && close(t, 1.)
                    }, |source, host| self.spans.get(host).is_some_and(|t|trim::far_host(self.mode,source,t,&visible,&in_sides)));
                }
            }
        }
        let opaque = opaque.map(|plain| {
            if pooled && self.mode.support() {
                self.stable.as_ref().expect("paired invariant panes")
            } else {
                plain
            }
        });
        if let Some(plain) = opaque.filter(|_| pooled && !self.other.is_empty()) {
            let mut run = 0..0;
            let mut bound = false;
            for t in &self.other {
                if !visible(t) || !close(t, 1.) {
                    continue;
                }
                if !bound {
                    p.set_pipeline(plain);
                    p.set_vertex_buffer(0, self.v.slice(..));
                    bound = true;
                }
                if run.end != t.far.start {
                    if !run.is_empty() {
                        p.draw(run.clone(), 0..1);
                    }
                    run.start = t.far.start;
                }
                run.end = t.far.end;
            }
            if !run.is_empty() {
                p.draw(run, 0..1);
            }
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
                (Route::Outside, Some(_)) if self.solid() => &self.outer,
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
