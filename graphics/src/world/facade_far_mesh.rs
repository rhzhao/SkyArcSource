//! SKY261_A6 adapter: city page -> main-view-only twin of the 2500 m ranges.
//! The twin is a separate buffer. City indices, ray geometry, reflection grid,
//! casters and mirror ranges are neither read back from it nor changed.
use super::facade_far::{self as far, Class, Config, Face};
use super::{Mesh, Tile, Vec3, Vertex};

#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) enum Mode {
    /// Same-range controls: source triangles, no simplification.
    Glass,
    Skin,
    Cells([f32; 2]),
}
pub(crate) fn parse(a6: &str, a1: Option<&str>) -> Option<Mode> {
    // A1 adds the same source ranges again. Never stack the two.
    if matches!(a1, Some("full" | "glass" | "frame" | "skin")) {
        return None;
    }
    Some(match a6 {
        "glass" => Mode::Glass,
        "skin" => Mode::Skin,
        "pane" => Mode::Cells([1.6, 2.4]),
        "group" => Mode::Cells([5.4, 2.4]),
        "wide" => Mode::Cells([10.8, 2.4]),
        _ => return None,
    })
}
pub(crate) fn mode() -> Option<Mode> {
    let a1 = std::env::var("SKY261_A").ok();
    parse(&std::env::var("SKY261_A6").ok()?, a1.as_deref())
}
pub(crate) const START: f32 = 2500.;
const NEXT: f32 = 5000.;

fn faces(m: &Mesh, t: &Tile, out: &mut Vec<Face>) {
    for tri in m.indices[t.far.start as usize..t.far.end as usize].chunks_exact(3) {
        let v = [0, 1, 2].map(|i| &m.vertices[tri[i] as usize]);
        if v[0].part == 3.5 {
            let [r, g, b, k] = v[0].paint;
            out.push(Face { p: v.map(|a| a.p), rgb: [r, g, b], k });
        }
    }
}
/// Panes may rely on a 5000 m wall behind them. End the twin while every such
/// wall it touches is certainly still drawn: |c1-e|<=E+r1 => |c2-e|<=5000+r2.
fn end(t: &Tile, all: &[Tile]) -> f32 {
    all.iter()
        .filter(|o| o.reach == NEXT)
        .map(|o| (t.center.distance(o.center), o.radius))
        .filter(|&(d, r)| d <= r + t.radius)
        .fold(NEXT, |e, (d, r)| e.min(NEXT - (t.radius - r + d) - 0.5))
}
pub(crate) fn twin(city: &Mesh, mode: Mode) -> Option<Mesh> {
    let sources: Vec<&Tile> = city.scenery.iter().filter(|t| t.reach == START).collect();
    let one = |t: &Tile| {
        let (mut own, mut base) = (vec![], vec![]);
        faces(city, t, &mut own);
        let Mode::Cells([u, v]) = mode else {
            let keep = |k: f32| {
                far::class(k) == Class::Glass || (mode == Mode::Skin && far::finish(k))
            };
            let kept = (0..own.len() as u32).filter(|&i| keep(own[i as usize].k)).collect();
            return (own, far::Far { kept, ..Default::default() });
        };
        for o in &city.scenery {
            if o.reach > START && t.center.distance(o.center) <= t.radius + o.radius {
                faces(city, o, &mut base);
            }
        }
        let f = far::build(&own, &base, &Config::cells(u, v));
        (own, f)
    };
    // Independent ranges, joined in source order: same output at any width.
    let threads = std::thread::available_parallelism().map_or(2, usize::from).min(4);
    let mut parts: Vec<Option<(Vec<Face>, far::Far)>> = sources.iter().map(|_| None).collect();
    std::thread::scope(|s| {
        let share = sources.len().div_ceil(threads).max(1);
        for (list, slots) in sources.chunks(share).zip(parts.chunks_mut(share)) {
            let one = &one;
            s.spawn(move || {
                for (t, slot) in list.iter().zip(slots) {
                    *slot = Some(one(t));
                }
            });
        }
    });
    let mut m = Mesh::default();
    for (t, part) in sources.iter().zip(parts) {
        let (own, f) = part?;
        let reach = end(t, &city.scenery);
        if f.triangles() == 0 || reach <= START {
            continue;
        }
        let start = m.indices.len() as u32;
        let mut put = |p: &[[f32; 3]], rgb: [f32; 3], k: f32, ix: &[u32]| {
            let first = m.vertices.len() as u32;
            m.vertices.extend(p.iter().map(|&p| Vertex {
                p,
                // Facet marker, as on the source veneers.
                n: [0.6, -0.8, 0.],
                paint: [rgb[0], rgb[1], rgb[2], k],
                part: 3.5,
            }));
            m.indices.extend(ix.iter().map(|i| first + i));
        };
        for q in &f.quads {
            put(&q.p, q.rgb, q.k, &[0, 1, 2, 0, 2, 3]);
        }
        for &i in &f.kept {
            let q = &own[i as usize];
            put(&q.p, q.rgb, q.k, &[0, 1, 2]);
        }
        m.scenery.push(Tile {
            // The source's own bounds. Tighter ones would open a gap.
            center: t.center,
            radius: t.radius,
            reach,
            id: m.scenery.len(),
            far: start..m.indices.len() as u32,
        });
    }
    (!m.indices.is_empty()).then_some(m)
}
/// Drawn exactly when the source range is not, up to the twin's own end.
pub(crate) fn shows(t: &Tile, eye: Vec3, ratio: f32) -> bool {
    let d2 = (t.center - eye).length_squared();
    d2 > (START * ratio + t.radius).powi(2) && d2 <= (t.reach * ratio + t.radius).powi(2)
}
