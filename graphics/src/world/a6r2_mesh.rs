//! SKY261_A6R2 adapter: city page -> separate far twin of its finite ranges.
//! City indices, ray geometry, reflection grid and casters are neither read
//! back from the twin nor changed.
use super::a6r2::{self as far, Class, Config, Face};
use super::{Mesh, Tile, Vec3, Vertex};

#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) enum Base {
    /// Source controls: the original vertices, no simplification.
    Glass,
    Skin,
    Cells([f32; 2]),
}
/// Every part can be tested without the others.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Plan {
    pub base: Base,
    /// No end: 2500 m twin, 5000 m faces from 2 m2, whole 10 km ranges.
    pub far: bool,
    /// Source and twin change places over 2500..2900 m, sample by sample.
    pub soft: bool,
    /// Twin without end in the planar water reflection, whatever `far` says.
    pub mirror: bool,
    /// Roofs and small walls from 2 m2 that grouping leaves out, and 99 %
    /// instead of 95 % of the walls that stay verbatim.
    pub full: bool,
}
/// `group+far+soft+mirror+full`; the first word is required, the rest free.
pub(crate) fn parse(text: &str) -> Option<Plan> {
    let mut words = text.split('+');
    let base = match words.next()? {
        "glass" => Base::Glass,
        "skin" => Base::Skin,
        "pane" => Base::Cells([1.6, 2.4]),
        "group" => Base::Cells([5.4, 2.4]),
        "wide" => Base::Cells([10.8, 2.4]),
        _ => return None,
    };
    let mut plan = Plan { base, far: false, soft: false, mirror: false, full: false };
    for word in words {
        let flag = match word {
            "far" => &mut plan.far,
            "soft" => &mut plan.soft,
            "mirror" => &mut plan.mirror,
            "full" => &mut plan.full,
            _ => return None,
        };
        if std::mem::replace(flag, true) {
            return None;
        }
    }
    Some(plan)
}
/// Paths that add, repaint, re-rank or replace the same ranges.
const RIVALS: [&str; 6] = ["SKY261_A", "SKY261_A1", "SKY261_A2", "SKY261_A5", "SKY261_A6", "SKY261_B"];
pub(crate) fn plan(get: impl Fn(&str) -> Option<String>) -> Result<Option<Plan>, String> {
    let on = |v: &String| !matches!(v.as_str(), "" | "0" | "off" | "OFF");
    let Some(text) = get("SKY261_A6R2").filter(on) else { return Ok(None) };
    if let Some(name) = RIVALS.into_iter().find(|n| get(n).as_ref().is_some_and(on)) {
        return Err(format!("{name} is set too"));
    }
    parse(&text).map(Some).ok_or_else(|| format!("unknown value {text:?}"))
}

pub(crate) const START: f32 = 2500.;
pub(crate) const NEXT: f32 = 5000.;
pub(crate) const LAST: f32 = 10000.;
/// Beyond any view, yet not INFINITY: MirrorFlags treats finite ranges as
/// coplanar detail and keeps their clipped pipeline.
const ENDLESS: f32 = 1e7;
/// The ratio of the planar reflection in gpu.rs.
pub(crate) const MIRROR: f32 = 0.18;

/// Bounds of the source range, for the renderer's own distance test.
pub(crate) struct Link {
    pub source: Tile,
    pub mirror: Tile,
}
pub(crate) struct Twin {
    pub mesh: Mesh,
    /// By tile id.
    pub links: Vec<Link>,
}
fn bounds(t: &Tile, reach: f32) -> Tile {
    Tile { center: t.center, radius: t.radius, reach, id: t.id, far: t.far.clone() }
}
/// The one rule for handing over. `near` MUST be the renderer's own test: the
/// first round repeated it with another order of subtraction, and f32 then
/// drew both layers or neither at the limit.
pub(crate) fn takes_over(source: &Tile, twin: &Tile, near: impl Fn(&Tile) -> bool) -> bool {
    !near(source) && near(twin)
}

