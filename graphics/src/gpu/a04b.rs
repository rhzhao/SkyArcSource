//! SKY259_A04B: sea reflection rays with fewer reads and no new resource.
//! Mac Dev only. Independent of A04 (r1); use one of the two, not both.
//!
//! No buffer, texture, binding or lookup table. Two parts, each exact:
//!
//! 1. Terrain plates. A march step of `relief_hit` can only hit if
//!    q.y < max(bed(q), 0). Eight axis-aligned rectangles with a height U are
//!    written into the shader as plain comparisons. All terrain inside a plate
//!    is <= U and U >= 0. At q.y >= U inside a plate the test is false whatever
//!    bed() returns, so its four texel reads are skipped. Outside the plates,
//!    and below U, the original read runs. That includes every shore and cliff
//!    a plate does not cover. Above the highest post a rising ray ends.
//! 2. City neighbours. In sunlit renderers `blocks[cell].w` already holds a
//!    height that is >= top + 9 m for the cell and its eight neighbours
//!    (reflection.rs, the n = 0 step of the sun corridor with overscan). If a
//!    rising ray is above it, the next cell cannot be entered below its top and
//!    its header is not read. Night and sunset store 0 there without meaning
//!    "empty", so this part is off without direct sun or without the bake.
//!
//! Step lengths, `prev`, refinement, shading and fades are the original text.
//! Only `sea_fs` uses the copies. Lakes, glass and the mirror are untouched.
//!
//! Plates come from the posts of the height texture, which are fixed for the
//! life of the process. If terrain ever changes at run time, rebuild this
//! module with the texture. City bounds are data and follow the buffer.
use crate::world::{lighting, NODES};
use std::fmt::Write;

const SIDE: usize = 256;
const CELL: i32 = 192;
const HALF: i32 = 24576;
/// Plates stay inside the original survey. Larger ones on the outer ocean
/// would win by area and never see a ray.
const RIM: usize = 43;
/// Height of the plate in metres, number of plates.
const LEVELS: [(u16, usize); 2] = [(0, 6), (400, 2)];
/// Metres above the highest post, for rounding in bed().
const MARGIN: f32 = 0.1;

const CALL: &str =
    "let hit=scene_ray(g.origin.xyz+s.p+vec3f(0.,.035,0.),rayRT,dist*.001,dist,true);";
const READ: &str = "    let y=bed(q.xz);\n    if q.y<max(y,0.) && (!water || y>p.y+.26) {";
const CITY_HEAD: &str = " var start=0.;\n for(var k=0;k<27;k++){";
const CITY_READ: &str = "   let h=blocks[u32(cell.x+cell.y*768)];\n";
const SEA_HEAD: &str = "@fragment fn sea_fs(s:Surface)->@location(0) vec4f{\n";
const SEA_END: &str = " return vec4f(mix(value,reflection*mirrorTint*sqrt(exposure)*mix(sqrt(sky_light),1.,blocked),factor),1.);\n}";

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) enum Mode {
    Off,
    /// The candidate.
    On,
    /// Both rays per pixel, coloured by the result. For evidence, not timing.
    Mark,
    /// Deliberate errors. FaultMark must show red.
    Fault,
    FaultMark,
}

/// SKY259_A04B = 1 | mark | fault | fault-mark. Read once per renderer.
pub(super) fn mode() -> Mode {
    if !cfg!(target_os = "macos") {
        return Mode::Off;
    }
    parse(std::env::var("SKY259_A04B").ok().as_deref())
}

fn parse(value: Option<&str>) -> Mode {
    match value {
        None => Mode::Off,
        Some("1") => Mode::On,
        Some("mark") => Mode::Mark,
        Some("fault") => Mode::Fault,
        Some("fault-mark") => Mode::FaultMark,
        Some(other) => panic!("SKY259_A04B: unknown value {other}"),
    }
}

/// The candidate, for the complete concatenated scene.
#[allow(dead_code)]
pub(super) fn source(src: &str) -> String {
    variant(src, Mode::On)
}

pub(super) fn variant(src: &str, mode: Mode) -> String {
    let (fault, mark) = match mode {
        Mode::Off => return src.to_owned(),
        Mode::On => (false, false),
        Mode::Mark => (false, true),
        Mode::Fault => (true, false),
        Mode::FaultMark => (true, true),
    };
    let posts = lighting::heights();
    let list = plates(&ceilings(posts, NODES));
    verify(posts, NODES, &list);
    let top = posts.iter().fold(0f32, |a, &h| a.max(h));
    build(src, &list, (top + MARGIN).ceil() as u32, fault, mark)
}

