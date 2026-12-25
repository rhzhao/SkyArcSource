//! SKY259_A07G: fewer height reads in the live reflection rays of building
//! glass. Mac Dev only, off unless the variable is set.
//!
//! Every facade reflection (window walls, town glass, curtain walls, terminal)
//! goes through city_reflection(). Its terrain march reads four height posts per
//! step, but a step can only hit if q.y < max(bed(q), 0). A small table holds a
//! ceiling U >= max(bed, 0) for each 256 m cell of the built-up area. At
//! q.y >= U the test is false whatever bed() returns, so the read is skipped.
//! Below U, and anywhere outside the table, the original read runs.
//!
//! The decision uses the ray sample itself, not the material or the page. Mixed
//! pages need no split. Ray, step positions, `prev`, bisection, hit shading,
//! fades, aircraft and building queries are the original text, derived from the
//! source at start-up. Sea, lakes, rivers and the mirror pass keep scene_ray().
//!
//! The table comes from the posts of the height texture, which are fixed for the
//! life of the process. If terrain ever changes at run time, rebuild this module
//! together with that texture, or leave the switch off.
use crate::world::{lighting, NODES};
use std::{borrow::Cow, fmt::Write};

const CELL: usize = 16; // posts, 256 m
const WIDE: usize = 24; // cells
const DEEP: usize = 60;
const WEST: usize = 1472; // first post, x = -1024 m
const NORTH: usize = 1152; // first post, z = -6144 m
/// Metres above the highest post, for rounding in bed().
const MARGIN: f32 = 0.1;
/// A ceiling no sample reaches: the march ends at 4200 m.
const OPEN: u16 = u16::MAX;

const REFLECT: (&str, &str) = (
    "let hit=scene_ray(o,ray,fp,dist,false);",
    "let hit=a07g_ray(o,ray,fp,dist,false);",
);
const RAY: (&str, &str) = ("hit=relief_hit(p,r,hit,water);", "hit=a07g_relief(p,r,hit,water);");
const READ: (&str, &str) = (
    "    let y=bed(q.xz);\n",
    "    // At or above the ceiling, which is never < 0, the test below is false.
    var y=-1e6;
    if q.y<a07g_ceiling(q.xz) {y=bed(q.xz);}
",
);
/// The argument rests on these passages. If one changes, derive it again.
const FACTS: [&str; 3] = [
    "    if any(abs(q.xz)>vec2f(24574.)) || q.y>4200. {break;}\n    let y=bed(q.xz);\n    if q.y<max(y,0.) && (!water || y>p.y+.26) {\n",
    "    let d=min(t,best.d);\n    let q=p+d*r;\n",
    "    if t>=best.d {break;}\n    prev=t;\n    t=1.29*t+8.;\n",
];
const MARK: &str = " let a07g_was=scene_ray(o,ray,fp,dist,false);
 let a07g_gap=max(abs(a07g_was.d-hit.d)/max(a07g_was.d,1.),max(abs(a07g_was.weight-hit.weight),length(a07g_was.rgb-hit.rgb)));
 if !(a07g_gap<=.001) {return vec3f(9.,0.,0.);}
 if a07g_gap>0. {return vec3f(9.,9.,0.);}
 if hit.weight>0. {return vec3f(0.,9.,0.);}
";

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Mode {
    /// The candidate.
    Live,
    /// Same shader, every ceiling open: all original reads run.
    Same,
    /// Ceilings of 0: rays miss the ground. An image comparison must fail.
    Fault,
    /// Both rays per pixel. Red: another hit. Yellow: rounding only. Green: equal
    /// and visible. Not for timing.
    Mark,
    /// Mark with the fault. Must show red.
    MarkFault,
}

fn mode(value: Option<&str>) -> Option<Mode> {
    Some(match value? {
        "1" => Mode::Live,
        "same" => Mode::Same,
        "fault" => Mode::Fault,
        "mark" => Mode::Mark,
        "mark-fault" => Mode::MarkFault,
        other => panic!("SKY259_A07G: unknown value {other}"),
    })
}

/// Complete module text in and out. Runs while a renderer is built, never per
/// frame. Wrap it around all other text edits.
pub(super) fn wrap(src: Cow<'static, str>) -> Cow<'static, str> {
    if !cfg!(target_os = "macos") {
        return src;
    }
    let Some(value) = std::env::var_os("SKY259_A07G") else { return src };
    let Some(mode) = mode(Some(&value.to_string_lossy())) else { return src };
    eprintln!("SKY259_A07G {mode:?}");
    variant(&src, mode).into()
}

#[allow(dead_code)]
pub(super) fn source(src: &str) -> String {
    variant(src, Mode::Live)
}

fn variant(src: &str, mode: Mode) -> String {
    let mut table = ceilings(lighting::heights(), NODES);
    match mode {
        Mode::Same => table.fill(OPEN),
        Mode::Fault | Mode::MarkFault => table.fill(0),
        Mode::Live | Mode::Mark => {}
    }
    build(src, &table, matches!(mode, Mode::Mark | Mode::MarkFault))
}

/// Whole metres per cell, never below 0. One more post on each side covers the
/// shared border and rounding of the cell index.
fn ceilings(posts: &[f32], nodes: usize) -> Vec<u16> {
    assert!(nodes == 3073 && posts.len() == nodes * nodes, "SKY259_A07G: height grid changed");
    let mut out = Vec::with_capacity(WIDE * DEEP);
    for j in 0..DEEP {
        for i in 0..WIDE {
            let (x, z) = (WEST + i * CELL, NORTH + j * CELL);
            let mut top = 0f32;
            for row in z - 1..=z + CELL + 1 {
                for &h in &posts[row * nodes + x - 1..=row * nodes + x + CELL + 1] {
                    assert!(h.is_finite(), "SKY259_A07G: invalid height");
                    top = top.max(h);
                }
            }
            out.push((top + MARGIN).ceil() as u16);
        }
    }
    out
}

fn function<'a>(src: &'a str, name: &str) -> &'a str {
    let head = format!("fn {name}(");
    assert_eq!(src.matches(&head).count(), 1, "SKY259_A07G: {name} changed");
    let start = src.find(&head).unwrap();
    let end = start + src[start..].find("\n}").expect("SKY259_A07G: end of function") + 2;
    &src[start..end]
}