fn faces(m: &Mesh, t: &Tile, out: &mut Vec<Face>, at: &mut Vec<[u32; 3]>) {
    for tri in m.indices[t.far.start as usize..t.far.end as usize].chunks_exact(3) {
        let v = [0, 1, 2].map(|i| &m.vertices[tri[i] as usize]);
        if v.iter().any(|v| v.part != 3.5) {
            continue;
        }
        let p = v.map(|a| a.p);
        let [r, g, b, k] = v[0].paint;
        let marker = v[0].n == [0.6, -0.8, 0.];
        let side = |i: usize| Vec3::from(p[i]) - Vec3::from(p[0]);
        let n = side(1).cross(side(2));
        // 1 degree: twice that in the reflected ray.
        let bent = !marker && n.dot(Vec3::from(v[0].n)).abs() < 0.99985 * n.length() * Vec3::from(v[0].n).length();
        out.push(Face { p, rgb: [r, g, b], k, bent });
        at.push([tri[0], tri[1], tri[2]]);
    }
}
/// Without `far`, panes may rely on a 5000 m wall behind them. End the twin
/// while every such wall it touches is certainly still drawn. The main view
/// always has ratio 1 where the twin is drawn (only the map changes it):
/// |c1-e| <= E+r1 gives |c2-e| <= E+r1+d <= 5000+r2.
fn end(t: &Tile, all: &[Tile]) -> f32 {
    all.iter()
        .filter(|o| o.reach == NEXT)
        .map(|o| (t.center.distance(o.center), o.radius))
        .filter(|&(d, r)| d <= r + t.radius)
        .fold(NEXT, |e, (d, r)| e.min(NEXT - (t.radius - r + d + 0.5)))
        .max(0.)
}
fn area(f: &Face) -> f32 {
    let e = |i: usize| Vec3::from(f.p[i]) - Vec3::from(f.p[0]);
    e(1).cross(e(2)).length() * 0.5
}
pub(crate) fn twin(city: &Mesh, plan: Plan, workers: usize) -> Option<Twin> {
    let list = |reach: f32| city.scenery.iter().filter(move |t| t.reach == reach);
    let sources: Vec<&Tile> = list(START).chain(list(NEXT).filter(|_| plan.far || plan.mirror)).collect();
    let touches = |a: &Tile, b: &Tile| a.center.distance(b.center) <= a.radius + b.radius;
    type Part = (Vec<[u32; 3]>, far::Far);
    let one = |t: &Tile| -> Part {
        let (mut own, mut at, mut base, mut skip) = (vec![], vec![], vec![], vec![]);
        faces(city, t, &mut own, &mut at);
        let only = |keep: &dyn Fn(&Face) -> bool| {
            let kept = (0..own.len() as u32).filter(|&i| keep(&own[i as usize])).collect();
            far::Far { kept, ..Default::default() }
        };
        if t.reach == NEXT {
            // Same planes and colours, so nothing in front of them can sink in.
            let large = |f: &Face| {
                let a = area(f);
                a >= 2. || (a >= 0.5 && far::class(f.k) == Class::Glass)
            };
            let halves = far::halves(&own);
            let kept = (0..own.len()).filter(|&i| large(&own[i]) || large(&own[halves[i] as usize])).map(|i| i as u32).collect();
            return (at, far::Far { kept, ..Default::default() });
        }
        let Base::Cells([u, v]) = plan.base else {
            let skin = plan.base == Base::Skin;
            let f = only(&|f| far::class(f.k) == Class::Glass || (skin && far::finish(f.k)));
            return (at, f);
        };
        let count = own.len();
        for o in &city.scenery {
            if !touches(t, o) {
                continue;
            }
            if o.reach > START {
                faces(city, o, &mut base, &mut skip);
            } else if o.reach == START && o.id != t.id {
                let mut other = vec![];
                faces(city, o, &mut other, &mut skip);
                let shared = far::context(&own[..count], &other, 448.);
                own.extend(shared);
            }
            skip.clear();
        }
        let cfg = Config::cells(u, v);
        let cfg = if plan.full { cfg.full() } else { cfg };
        (at, far::build(&own, count, &base, &cfg))
    };
    // Independent ranges, joined in source order: same output at any width.
    let threads = std::thread::available_parallelism().map_or(2, usize::from).min(workers).max(1);
    let next = std::sync::atomic::AtomicUsize::new(0);
    let mut parts: Vec<(usize, Part)> = std::thread::scope(|s| {
        let work = || {
            let mut done = vec![];
            loop {
                let i = next.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                let Some(t) = sources.get(i) else { return done };
                done.push((i, one(t)));
            }
        };
        let hands: Vec<_> = (0..threads).map(|_| s.spawn(work)).collect();
        hands.into_iter().flat_map(|h| h.join().unwrap()).collect()
    });
    parts.sort_by_key(|p| p.0);
    let mut m = Mesh::default();
    let mut links = vec![];
    for (i, (at, f)) in parts {
        let t = sources[i];
        if f.triangles() == 0 {
            continue;
        }
        let start = m.indices.len() as u32;
        for q in &f.quads {
            let first = m.vertices.len() as u32;
            m.vertices.extend(q.p.iter().map(|&p| Vertex {
                p,
                // Facet marker, as on the source veneers. An analytic normal
                // would be packed to 8 bits, up to 0.3 degrees off, and would not
                // match the derivative normal of the glass it replaces.
                n: [0.6, -0.8, 0.],
                paint: [q.rgb[0], q.rgb[1], q.rgb[2], q.k],
                part: 3.5,
            }));
            m.indices.extend([0, 1, 2, 0, 2, 3].map(|i| first + i));
        }
        // Kept faces are the source's own vertices: normal, paint and sharing.
        let mut moved = std::collections::HashMap::new();
        for &i in &f.kept {
            for v in at[i as usize] {
                let to = *moved.entry(v).or_insert_with(|| {
                    m.vertices.push(city.vertices[v as usize]);
                    m.vertices.len() as u32 - 1
                });
                m.indices.push(to);
            }
        }
        // A reach of 0 never takes over: the source is near whenever it is.
        // The reflection needs every range, also when the main view keeps its
        // own limits: at 0.18 the 5000 m walls already end at 900 m.
        let main = match (plan.far, t.reach == START) {
            (true, _) => ENDLESS,
            (false, true) => end(t, &city.scenery),
            (false, false) => 0.,
        };
        let mirror = if plan.mirror { ENDLESS } else { 0. };
        // The source's own bounds. Tighter ones would open a gap.
        let far = start..m.indices.len() as u32;
        let mut own = bounds(t, main);
        (own.id, own.far) = (m.scenery.len(), far);
        links.push(Link { source: bounds(t, t.reach), mirror: bounds(t, mirror) });
        m.scenery.push(own);
    }
    (!m.indices.is_empty()).then_some(Twin { mesh: m, links })
}

