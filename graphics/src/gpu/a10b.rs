//! SKY259_A10B: end the software city walk once no later cell can matter.
//!
//! `city_query` visits up to 27 cells of 64 m. Two bounds per start area
//! (12 x 12 cells) and walk quadrant cover every cell such a walk can reach:
//! - top: highest roof. The rest of the ray stays at or above it, so every later
//!   cell would fail the existing height test. Rising and falling rays.
//! - base: lowest underside less 1 m. A falling ray is already below it, so any
//!   box still ahead was passed earlier, in a cell that also lists this box.
//!   That last step needs `reflection_grid` to list a box beyond its own
//!   footprint (7 m today). `city_oracle` tests this on the real city.
//! Rays, cell order, box tests, ties and distances stay.
//!
//! 64 x 64 areas x 4 quadrants fill the free .xy of the last 128 x 128 records
//! (.zw is the paving mask). The buffer does not grow. The bounds come from the
//! grid being uploaded and must be written again whenever that grid changes.
//!
//! design3: shader text and candidate values as in r2/r3. New are the fault
//! modes for each bound and `validate`.

pub(super) const SIDE: usize = 768;
const AREA: usize = 12;
const AREAS: usize = SIDE / AREA;
pub(super) const TAIL: usize = 4 * AREAS * AREAS;
/// Cell changes after the first of the 27 cells.
const MOVES: usize = 26;
const NONE: f32 = 1e9;

const HEAD: &str = "fn city_query(p:vec3f,ray:vec3f,limit:f32,shadow:bool)->CityHit{\n";
const LID: &str = "// x: end when the rest of the ray is above this. y: end when below it.
// Without a table (zeros) neither bound applies.
fn city_lid(cell:vec2i,step:vec2i)->vec2f{
 let c=clamp(cell,vec2i(0),vec2i(767))/vec2i(12);
 let quadrant=select(0,1,step.x>0)+select(0,2,step.y>0);
 let v=blocks[arrayLength(&blocks)-16384u+u32(4*(c.x+64*c.y)+quadrant)].xy;
 return select(vec2f(1e9,-1e9),v,v.x>v.y);
}
";
const NEXT: &str = " var next=delta*select(fract(uv),1.-fract(uv),step>vec2i(0));\n";
const LOAD: &str = " let lid=city_lid(cell,step);
 let base=select(-1e9,lid.y,ray.y<0.);
";
const STOP: &str = "   if any(cell<vec2i(0)) || any(cell>=vec2i(768)) || start>=hit.d { break; }\n";
const GATE: &str = "   if p.y+min(ray.y*start,ray.y*hit.d)>=lid.x || p.y+ray.y*start<base { break; }\n";