/// Corners in metres (x0, z0, x1, z1) and the height U.
#[derive(Clone, Copy, Debug, PartialEq)]
struct Plate {
    x: [i32; 2],
    z: [i32; 2],
    top: u16,
}

/// Whole metres per cell, never below 0. The span includes the shared border
/// posts and one more on each side.
fn ceilings(posts: &[f32], nodes: usize) -> Vec<u16> {
    let step = (nodes - 1) / SIDE;
    assert!(step * SIDE + 1 == nodes && posts.len() == nodes * nodes, "SKY259_A04B: height grid changed");
    let span = |i: usize| (i * step).saturating_sub(1)..((i + 1) * step + 2).min(nodes);
    let mut out = Vec::with_capacity(SIDE * SIDE);
    for j in 0..SIDE {
        for i in 0..SIDE {
            let mut top = -MARGIN;
            for row in span(j) {
                for &h in &posts[row * nodes..][span(i)] {
                    assert!(h.is_finite(), "SKY259_A04B: invalid height");
                    top = top.max(h);
                }
            }
            out.push((top + MARGIN).ceil() as u16);
        }
    }
    out
}

/// Largest rectangle of set cells: (x0, z0, x1, z1), ends exclusive.
fn largest(free: &[bool]) -> Option<[usize; 4]> {
    let mut run = [0usize; SIDE];
    let mut best = (0, [0; 4]);
    let mut stack: Vec<(usize, usize)> = Vec::new();
    for z in 0..SIDE {
        stack.clear();
        for x in 0..=SIDE {
            let height = if x < SIDE {
                run[x] = if free[z * SIDE + x] { run[x] + 1 } else { 0 };
                run[x]
            } else {
                0
            };
            let mut from = x;
            while let Some(&(left, h)) = stack.last().filter(|s| s.1 >= height) {
                stack.pop();
                from = left;
                if h * (x - left) > best.0 {
                    best = (h * (x - left), [left, z + 1 - h, x, z + 1]);
                }
            }
            stack.push((from, height));
        }
    }
    (best.0 > 0).then_some(best.1)
}

fn plates(tops: &[u16]) -> Vec<Plate> {
    let inner = |i: usize| (RIM..SIDE - RIM).contains(&i);
    let mut out = Vec::new();
    for (level, count) in LEVELS {
        let fits: Vec<bool> =
            (0..SIDE * SIDE).map(|i| tops[i] <= level && inner(i % SIDE) && inner(i / SIDE)).collect();
        let mut left = fits.clone();
        for _ in 0..count {
            let Some([mut x0, mut z0, mut x1, mut z1]) = largest(&left) else { break };
            // Grow over cells of earlier plates: fewer gaps, same guarantee.
            loop {
                let column = |x: usize| (z0..z1).all(|z| fits[z * SIDE + x]);
                if column(x0 - 1) { x0 -= 1; continue; }
                if column(x1) { x1 += 1; continue; }
                let row = |z: usize| (x0..x1).all(|x| fits[z * SIDE + x]);
                if row(z0 - 1) { z0 -= 1; continue; }
                if row(z1) { z1 += 1; continue; }
                break;
            }
            for z in z0..z1 {
                left[z * SIDE + x0..z * SIDE + x1].fill(false);
            }
            let metres = |i: usize| i as i32 * CELL - HALF;
            out.push(Plate { x: [metres(x0), metres(x1)], z: [metres(z0), metres(z1)], top: level });
        }
    }
    out
}

/// Independent of the search: scan every post a plate can touch.
fn verify(posts: &[f32], nodes: usize, list: &[Plate]) {
    let pitch = 2 * HALF / (nodes as i32 - 1);
    let span = |r: [i32; 2]| {
        ((r[0] + HALF) / pitch - 1).max(0) as usize..=((r[1] + HALF) / pitch + 1).min(nodes as i32 - 1) as usize
    };
    for p in list {
        for z in span(p.z) {
            for x in span(p.x) {
                let h = posts[z * nodes + x];
                assert!(h + 0.5 * MARGIN <= p.top as f32, "SKY259_A04B: {h} above {p:?}");
            }
        }
    }
}

fn function<'a>(src: &'a str, name: &str) -> &'a str {
    let head = format!("fn {name}(");
    assert_eq!(src.matches(&head).count(), 1, "SKY259_A04B: {name} changed");
    let start = src.find(&head).unwrap();
    let end = start + src[start..].find("\n}").expect("SKY259_A04B: end of function") + 2;
    &src[start..end]
}

fn swap(src: &str, from: &str, to: &str) -> String {
    assert_eq!(src.matches(from).count(), 1, "SKY259_A04B: text changed: {from}");
    src.replacen(from, to, 1)
}

