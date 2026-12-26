//! SKY261_A6R3 adapter: city page -> separate far twin of its finite ranges.
//! City indices, ray geometry, reflection grid and casters are neither read
//! back from the twin nor changed.
use super::a6r3::{self as far, Class, Config, Face};
pub(crate) use super::a6r3_switch::{Plan, Shape};
use super::{Mesh, Tile, Vec3, Vertex};

pub(crate) const START: f32 = 2500.;
pub(crate) const NEXT: f32 = 5000.;
pub(crate) const LAST: f32 = 10000.;
/// Beyond any view, yet not INFINITY: MirrorFlags treats finite ranges as
/// coplanar detail and keeps their clipped pipeline.
const ENDLESS: f32 = 1e7;
/// The ratio of the planar reflection in gpu.rs.
pub(crate) const MIRROR: f32 = 0.18;
/// The city's own 10 km ranges in the reflection, which drops them at 1800 m.
/// `near` has the reflection's ratio.
pub(crate) fn reflects_last(plan: &Plan, t: &Tile, near: impl Fn(&Tile) -> bool) -> bool {
    t.reach == LAST && !near(t) && (plan.far || near(&bounds(t, LAST / MIRROR)))
}

/// Bounds of the source range, for the renderer's own distance test.
pub(crate) struct Link {
    pub source: Tile,
    pub mirror: Tile,
}
pub(crate) struct Twin {
    pub mesh: Mesh,
    /// By tile id.
    pub links: Vec<Link>,
    /// `soft` only, for the 2500 m ranges; ids as in `links`.
    pub band: Band,
}
/// One range on its way out holds three kinds of faces. Most walls of the twin
/// are the source's own faces: those are drawn once, as they always are.
#[derive(Default)]
pub(crate) struct Band {
    /// Source faces the twin leaves out or replaces. Indices of city vertices.
    pub rest: Vec<u32>,
    /// Ranges of `rest`: fading out.
    pub out: Vec<Tile>,
    /// Ranges of the twin: its verbatim faces, and its new rectangles.
    pub still: Vec<Tile>,
    pub into: Vec<Tile>,
}
fn bounds(t: &Tile, reach: f32) -> Tile {
    Tile {
        center: t.center,
        radius: t.radius,
        reach,
        id: t.id,
        far: t.far.clone(),
    }
}
/// The one rule for handing over. `near` MUST be the renderer's own test: the
/// first round repeated it with another order of subtraction, and f32 then
/// drew both layers or neither at the limit.
pub(crate) fn takes_over(source: &Tile, twin: &Tile, near: impl Fn(&Tile) -> bool) -> bool {
    !near(source) && near(twin)
}