fn swap(src: &str, from: &str, to: &str) -> String {
    assert_eq!(src.matches(from).count(), 1, "SKY259_A07G: text changed: {from}");
    src.replacen(from, to, 1)
}

fn build(src: &str, table: &[u16], mark: bool) -> String {
    assert_eq!(table.len(), WIDE * DEEP);
    assert!(!src.contains("a07g_"), "SKY259_A07G: applied twice");
    assert!(!src.contains("fn a01_ray("), "SKY259_A07G: A01 r1 replaces this ray, use one of the two");
    let relief = function(src, "relief_hit");
    for fact in FACTS {
        assert_eq!(relief.matches(fact).count(), 1, "SKY259_A07G: march changed: {fact}");
    }
    let relief = swap(&swap(relief, READ.0, READ.1), "fn relief_hit(", "fn a07g_relief(");
    let ray = swap(&swap(function(src, "scene_ray"), RAY.0, RAY.1), "fn scene_ray(", "fn a07g_ray(");
    let call = if mark { format!("{}\n{}", REFLECT.1, MARK.trim_end()) } else { REFLECT.1.to_owned() };
    let mut out = swap(src, REFLECT.0, &call);
    write!(out, "\nconst A07G_CEILINGS=array<u32,{}>(", table.len() / 2).unwrap();
    for pair in table.chunks_exact(2) {
        write!(out, "{}u,", pair[0] as u32 | (pair[1] as u32) << 16).unwrap();
    }
    write!(
        out,
        ");
fn a07g_ceiling(xz:vec2f)->f32{{
 let c=(xz+vec2f({x}.,{z}.))/{size}.;
 if any(c<vec2f(0.)) || any(c>=vec2f({WIDE}.,{DEEP}.)) {{return 1e9;}}
 let i=u32(c.x)+{WIDE}u*u32(c.y);
 return f32((A07G_CEILINGS[i>>1u]>>(16u*(i&1u)))&65535u);
}}
{relief}
{ray}
",
        x = 24576 - 16 * WEST,
        z = 24576 - 16 * NORTH,
        size = 16 * CELL,
    )
    .unwrap();
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn entries(src: &str) -> Vec<String> {
        let module = naga::front::wgsl::parse_str(src).unwrap();
        naga::valid::Validator::new(naga::valid::ValidationFlags::all(), naga::valid::Capabilities::empty())
            .validate(&module)
            .unwrap();
        module.entry_points.iter().map(|e| e.name.clone()).collect()
    }

    #[test]
    fn a07g_changes_one_call_and_every_mode_validates() {
        let scene = super::super::scene_source();
        for src in [scene.to_string(), super::super::pages::source(&scene)] {
            let new = source(&src);
            // Undo the one call. The original must then be a plain prefix.
            assert!(new.replacen(REFLECT.1, REFLECT.0, 1).starts_with(&src));
            for mode in [Mode::Live, Mode::Same, Mode::Fault, Mode::Mark, Mode::MarkFault] {
                assert_eq!(entries(&variant(&src, mode)), entries(&src), "{mode:?}");
            }
        }
    }

    #[test]
    fn a07g_ceilings_cover_every_post_a_sample_can_read() {
        let posts = lighting::heights();
        let table = ceilings(posts, NODES);
        for row in 0..DEEP * CELL {
            for col in 0..WIDE * CELL {
                let k = (NORTH + row) * NODES + WEST + col;
                let high = posts[k].max(posts[k + 1]).max(posts[k + NODES]).max(posts[k + NODES + 1]);
                assert!(table[row / CELL * WIDE + col / CELL] as f32 >= high.max(0.) + MARGIN);
            }
        }
    }

    #[test]
    fn a07g_a_summit_on_a_corner_raises_the_cells_around_it() {
        let mut posts = vec![-20.; NODES * NODES];
        posts[(NORTH + 2 * CELL) * NODES + WEST + 3 * CELL] = 100.;
        let table = ceilings(&posts, NODES);
        let raised: Vec<_> = (0..table.len()).filter(|&i| table[i] == 101).collect();
        assert_eq!(raised, [WIDE + 2, WIDE + 3, 2 * WIDE + 2, 2 * WIDE + 3]);
        assert!(table.iter().all(|&t| t == 101 || t == 1));
    }

    #[test]
    fn a07g_switch() {
        assert_eq!(mode(None), None);
        assert_eq!(mode(Some("1")), Some(Mode::Live));
        assert_eq!(mode(Some("mark-fault")), Some(Mode::MarkFault));
    }

    #[test]
    #[should_panic(expected = "unknown value")]
    fn a07g_unknown_value_is_refused() {
        mode(Some("yes"));
    }

    #[test]
    #[should_panic(expected = "march changed")]
    fn a07g_an_edited_march_is_refused() {
        source(&super::super::scene_source().replace("t=1.29*t+8.;", "t=1.31*t+8.;"));
    }

    #[test]
    #[should_panic(expected = "applied twice")]
    fn a07g_a_second_pass_is_refused() {
        source(&source(&super::super::scene_source()));
    }
}
