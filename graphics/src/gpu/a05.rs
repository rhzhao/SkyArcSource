//! A05: lake reflection rays (surface part 7) skip samples that cannot hit.
//! Two arms, usable alone or together. Every pixel keeps its ray, and march
//! positions, hits, shading and fades come from the original functions.
//! - terrain: one ceiling read replaces the height evaluation (four posts)
//!   when the sample is above all ground around its 128 m cell.
//! - buildings: the grid walk stops once the rising ray is above every roof
//!   that the 1100 m city ray can reach.
//! Lake functions are derived from the scene text. The sea, urban river, glass
//! and planar mirror keep the original ones. Ceilings are built with the
//! renderer, from the posts and roofs that this renderer uploads. Editing
//! either in place requires `heights` again, in the same frame.
//! An arm without ceilings reads 1e9 and does all the original work.

const NODES: usize = 3073;
const CELL: usize = 8; // posts, 128 m
const SIDE: usize = 384;
const STRIPS: usize = 8; // ceiling rows side by side in one texture row
const ROWS: usize = SIDE / STRIPS;
const BLOCKS: usize = 768; // 64 m city cells
const REACH: usize = 9; // cells, 1152 m
// The shader may round a sample on a cell edge into either cell.
const RING: usize = 1; // posts
const MARGIN: f32 = 0.05;
const OPEN: f32 = 1e9;

type Edits = &'static [(&'static str, &'static str)];
const TERRAIN: Edits = &[
    ("fn relief_hit(p:vec3f,r:vec3f,best:Bounce,water:bool)", "fn lake_relief(p:vec3f,r:vec3f,best:Bounce)"),
    (" if r.y>.78 ||", " let water=true;\n if r.y>.78 ||"),
    ("    let y=bed(q.xz);", "    var y=-1e6;\n    if q.y<lake_ceiling(q.xz,0) {y=bed(q.xz);}"),
];
const BUILDINGS: Edits = &[
    ("fn city_query(p:vec3f,ray:vec3f,limit:f32,shadow:bool)", "fn lake_city(p:vec3f,ray:vec3f,limit:f32)"),
    (" var start=0.;", " var start=0.;\n let shadow=false;\n let roof=lake_ceiling(p.xz,1);"),
    ("|| start>=hit.d {", "|| start>=hit.d || p.y+ray.y*start>=roof {"),
];
const RAY: Edits = &[
    ("fn scene_ray(p:vec3f,r:vec3f,fp:f32,dist:f32,water:bool)", "fn lake_ray(p:vec3f,r:vec3f,fp:f32,dist:f32)"),
    ("if !water || abs(p.z)<7750. {", "if abs(p.z)<7750. {"),
    ("relief_hit(p,r,hit,water)", "relief_hit(p,r,hit,true)"),
];
const RAY_TERRAIN: Edits = &[("relief_hit(p,r,hit,true)", "lake_relief(p,r,hit)")];
const RAY_BUILDINGS: Edits = &[("city_ray(p,r,limit)", "lake_city(p,r,limit)")];
const RADIANCE: Edits = &[
    ("fn water_radiance(", "fn lake_radiance("),
    ("scene_ray(p+vec3f(0.,.04,0.),r,dist*.001,dist,true)", "lake_ray(p+vec3f(0.,.04,0.),r,dist*.001,dist)"),
];
const CALL: Edits = &[("    let shore=water_radiance(p,mirror_ray,dist)*exposure;", "    let shore=lake_radiance(p,mirror_ray,dist)*exposure;")];
const HELPER: &str = "
// Layer 0: highest ground around the 128 m cell, never below sea level.
// Layer 1: highest roof within reach of a city ray from this cell.
fn lake_ceiling(xz:vec2f,layer:i32)->f32{
 let size=vec2i(textureDimensions(height_tex,0));
 if size.y<=size.x {return 1e9;}
 let edge=f32(size.x-1);
 let c=vec2i(clamp(xz*(edge/49152.)+.5*edge,vec2f(0.),vec2f(edge-.001)))/8;
 return textureLoad(height_tex,vec2i(c.x+384*(c.y%8),size.x+48*layer+c.y/8),0).r;
}
";

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) struct Arms {
    pub(super) terrain: bool,
    pub(super) buildings: bool,
}
impl Arms {
    /// SKY259_A05 selects both arms, _TERRAIN or _BUILDINGS only that one.
    /// Read while a renderer is built, never per frame.
    pub(super) fn from_env() -> Self {
        let on = |key| std::env::var_os(key).is_some();
        let both = on("SKY259_A05");
        Self { terrain: both || on("SKY259_A05_TERRAIN"), buildings: both || on("SKY259_A05_BUILDINGS") }
    }
    pub(super) fn any(self) -> bool {
        self.terrain || self.buildings
    }
    /// Complete scene text in and out. Apply before `pages::source`.
    pub(super) fn source(self, src: &str) -> String {
        if !self.any() {
            return src.to_owned();
        }
        let mut out = edit(src, CALL);
        let mut ray = derive(src, "scene_ray", RAY);
        out += HELPER;
        if self.terrain {
            out += &derive(src, "relief_hit", TERRAIN);
            ray = edit(&ray, RAY_TERRAIN);
        }
        if self.buildings {
            out += &derive(src, "city_query", BUILDINGS);
            ray = edit(&ray, RAY_BUILDINGS);
        }
        out + &ray + &derive(src, "water_radiance", RADIANCE)
    }
    /// Survey posts, then both ceiling layers at the same row length.
    /// `grid` is `Mesh::reflection_grid`. An unused layer stays open.
    pub(super) fn heights(self, posts: &[f32], grid: &[[f32; 4]]) -> Vec<f32> {
        assert_eq!(posts.len(), NODES * NODES);
        let mut out = Vec::with_capacity(NODES * (NODES + 2 * ROWS));
        out.extend_from_slice(posts);
        out.resize(NODES * (NODES + 2 * ROWS), OPEN);
        if self.terrain {
            for z in 0..SIDE {
                for x in 0..SIDE {
                    out[slot(0, x, z)] = ground(posts, x, z, RING);
                }
            }
        }
        if self.buildings {
            for (i, top) in roofs(grid, REACH).into_iter().enumerate() {
                out[slot(1, i % SIDE, i / SIDE)] = top + MARGIN;
            }
        }
        #[cfg(test)]
        control(&mut out[NODES * NODES..]);
        out
    }
}
#[allow(dead_code)]
pub(super) fn source(src: &str) -> String {
    Arms { terrain: true, buildings: true }.source(src)
}