/// `tally` lines exist only in the marked variants.
fn build(src: &str, list: &[Plate], top: u32, fault: bool, mark: bool) -> String {
    assert!(!src.contains("a04b_"), "SKY259_A04B: applied twice");
    let tally = |s: &'static str| if mark { s } else { "" };

    // Fault: the plates claim sea level for the whole map.
    let clear = if fault {
        "q.y>=0.".to_owned()
    } else {
        let mut s = "false".to_owned();
        for p in list {
            write!(
                s,
                "\n  | (all(q.xz>=vec2f({}.,{}.)) & all(q.xz<=vec2f({}.,{}.)) & (q.y>={}.))",
                p.x[0], p.z[0], p.x[1], p.z[1], p.top
            )
            .unwrap();
        }
        s
    };
    let gated = format!(
        "    if q.y>={top}. {{break;}}
    // max(y,0) is at most U in a plate, and U is never below 0.
    var y=-512.;
    if !a04b_clear(q) {{y=bed(q.xz);{}}}{}
    if q.y<max(y,0.) && (!water || y>p.y+.26) {{",
        tally("a04b_reads+=1.;"),
        tally("\n    a04b_steps+=1.;"),
    );
    let relief = swap(function(src, "relief_hit"), "fn relief_hit(", "fn a04b_relief_hit(");
    let relief = swap(&relief, READ, &gated);

    let city = swap(function(src, "city_query"), "fn city_query(", "fn a04b_city_query(");
    // Off without direct sun, with the 1 x 1 mask of the night bake, and for
    // falling rays: the bound then says nothing about the next cell.
    let city = swap(
        &city,
        CITY_HEAD,
        " var start=0.;
 let bounded=!no_direct_sun() && textureDimensions(ridge_mask,0).x>1u && ray.y>=0.;
 var skip=false;
 for(var k=0;k<27;k++){",
    );
    // Fault: a missing bound counts as empty, buildings get lost.
    let limit = if fault { "0." } else { "max(h.w-8.,0.)" };
    let city = swap(
        &city,
        CITY_READ,
        &format!(
            "   var h=vec4f(0.);{}
   if skip {{skip=false;}}
   else {{
     h=blocks[u32(cell.x+cell.y*768)];{}
     skip=bounded && p.y+ray.y*start>={limit};
   }}
",
            tally("\n   a04b_steps+=1.;"),
            tally("a04b_reads+=1.;"),
        ),
    );

    let scene = swap(function(src, "scene_ray"), "fn scene_ray(", "fn a04b_scene_ray(");
    let scene = swap(&scene, "let b=city_ray(p,r,limit);", "let b=a04b_city_query(p,r,limit,false);");
    let scene = swap(&scene, "hit=relief_hit(p,r,hit,water);", "hit=a04b_relief_hit(p,r,hit,water);");

    let call = CALL.replace("scene_ray(", "a04b_scene_ray(");
    let mut out = if mark {
        let both = format!("{call}\n    a04b_compare(hit,{});", &CALL["let hit=".len()..CALL.len() - 1]);
        // Rename the shader and wrap it. All its return paths stay intact.
        let out = swap(src, CALL, &both);
        assert_eq!(src.matches(SEA_END).count(), 1, "SKY259_A04B: text changed: end of sea_fs");
        swap(&out, SEA_HEAD, "fn a04b_sea(s:Surface)->vec4f{\n")
    } else {
        swap(src, CALL, &call)
    };
    write!(out, "\nfn a04b_clear(q:vec3f)->bool{{\n return {clear};\n}}\n{relief}\n{city}\n{scene}\n").unwrap();
    if mark {
        out.push_str(MARK);
    }
    out
}

/// Red: the rays disagree. Cyan: same hit. Green: same miss. Brightness rises
/// with the share of reads saved. Grey: sea without a scene ray.
const MARK: &str = "var<private> a04b_steps:f32=0.;
var<private> a04b_reads:f32=0.;
var<private> a04b_colour:vec3f=vec3f(.25);
fn a04b_compare(a:Bounce,b:Bounce){
 let gap=max(abs(a.rgb-b.rgb),vec3f(abs(a.weight-b.weight)));
 let wrong=abs(a.d-b.d)>max(.02,b.d*.00001) || max(gap.x,max(gap.y,gap.z))>.001;
 let saved=1.-a04b_reads/max(1.,a04b_steps);
 let same=select(vec3f(0.,1.,0.),vec3f(0.,.8,1.),b.weight>0.)*(.25+.75*saved);
 a04b_colour=select(same,vec3f(1.,0.,0.),wrong);
}
@fragment fn sea_fs(s:Surface)->@location(0) vec4f{
 let c=a04b_sea(s);
 return vec4f(mix(c.rgb,a04b_colour,.8),c.a);
}
";

#[cfg(test)]
mod tests {
    use super::*;

    const ALL: [Mode; 5] = [Mode::Off, Mode::On, Mode::Mark, Mode::Fault, Mode::FaultMark];

    fn validate(src: &str) -> naga::Module {
        let module = naga::front::wgsl::parse_str(src).unwrap();
        naga::valid::Validator::new(naga::valid::ValidationFlags::all(), naga::valid::Capabilities::empty())
            .validate(&module)
            .unwrap();
        module
    }

    #[test]
    fn every_variant_is_valid_and_keeps_the_entries() {
        let scene = super::super::scene_source();
        let entries = |m: &naga::Module| {
            let mut e: Vec<_> = m.entry_points.iter().map(|e| (e.stage, e.name.clone())).collect();
            e.sort_by(|a, b| a.1.cmp(&b.1));
            e
        };
        let first = entries(&validate(&scene));
        for mode in ALL {
            assert_eq!(entries(&validate(&variant(&scene, mode))), first, "{mode:?}");
        }
        assert_eq!(variant(&scene, Mode::Off), *scene);
    }

    #[test]
    fn only_the_sea_call_changes() {
        let scene = super::super::scene_source();
        let new = source(&scene);
        let undone = new.replacen("let hit=a04b_scene_ray(", "let hit=scene_ray(", 1);
        assert!(undone.starts_with(&*scene));
        assert_eq!(new.matches("a04b_scene_ray(").count(), 2);
        assert!(!new.contains("a04b_steps") && !new.contains("a04b_reads"));
    }

    #[test]
    fn plates_of_the_real_map_hold() {
        let posts = lighting::heights();
        let list = plates(&ceilings(posts, NODES));
        assert_eq!(list.len(), LEVELS.iter().map(|l| l.1).sum::<usize>());
        verify(posts, NODES, &list);
        eprintln!("SKY259_A04B plates {list:?}");
    }

    fn small() -> (usize, Vec<f32>) {
        let nodes = SIDE * 4 + 1;
        (nodes, vec![-20.; nodes * nodes])
    }

    #[test]
    fn a_stack_on_a_cell_corner_is_outside_every_low_plate() {
        let (nodes, mut posts) = small();
        posts[128 * 4 * nodes + 128 * 4] = 900.; // world (0, 0)
        let list = plates(&ceilings(&posts, nodes));
        verify(&posts, nodes, &list);
        assert!(!list.is_empty());
        for p in &list {
            assert!(p.x[0] > 0 || p.x[1] < 0 || p.z[0] > 0 || p.z[1] < 0, "{p:?}");
        }
    }

    #[test]
    #[should_panic(expected = "above Plate")]
    fn a_plate_over_a_new_stack_is_refused() {
        let (nodes, mut posts) = small();
        let list = plates(&ceilings(&posts, nodes));
        posts[128 * 4 * nodes + 128 * 4] = 900.;
        verify(&posts, nodes, &list);
    }

    // The property part 2 depends on, in the data the shader reads.
    #[test]
    fn the_sun_bound_covers_the_tops_of_all_neighbours() {
        const N: usize = 768;
        let bake = lighting::Bake::Sun(false);
        let mut city = crate::world::map_settlements(true, bake, Some(127));
        crate::world::kovik::districts(&mut city, drop);
        let grid = city.reflection_grid();
        let mut tall = 0;
        for z in 0..N {
            for x in 0..N {
                let top = grid[z * N + x][2];
                assert!((0. ..4086.).contains(&top));
                if top == 0. {
                    continue;
                }
                tall += 1;
                for v in z.saturating_sub(1)..=(z + 1).min(N - 1) {
                    for u in x.saturating_sub(1)..=(x + 1).min(N - 1) {
                        assert!(grid[v * N + u][3] >= top + 9., "{x} {z} -> {u} {v}");
                    }
                }
            }
        }
        assert!(tall > 100);
    }

    #[test]
    fn switch_values() {
        assert_eq!(parse(None), Mode::Off);
        assert_eq!(["1", "mark", "fault", "fault-mark"].map(|v| parse(Some(v))), ALL[1..]);
    }

    #[test]
    #[should_panic(expected = "unknown value")]
    fn a_misspelt_switch_is_refused() {
        parse(Some("marks"));
    }

    #[test]
    #[should_panic(expected = "text changed")]
    fn an_edited_march_is_refused() {
        source(&super::super::scene_source().replace("y>p.y+.26", "y>p.y+.30"));
    }

    #[test]
    #[should_panic(expected = "applied twice")]
    fn a_second_pass_is_refused() {
        source(&source(&super::super::scene_source()));
    }
}