// ---- soft change of layers, main view only ----
/// The band lies outside START: up to there the source is untouched. The same
/// numbers are written into the shader.
pub(crate) const BAND: [f32; 2] = [START, 2900.];
/// Rounding, and twin rectangles up to 0.9 m off the source surface.
const SLACK: f32 = 2.;
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) enum Show {
    No,
    Whole,
    Blend,
}
/// `d`: eye to centre. Some fragment of the range may be nearer or farther by
/// its radius; the shader decides by the fragment's own distance.
pub(crate) fn source_shows(d: f32, radius: f32) -> Show {
    if d + radius <= BAND[0] - SLACK {
        Show::Whole
    } else if d - radius <= BAND[1] + SLACK {
        Show::Blend
    } else {
        Show::No
    }
}
pub(crate) fn twin_shows(d: f32, radius: f32) -> Show {
    if d + radius <= BAND[0] - SLACK {
        Show::No
    } else if d - radius <= BAND[1] + SLACK {
        Show::Blend
    } else {
        Show::Whole
    }
}
/// Fragment entries for the band. Every sample belongs to the source, the twin
/// or, over the last 1/32, both; never to neither. The order is a 4x4 pixel
/// pattern refined by the MSAA samples, constant in time.
pub(crate) fn shader(samples: u32) -> String {
    assert!((1..=8).contains(&samples));
    const TEXT: &str = "
struct A6R2Out{@location(0) c:vec4f,@builtin(sample_mask) m:u32}
fn a6r2_share(s:Surface)->f32{return clamp((length(s.p-g.eye.xyz)-FROM)/WIDTH,0.,1.);}
fn a6r2_mask(at:vec2f,below:f32)->u32{
 let q=vec2u(at)&vec2u(3u);
 let x=q.x^q.y;
 let rank=((x&1u)<<3u)|((q.y&1u)<<2u)|(x&2u)|((q.y&2u)>>1u);
 var m=0u;
 for(var i=0u;i<SAMPLES;i++){
  let turn=(i+q.x+2u*q.y)%SAMPLES;
  if (f32(turn)+(f32(rank)+.5)/16.)/f32(SAMPLES)<below {m|=1u<<i;}
 }
 return m;
}
@fragment fn a6r2_out_fs(s:Surface)->A6R2Out{
 let m=((1u<<SAMPLES)-1u)&~a6r2_mask(s.clip.xy,a6r2_share(s));
 if m==0u {discard;}
 return A6R2Out(landscape(s),m);
}
@fragment fn a6r2_in_fs(s:Surface)->A6R2Out{
 let t=a6r2_share(s);
 let m=a6r2_mask(s.clip.xy,select(0.,t+.03125,t>0.));
 if m==0u {discard;}
 return A6R2Out(landscape(s),m);
}
";
    TEXT.replace("FROM", &format!("{:.1}", BAND[0]))
        .replace("WIDTH", &format!("{:.1}", BAND[1] - BAND[0]))
        .replace("SAMPLES", &format!("{samples}u"))
}