fn edit(text: &str, edits: Edits) -> String {
    edits.iter().fold(text.to_owned(), |text, (from, to)| {
        assert_eq!(text.matches(from).count(), 1, "A05 anchor changed: {from}");
        text.replacen(from, to, 1)
    })
}
fn derive(src: &str, name: &str, edits: Edits) -> String {
    let head = format!("\nfn {name}(");
    assert_eq!(src.matches(&head).count(), 1, "A05: {name}");
    let start = src.find(&head).unwrap();
    let end = start + src[start..].find("\n}").unwrap() + 2;
    edit(&src[start..end], edits) + "\n"
}
fn slot(layer: usize, x: usize, z: usize) -> usize {
    (NODES + ROWS * layer + z / STRIPS) * NODES + x + SIDE * (z % STRIPS)
}
/// A ray below sea level can hit where the bed is negative as well, because the
/// march compares with max(bed, 0). The ceiling therefore starts at zero.
fn ground(posts: &[f32], x: usize, z: usize, ring: usize) -> f32 {
    let span = |c: usize| (c * CELL).saturating_sub(ring)..=((c + 1) * CELL + ring).min(NODES - 1);
    let mut top = 0f32;
    for row in span(z) {
        let (a, b) = (row * NODES + span(x).start(), row * NODES + span(x).end());
        top = posts[a..=b].iter().copied().fold(top, f32::max);
    }
    top + MARGIN
}
/// Cell headers start at zero too, so roofs below sea level need no exception.
fn roofs(grid: &[[f32; 4]], reach: usize) -> Vec<f32> {
    let mut near = vec![0f32; SIDE * SIDE];
    for (i, h) in grid[..BLOCKS * BLOCKS].iter().enumerate() {
        let at = i / BLOCKS / 2 * SIDE + i % BLOCKS / 2;
        near[at] = near[at].max(h[2]);
    }
    for step in [1, SIDE] {
        let src = near.clone();
        for (i, top) in near.iter_mut().enumerate() {
            let k = i / step % SIDE;
            let line = i - k * step;
            for n in k.saturating_sub(reach)..=(k + reach).min(SIDE - 1) {
                *top = top.max(src[line + n * step]);
            }
        }
    }
    near
}