/// Takes the complete scene and only edits `city_query`. Run it after A05, which
/// copies that function for the lakes and must copy it without these bounds.
/// The text is the same for every mode: modes differ in the table alone.
pub(super) fn source(src: &str) -> String {
    assert_eq!(src.matches(HEAD).count(), 1, "SKY259_A10B: city_query changed");
    assert!(!src.contains("fn city_lid("), "SKY259_A10B: applied twice");
    let start = src.find(HEAD).unwrap();
    let end = start + src[start..].find("\n}").unwrap();
    let mut body = src[start..end].to_owned();
    for (anchor, extra) in [(NEXT, LOAD), (STOP, GATE)] {
        assert_eq!(body.matches(anchor).count(), 1, "SKY259_A10B: city_query changed: {anchor}");
        body = body.replacen(anchor, &format!("{anchor}{extra}"), 1);
    }
    format!("{}{LID}{body}{}", &src[..start], &src[end..])
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(super) enum Mode {
    Both,
    Top,
    Base,
    /// Null control: candidate shader, no table. Image as original.
    Empty,
    /// Fault: roofs 40 m too low.
    Wrong,
    /// Fault: undersides 40 m too high. Only falling rays notice.
    WrongBase,
    /// Gross fault: every walk ends at once. No city shadow or reflection is
    /// left. An image that survives this does not exercise `city_query`.
    Miss,
}

/// What the proofs of A10 and A10B take for granted about the uploaded grid.
/// `reflection::import` copies axes from the asset without normalising them.
pub(super) fn validate(grid: &[[f32; 4]]) {
    for i in 0..SIDE * SIDE {
        let [first, count, top, _] = grid[i];
        assert!(first.is_finite() && count >= 0. && count.is_finite() && top.is_finite(), "SKY259: cell {i}");
        for j in 0..count as usize {
            let at = first as usize + 3 * j;
            assert!(at >= SIDE * SIDE && at + 3 <= grid.len(), "SKY259: box outside the records, cell {i}");
            let ([x, y, z, u], [w, h, d, v]) = (grid[at], grid[at + 1]);
            assert!([x, y, z, u, w, h, d, v].iter().all(|f| f.is_finite()), "SKY259: box not finite, cell {i}");
            assert!(w >= 0. && h >= 0. && d >= 0., "SKY259: negative extent, cell {i}");
            assert!((u * u + v * v - 1.).abs() < 1e-3, "SKY259: axis not of unit length, cell {i}: {u} {v}");
            assert!(y + h <= top, "SKY259: roof above its cell header, cell {i}");
        }
    }
}

/// `grid` is the output of `Mesh::reflection_grid` up to its last `TAIL` records,
/// `tail` those records. Writes .xy of the tail and nothing else.
pub(super) fn bounds(grid: &[[f32; 4]], tail: &mut [[f32; 4]], mode: Mode) {
    assert!(grid.len() >= SIDE * SIDE && tail.len() == TAIL, "SKY259_A10B: grid layout changed");
    assert!(tail.iter().all(|v| v[0] == 0. && v[1] == 0.),
        "SKY259_A10B: the free channels of the paving grid are in use");
    if mode == Mode::Empty {
        return;
    }
    let mut own = vec![[-NONE, NONE]; AREAS * AREAS];
    for i in 0..SIDE * SIDE {
        let [first, count, top, _] = grid[i];
        // The fraction of count holds the street lamps.
        for j in 0..count as usize {
            let at = first as usize + 3 * j;
            let bottom = grid[at][1] - grid[at + 1][1];
            let area = &mut own[i / SIDE / AREA * AREAS + i % SIDE / AREA];
            // The header, not the box: it is what the shader compares.
            *area = [area[0].max(top), area[1].min(bottom)];
        }
    }
    // Fewest moves from anywhere in an area to one `n` areas further on.
    let moves = |n: usize| (n * AREA).saturating_sub(AREA - 1);
    let ahead = |a: usize, n: usize, up: bool| {
        if up { Some(a + n).filter(|&b| b < AREAS) } else { a.checked_sub(n) }
    };
    for z in 0..AREAS {
        for x in 0..AREAS {
            for quadrant in 0..4 {
                let [mut top, mut base] = [-NONE, NONE];
                for dz in (0..AREAS).take_while(|&n| moves(n) <= MOVES) {
                    for dx in (0..AREAS).take_while(|&n| moves(n) + moves(dz) <= MOVES) {
                        let Some(u) = ahead(x, dx, quadrant & 1 != 0) else { break };
                        let Some(v) = ahead(z, dz, quadrant & 2 != 0) else { break };
                        let area = own[v * AREAS + u];
                        top = top.max(area[0]);
                        base = base.min(area[1]);
                    }
                }
                // No box in reach: end at once. Always top > base, zeros mean unset.
                let (mut top, mut base) =
                    if base == NONE { (-NONE, -2. * NONE) } else { (top + 0.05, base - 1.) };
                match mode {
                    Mode::Top => base = -2. * NONE,
                    Mode::Base => top = NONE,
                    // Faults keep top > base, or the shader would drop both bounds.
                    Mode::Wrong => (top, base) = ((top - 40.).max(-NONE), -2. * NONE),
                    Mode::WrongBase => (top, base) = (NONE, (base + 40.).max(-2. * NONE)),
                    Mode::Miss => (top, base) = (-NONE, -2. * NONE),
                    Mode::Both | Mode::Empty => {}
                }
                let slot = &mut tail[4 * (z * AREAS + x) + quadrant];
                slot[0] = top;
                slot[1] = base;
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // Boxes: (cell x, cell z, centre y, half height).
    fn city(boxes: &[(usize, usize, f32, f32)]) -> Vec<[f32; 4]> {
        let mut grid = vec![[0.; 4]; SIDE * SIDE];
        for &(x, z, y, h) in boxes {
            let first = grid.len() as f32;
            // A quarter stands for 64 lamps and must not count as a box.
            grid[z * SIDE + x] = [first, 1.25, y + h, 0.];
            grid.extend([[0., y, 0., 1.], [5., h, 5., 0.], [1.; 4]]);
        }
        grid.resize(grid.len() + TAIL, [0., 0., 7., 9.]);
        grid
    }
    fn fill(grid: &mut [[f32; 4]], mode: Mode) {
        let (city, tail) = grid.split_at_mut(grid.len() - TAIL);
        validate(city);
        bounds(city, tail, mode);
    }
    fn read(grid: &[[f32; 4]], x: usize, z: usize, quadrant: usize) -> [f32; 2] {
        let v = grid[grid.len() - TAIL + 4 * (z / AREA * AREAS + x / AREA) + quadrant];
        assert_eq!(v[2..], [7., 9.]);
        [v[0], v[1]]
    }

    #[test]
    fn a10b_bounds_cover_every_reachable_cell() {
        let (bx, bz) = (400usize, 300usize);
        let mut grid = city(&[(bx, bz, 50., 30.)]);
        fill(&mut grid, Mode::Both);
        for z in bz - 40..bz + 41 {
            for x in bx - 40..bx + 41 {
                if x.abs_diff(bx) + z.abs_diff(bz) > MOVES {
                    continue;
                }
                for quadrant in 0..4 {
                    let toward = |a: usize, b: usize, up: bool| a == b || (b > a) == up;
                    if toward(x, bx, quadrant & 1 != 0) && toward(z, bz, quadrant & 2 != 0) {
                        assert_eq!(read(&grid, x, z, quadrant), [80.05, 19.], "{x} {z} {quadrant}");
                    }
                }
            }
        }
        assert_eq!(read(&grid, bx + 24, bz, 1), [-NONE, -2. * NONE]);
    }

    #[test]
    fn a10b_modes_touch_only_their_bound() {
        let value = |mode| {
            let mut grid = city(&[(400, 300, 50., 30.), (0, 0, 10., 5.), (767, 767, 90., 5.)]);
            fill(&mut grid, mode);
            if mode != Mode::Empty {
                assert!(grid[grid.len() - TAIL..].iter().all(|v| v[0] > v[1]), "{mode:?} would read as unset");
            }
            read(&grid, 400, 300, 0)
        };
        let off = -2. * NONE;
        assert_eq!(value(Mode::Both), [80.05, 19.]);
        assert_eq!(value(Mode::Top), [80.05, off]);
        assert_eq!(value(Mode::Base), [NONE, 19.]);
        assert_eq!(value(Mode::Empty), [0., 0.]);
        assert_eq!(value(Mode::Wrong)[1], off);
        assert!((value(Mode::Wrong)[0] - 40.05).abs() < 1e-3);
        assert_eq!(value(Mode::WrongBase), [NONE, 59.]);
        assert_eq!(value(Mode::Miss), [-NONE, off]);
    }

    #[test]
    #[should_panic(expected = "in use")]
    fn a10b_refuses_a_used_channel() {
        let mut grid = city(&[]);
        fill(&mut grid, Mode::Both);
        fill(&mut grid, Mode::Both);
    }

    #[test]
    #[should_panic(expected = "unit length")]
    fn a10b_validate_refuses_a_scaled_axis() {
        let mut grid = city(&[(400, 300, 50., 30.)]);
        grid[SIDE * SIDE][3] = 0.98;
        validate(&grid);
    }

    #[test]
    #[should_panic(expected = "above its cell header")]
    fn a10b_validate_refuses_a_stale_header() {
        let mut grid = city(&[(400, 300, 50., 30.)]);
        grid[SIDE * SIDE][1] += 1.;
        validate(&grid);
    }

    // The reader is text, the writer is Rust. Tie both to the same constants.
    #[test]
    fn a10b_reader_uses_the_writer_layout() {
        assert!(LID.contains(&format!("vec2i({}))/vec2i({AREA});", SIDE - 1)));
        assert!(LID.contains(&format!("arrayLength(&blocks)-{TAIL}u+u32(4*(c.x+{AREAS}*c.y)+quadrant)")));
        // MOVES must follow the loop length of the scene.
        let scene = super::super::SCENE;
        let body = &scene[scene.find(HEAD).unwrap()..];
        assert!(body[..body.find("\n}").unwrap()].contains(&format!("for(var k=0;k<{};k++)", MOVES + 1)));
    }

    #[test]
    fn a10b_only_adds_text() {
        let scene = super::super::SCENE;
        let new = source(scene);
        assert_eq!(new.replacen(LID, "", 1).replacen(LOAD, "", 1).replacen(GATE, "", 1), scene);
    }

    #[test]
    #[should_panic(expected = "applied twice")]
    fn a10b_refuses_a_second_pass() {
        source(&source(super::super::SCENE));
    }
}