/// `at`: where each face starts in the city indices. `want` sees the corners first: most faces of a neighbour are far away.
fn faces(
    m: &Mesh,
    t: &Tile,
    want: impl Fn(&[[f32; 3]; 3]) -> bool,
    out: &mut Vec<Face>,
    at: &mut Vec<u32>,
) {
    for first in t.far.clone().step_by(3) {
        let tri = &m.indices[first as usize..first as usize + 3];
        let v = [0, 1, 2].map(|i| &m.vertices[tri[i] as usize]);
        if v.iter().any(|v| v.part != 3.5) {
            continue;
        }
        let p = v.map(|a| a.p);
        if !want(&p) {
            continue;
        }
        let [r, g, b, k] = v[0].paint;
        // A derivative marker is only uniform if all three corners carry it.
        // A single ordinary corner can change the interpolated reflection.
        let marker = [0.6, -0.8, 0.];
        let bent = v.iter().any(|a| a.paint != v[0].paint)
            || if v.iter().all(|a| a.n == marker) {
                false
            } else {
                let side = |i: usize| Vec3::from(p[i]) - Vec3::from(p[0]);
                let n = side(1).cross(side(2));
                let length = n.length();
                let reversed = n.dot(Vec3::from(v[0].n)).is_sign_negative();
                v.iter().any(|a| {
                    let smooth = Vec3::from(a.n);
                    let dot = n.dot(smooth);
                    let scale = length * smooth.length();
                    a.n == marker
                        || !scale.is_finite()
                        || scale <= 0.
                        || !dot.is_finite()
                        || dot.is_sign_negative() != reversed
                        || dot.abs() < 0.99985 * scale
                })
            };
        out.push(Face {
            p,
            rgb: [r, g, b],
            k,
            bent,
        });
        at.push(first);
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
    let sources: Vec<&Tile> = list(START)
        .filter(|_| plan.shape != Shape::Nothing)
        .chain(list(NEXT).filter(|_| plan.far || plan.mirror))
        .collect();
    let touches = |a: &Tile, b: &Tile| a.center.distance(b.center) <= a.radius + b.radius;
    type Part = (Vec<u32>, far::Far);
    let one = |t: &Tile| -> Part {
        let (mut own, mut at, mut base, mut skip) = (vec![], vec![], vec![], vec![]);
        faces(city, t, |_| true, &mut own, &mut at);
        let only = |keep: &dyn Fn(&Face) -> bool| {
            let kept = (0..own.len() as u32)
                .filter(|&i| keep(&own[i as usize]))
                .collect();
            far::Far {
                kept,
                ..Default::default()
            }
        };
        if t.reach == NEXT {
            // Same planes and colours, so nothing in front of them can sink in.
            let large = |f: &Face| {
                let a = area(f);
                a >= 2. || (a >= 0.5 && far::class(f.k) == Class::Glass)
            };
            let halves = far::halves(&own);
            let kept = (0..own.len())
                .filter(|&i| large(&own[i]) || large(&own[halves[i] as usize]))
                .map(|i| i as u32)
                .collect();
            return (
                at,
                far::Far {
                    kept,
                    ..Default::default()
                },
            );
        }
        let skin = |f: &Face| {
            if far::class(f.k) == Class::Glass {
                plan.glass
            } else {
                plan.finish && far::finish(f.k)
            }
        };
        let Shape::Cells([u, v]) = plan.shape else {
            return (at, only(&skin));
        };
        let count = own.len();
        // The bin this range was cut to, by its first vertex, as in cluster().
        // context() looks no farther than 150 m past it.
        let home = own.first().map_or([0.; 2], |f| {
            [f.p[0][0], f.p[0][2]].map(|v| (v / 448.).floor() * 448.)
        });
        let beside = |p: &[[f32; 3]; 3]| {
            p.iter().any(|p| {
                [(p[0], home[0]), (p[2], home[1])]
                    .iter()
                    .all(|&(v, h)| v >= h - 150. && v <= h + 598.)
            })
        };
        for o in city
            .scenery
            .iter()
            .filter(|o| o.reach == START && o.id != t.id && touches(t, o))
        {
            let mut other = vec![];
            faces(city, o, beside, &mut other, &mut skip);
            own.extend(far::context(&own[..count], &other, 448.));
            skip.clear();
        }
        // A wall that stays only matters where it meets one of these faces.
        let (mut lo, mut hi) = ([f32::MAX; 3], [f32::MIN; 3]);
        for p in own.iter().flat_map(|f| &f.p) {
            for i in 0..3 {
                lo[i] = lo[i].min(p[i] - 2.);
                hi[i] = hi[i].max(p[i] + 2.);
            }
        }
        let meets = |p: &[[f32; 3]; 3]| {
            (0..3).all(|i| p.iter().any(|p| p[i] >= lo[i]) && p.iter().any(|p| p[i] <= hi[i]))
        };
        for o in city
            .scenery
            .iter()
            .filter(|o| o.reach > START && touches(t, o))
        {
            faces(city, o, meets, &mut base, &mut skip);
            skip.clear();
        }
        let mut cfg = Config::cells(u, v);
        cfg.form = plan.form;
        let cfg = if plan.full { cfg.full() } else { cfg };
        let mut f = far::build(&own, count, &base, &cfg);
        // One class out of the finished twin: the other one stays exactly as it
        // is in the complete version.
        let part = |k: f32| {
            if far::class(k) == Class::Glass {
                plan.glass
            } else {
                plan.finish
            }
        };
        f.quads.retain(|q| part(q.k));
        f.kept.retain(|&i| {
            let face = &own[i as usize];
            part(face.k) && (!plan.skinset || skin(face))
        });
        (at, f)
    };
    // Independent ranges, joined in source order: same output at any width.
    let threads = std::thread::available_parallelism()
        .map_or(2, usize::from)
        .min(workers)
        .max(1);
    // Largest first, so that no big range is left for the end.
    let mut order: Vec<usize> = (0..sources.len()).collect();
    order.sort_by_key(|&i| std::cmp::Reverse(sources[i].far.len()));
    let next = std::sync::atomic::AtomicUsize::new(0);
    let mut parts: Vec<(usize, Part)> = std::thread::scope(|s| {
        let work = || {
            let mut done = vec![];
            loop {
                let i = next.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                let Some(&i) = order.get(i) else { return done };
                done.push((i, one(sources[i])));
            }
        };
        let hands: Vec<_> = (0..threads).map(|_| s.spawn(work)).collect();
        hands.into_iter().flat_map(|h| h.join().unwrap()).collect()
    });
    parts.sort_by_key(|p| p.0);
    #[cfg(all(test, target_os = "macos"))]
    if std::env::var("SKY261_A6R3_TRACE").is_ok_and(|s| s == "1") {
        let mut totals = far::Stats::default();
        for (_, (_, part)) in &parts {
            totals.add(&part.stats);
        }
        eprintln!(
            "A6R3 {:?} protected={} accepted={} joined={}",
            plan.form, totals.protected, totals.accepted, totals.joined
        );
    }
    let mut m = Mesh::default();
    let mut links = vec![];
    let mut band = Band::default();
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
        let middle = m.indices.len() as u32;
        // Kept faces are the source's own vertices: normal, paint and sharing.
        let mut moved = std::collections::HashMap::new();
        for &i in &f.kept {
            let first = at[i as usize] as usize;
            for &v in &city.indices[first..first + 3] {
                let to = *moved.entry(v).or_insert_with(|| {
                    m.vertices.push(city.vertices[v as usize]);
                    m.vertices.len() as u32 - 1
                });
                m.indices.push(to);
            }
        }
        // A reach of 0 never takes over: the source is near whenever it is.
        let main = match (plan.far, t.reach == START) {
            _ if !plan.main => 0.,
            (true, _) => ENDLESS,
            (false, true) => end(t, &city.scenery),
            (false, false) => 0.,
        };
        // Without `far` the reflection ends where the main view does. It must
        // not show more of a wall than there is above the water.
        let mirror = match (plan.mirror, plan.far, t.reach == START) {
            (false, ..) => 0.,
            (_, true, _) => ENDLESS,
            (_, _, true) => end(t, &city.scenery) / MIRROR,
            _ => NEXT / MIRROR,
        };
        // The source's own bounds. Tighter ones would open a gap.
        let id = links.len();
        let piece = |far: std::ops::Range<u32>, reach: f32| Tile {
            id,
            far,
            ..bounds(t, reach)
        };
        if plan.soft && t.reach == START {
            let from = band.rest.len() as u32;
            let mut kept = f.kept.iter().map(|&i| at[i as usize]).peekable();
            for first in t.far.clone().step_by(3) {
                if kept.next_if_eq(&first).is_none() {
                    band.rest
                        .extend(&city.indices[first as usize..first as usize + 3]);
                }
            }
            assert!(kept.next().is_none(), "kept faces out of order");
            band.out.push(piece(from..band.rest.len() as u32, START));
            band.into.push(piece(start..middle, START));
            band.still
                .push(piece(middle..m.indices.len() as u32, START));
        }
        let own = piece(start..m.indices.len() as u32, main);
        links.push(Link {
            source: bounds(t, t.reach),
            mirror: bounds(t, mirror),
        });
        m.scenery.push(own);
    }
    (!m.indices.is_empty()).then_some(Twin {
        mesh: m,
        links,
        band,
    })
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
/// Who draws one range in the main view: source, twin. `twin` is None for a
/// range that has none. The renderer, its trace and the tests all ask here.
/// `Blend` is always both: the faces they share, and the rest sample by sample.
pub(crate) fn hand_over(
    plan: &Plan,
    source: &Tile,
    twin: Option<&Tile>,
    d: f32,
    near: impl Fn(&Tile) -> bool,
) -> [Show; 2] {
    let whole = |on: bool| if on { Show::Whole } else { Show::No };
    // `none+soft` fades out to nothing. With a twin, a range whose twin came
    // out empty keeps its hard end: it holds only what is left out on purpose.
    if plan.soft && source.reach == START && (twin.is_some() || plan.shape == Shape::Nothing) {
        let into = match (twin, twin_shows(d, source.radius)) {
            (Some(t), Show::Whole) => whole(near(t)),
            (Some(_), show) => show,
            _ => Show::No,
        };
        return [source_shows(d, source.radius), into];
    }
    [
        whole(near(source)),
        whole(plan.main && twin.is_some_and(|t| takes_over(source, t, &near))),
    ]
}
/// Fragment entries for the band. Every sample belongs to the source, the twin
/// or, over the last 1/32, both; never to neither. The order is a 4x4 pixel
/// pattern refined by the MSAA samples, constant in time.
pub(crate) fn shader(samples: u32) -> String {
    assert!((1..=8).contains(&samples));
    const TEXT: &str = "
struct A6R3Out{@location(0) c:vec4f,@builtin(sample_mask) m:u32}
fn a6r3_share(s:Surface)->f32{return clamp((length(s.p-g.eye.xyz)-FROM)/WIDTH,0.,1.);}
fn a6r3_mask(at:vec2f,below:f32)->u32{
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
@fragment fn a6r3_out_fs(s:Surface)->A6R3Out{
 let m=((1u<<SAMPLES)-1u)&~a6r3_mask(s.clip.xy,a6r3_share(s));
 if m==0u {discard;}
 return A6R3Out(landscape(s),m);
}
@fragment fn a6r3_in_fs(s:Surface)->A6R3Out{
 let t=a6r3_share(s);
 let m=a6r3_mask(s.clip.xy,select(0.,t+.03125,t>0.));
 if m==0u {discard;}
 return A6R3Out(landscape(s),m);
}
";
    TEXT.replace("FROM", &format!("{:.1}", BAND[0]))
        .replace("WIDTH", &format!("{:.1}", BAND[1] - BAND[0]))
        .replace("SAMPLES", &format!("{samples}u"))
}
/// The same two entries for the city pages module, where the part is a
/// constant and the compiler drops all other materials. pages.rs asks.
pub(crate) const PAGE_ENTRIES: [&str; 2] = ["a6r3_page_out_fs", "a6r3_page_in_fs"];
pub(crate) fn page_entries(scene: &str) -> String {
    let Some(at) = scene.find("@fragment fn a6r3_out_fs") else {
        return String::new();
    };
    let text = scene[at..]
        .split_inclusive("\n}\n")
        .take(2)
        .collect::<String>();
    let text = text.replace("fn a6r3_", "fn a6r3_page_");
    text.replace(
        " return A6R3Out(landscape(s),m);",
        " var f=s;f.part=3.5;\n return A6R3Out(tagged(f,s.part),m);",
    )
}