/// Controls for the active arms. Test builds only. The shader, texture size
/// and bindings stay those of the candidate, only ceiling values change.
/// SKY259_A05_DATA=open: nothing is skipped, the image must match.
/// low: ceilings 60 m too low. miss: no reflected ground or buildings.
/// Both faults must show wherever the original reflects such an object.
#[cfg(test)]
fn control(ceilings: &mut [f32]) {
    let Some(mode) = std::env::var_os("SKY259_A05_DATA") else { return };
    for h in ceilings.iter_mut().filter(|h| **h < OPEN) {
        *h = match mode.to_str().unwrap() {
            "open" => OPEN,
            "low" => *h - 60.,
            "miss" => -OPEN,
            other => panic!("unknown SKY259_A05_DATA {other}"),
        };
    }
}

#[test]
fn a05_arms_validate_alone_and_together() {
    let scene = super::SCENE;
    let arms = |terrain, buildings| Arms { terrain, buildings };
    assert_eq!(arms(false, false).source(scene), scene);
    for (arm, relief, city) in [(arms(true, false), 1, 0), (arms(false, true), 0, 1), (arms(true, true), 1, 1)] {
        let text = arm.source(scene);
        assert_eq!(text.matches("fn lake_relief(").count(), relief);
        assert_eq!(text.matches("fn lake_city(").count(), city);
        // One changed call. All other scene text stays, new functions follow.
        assert!(text.replacen(CALL[0].1, CALL[0].0, 1).starts_with(scene));
        for src in [super::pages::source(&text), text] {
            let module = naga::front::wgsl::parse_str(&src).unwrap();
            naga::valid::Validator::new(naga::valid::ValidationFlags::all(), naga::valid::Capabilities::empty())
                .validate(&module)
                .unwrap();
        }
    }
}

#[test]
fn a05_ground_ceiling_covers_real_posts_and_negative_beds() {
    let posts = super::world::lighting::heights();
    assert!(posts.iter().all(|h| h.is_finite() && *h < 5000.));
    let mut tight = 0;
    for z in 0..SIDE {
        for x in 0..SIDE {
            let top = ground(posts, x, z, RING);
            // Every post of the cell, its far edges and one post around it.
            for row in (z * CELL).saturating_sub(1)..=(z * CELL + CELL + 1).min(NODES - 1) {
                for col in (x * CELL).saturating_sub(1)..=(x * CELL + CELL + 1).min(NODES - 1) {
                    let h = posts[row * NODES + col].max(0.);
                    assert!(top > h);
                    tight += usize::from(top - h < 2. * MARGIN);
                }
            }
        }
    }
    assert!(tight > 0);
    let mut sea = vec![-30f32; NODES * NODES];
    assert_eq!(ground(&sea, 5, 5, RING), MARGIN);
    // A cliff one post outside the cell counts only with the ring.
    sea[(5 * CELL + 3) * NODES + 6 * CELL + 1] = 300.;
    assert!(ground(&sea, 5, 5, RING) > 300. && ground(&sea, 5, 5, 0) < 1.);
}

#[test]
fn a05_roof_ceiling_covers_every_reachable_cell() {
    let blocks = [(0, 0, 40.), (767, 767, 90.), (400, 360, 310.), (401, 372, 120.)];
    let mut grid = vec![[0f32; 4]; BLOCKS * BLOCKS];
    for (x, z, top) in blocks {
        grid[z * BLOCKS + x][2] = top;
    }
    let covered = |near: &[f32]| {
        (0..SIDE * SIDE).all(|c| {
            let gap = |a: usize, b: usize| {
                let (a, b) = (a as f32 * 128., b as f32 * 64.);
                (b - a - 128.).max(a - b - 64.).max(0.)
            };
            blocks.iter().all(|&(x, z, top)| gap(c % SIDE, x).hypot(gap(c / SIDE, z)) > 1100. || near[c] >= top)
        })
    };
    assert!(covered(&roofs(&grid, REACH)));
    assert!(!covered(&roofs(&grid, REACH - 2)), "a short window must be noticed");
}
