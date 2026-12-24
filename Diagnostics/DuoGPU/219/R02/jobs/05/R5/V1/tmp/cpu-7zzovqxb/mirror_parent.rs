//! J05-R3-01. Isolated CPU draft for the compact planar reflection only.
//! The caller supplies the depth rectangles just encoded, in submission order.
//! No main-view selection or last-frame mask enters this API.
use crate::world::{survey::mirror_runs, Tile, Vertex};
use glam::{Mat4, Vec3};
use std::ops::Range;
#[path = "c04mirror219.rs"]
mod c04;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Epoch {
    pub serial: u32,
    pub scene: u64,
    pub terrain: u64,
    pub water: u64,
    pub light: u64,
    pub material: u64,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Upload {
    pub page: usize,
    pub generation: u64,
    pub vertices: usize,
    pub indices: usize,
    pub vertex_bytes: u64,
    pub index_bytes: u64,
    pub width: u32,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Key {
    // Full is the default. Observe records proposals without omitting a draw.
    Full,
    Observe,
    WholeRuns, // retired, rejected by visit
}
impl Default for Key {
    fn default() -> Self {
        Self::Full
    }
}

pub struct Page {
    upload: Upload,
    boxes: c04::MirrorTable,
    gates: Vec<(usize, Range<u32>, [u32; 5])>,
}
fn gate(t: &Tile) -> (usize, Range<u32>, [u32; 5]) {
    let [x, y, z] = t.center.to_array();
    (
        t.id,
        t.far.clone(),
        [x, y, z, t.radius, t.reach].map(f32::to_bits),
    )
}
impl Page {
    pub fn build(
        u: Upload,
        vertices: &[Vertex],
        indices: &[u32],
        tiles: &[Tile],
        flags: &[bool],
    ) -> Option<Self> {
        if !(1..=22).contains(&u.page)
            || u.generation == 0
            || u.vertices == 0
            || u.indices == 0
            || u.width != if u.page == 3 { 2 } else { 4 }
            || (vertices.len() <= 65536) != (u.width == 2)
            || u.vertex_bytes != (vertices.len() as u64).checked_mul(24)?
            || u.index_bytes != (indices.len() as u64).checked_mul(u64::from(u.width))?
            || tiles.iter().any(|t| {
                !t.center.is_finite()
                    || !t.radius.is_finite()
                    || t.radius < 0.
                    || !(t.reach >= 0.)
                    || t.far.is_empty()
            })
        {
            return None;
        }
        let boxes = c04::mirror_table(vertices, indices, tiles, flags, u.generation).ok()?;
        let mut gates = Vec::new();
        gates.try_reserve_exact(tiles.len()).ok()?;
        gates.extend(tiles.iter().map(gate));
        Some(Self {
            upload: u,
            boxes,
            gates,
        })
    }
}

// Construct only at the original planar pass, after the covered draws. A
// rect enters encoded only when the corresponding instance was submitted.
pub struct Covered<'a> {
    pub epoch: Epoch,
    pub cover_inputs: [u64; 2], // terrain and water generations of this Cover
    pub rev: [f32; 16],
    pub origin: [f32; 4],
    pub local_eye: Vec3,
    pub size: [u32; 2],
    pub cutoff: f32,
    pub encoded: &'a [[f32; 4]],
    pub all_groups: bool,
    pub mask_enabled: bool,
}
pub struct View {
    epoch: Epoch,
    rev: [f32; 16],
    origin: [f32; 4],
    eye: Vec3,
    size: [u32; 2],
    cutoff: f32,
    kept: [u64; 48],
}
fn grid(x: f32, y: bool) -> Option<usize> {
    let n = if y { 48 } else { 64 };
    let v = ((if y { 1. - x } else { x + 1. }) * (n as f32 * 0.5)).round() as usize;
    let a = v as f32 * (2. / n as f32);
    (v <= n && x == if y { 1. - a } else { a - 1. }).then_some(v)
}
fn columns(left: usize, right: usize) -> u64 {
    (u64::MAX << left) & (u64::MAX >> (64 - right))
}
impl View {
    pub fn new(c: Covered<'_>) -> Option<Self> {
        let e = c.epoch;
        let m = Mat4::from_cols_array(&c.rev);
        let w = m.row(3).truncate();
        if e.serial == 0
            || !c04::valid_view(&c.rev, &c.origin)
            || !m.determinant().is_finite()
            || m.determinant().abs() < 1e-8
            || [e.scene, e.light, e.material, e.terrain, e.water].contains(&0)
            || c.cover_inputs != [e.terrain, e.water]
            || !c.mask_enabled
            || !c.all_groups
            || c.encoded.is_empty()
            || c.encoded.len() > 64 * 48
            || c.origin[3] != 1.
            || !c.origin.iter().all(|a| a.is_finite() && a.abs() <= 32768.)
            || !m.is_finite()
            || m.row(2).truncate() != Vec3::ZERO
            || c.rev[14] <= 0.
            || !(0.98..1.02).contains(&w.length_squared())
            || !c.local_eye.is_finite()
            || c.local_eye.length_squared() > 256. * 256.
            || c.local_eye.y + c.origin[1] < 64.
            || !(c.cutoff > 0.)
            || !(384..=1536).contains(&c.size[0])
            || !(192..=1536).contains(&c.size[1])
            || !c.rev.iter().all(|v| v.abs() <= 131072.)
        {
            return None;
        }
        let mut kept = [u64::MAX; 48];
        for &[x0, y1, x1, y0] in c.encoded {
            let (a, b, l, r) = (
                grid(y0, true)?,
                grid(y1, true)?,
                grid(x0, false)?,
                grid(x1, false)?,
            );
            if a == 0 || b >= 48 || a >= b || l >= r {
                return None;
            }
            let bits = columns(l, r);
            for row in &mut kept[a..b] {
                if *row & bits != bits {
                    return None;
                }
                *row &= !bits;
            }
        }
        Some(Self {
            epoch: e,
            rev: c.rev,
            origin: c.origin,
            eye: c.local_eye,
            size: c.size,
            cutoff: c.cutoff,
            kept,
        })
    }

    fn proof(&self, p: &c04::MirrorParent) -> Option<Reason> {
        // A discontinuous waterline or an underwater-only claim is never
        // sufficient. Prove the *entire* box, including clipped fragments.
        let b = p.full;
        if !c04::valid_box(&b) || p.tight != Some(b) {
            return None;
        }
        let mut lo = [f64::INFINITY; 2];
        let mut hi = [f64::NEG_INFINITY; 2];
        // Ratio extrema of an affine box with positive W are at its corners.
        // A uniform per-row error bound encloses interior points even if
        // the signs of the terms change. Metal raster Y is top-down.
        let mut error = [0f64; 4];
        for j in 0..4 {
            let mut mag = f64::from(self.rev[12 + j]).abs();
            for k in 0..3 {
                mag += f64::from(self.rev[4 * k + j]).abs()
                    * (f64::from(b[k].abs().max(b[k + 3].abs())) + f64::from(self.origin[k]).abs());
            }
            error[j] = mag * (32. * f64::from(f32::EPSILON)) + 1e-4;
        }
        for corner in 0..8 {
            let xyz: [f64; 3] = std::array::from_fn(|k| {
                f64::from(b[k + 3 * ((corner >> k) & 1)]) - f64::from(self.origin[k])
            });
            let mut h = [0.; 4];
            for j in 0..4 {
                h[j] = f64::from(self.rev[12 + j]);
                for k in 0..3 {
                    h[j] += xyz[k] * f64::from(self.rev[4 * k + j]);
                }
            }
            if !h.iter().all(|x| x.is_finite()) || h[3] - error[3] <= h[2] + error[2] + 1. {
                return None;
            }
            for k in 0..2 {
                let v = if k == 0 { h[k] } else { -h[k] };
                for denom in [h[3] - error[3], h[3] + error[3]] {
                    lo[k] = lo[k].min((v - error[k]) / denom);
                    hi[k] = hi[k].max((v + error[k]) / denom);
                }
            }
        }
        let mut cells = [[0usize; 2]; 2];
        for k in 0..2 {
            let guard = 4. / f64::from(self.size[k]);
            lo[k] -= guard;
            hi[k] += guard;
            if (hi[k] < -1. || lo[k] > 1.) && c04::outside(&self.rev, &self.origin, &b) != 0 {
                return Some(Reason::Side);
            }
            if lo[k] <= -1. || hi[k] >= 1. {
                return None;
            }
            let limit = [64, 48][k];
            let idx = |x: f64| ((x + 1.) * (limit as f64 * 0.5)).floor() as usize;
            cells[k] = [idx(lo[k]), idx(hi[k])];
            if cells[k][1] >= limit || cells[k][0] > cells[k][1] {
                return None;
            }
        }
        let [[x0, x1], [y0, y1]] = cells;
        let mask = columns(x0, x1 + 1);
        self.kept[y0..=y1]
            .iter()
            .all(|r| r & mask == 0)
            .then_some(Reason::Covered)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Reason {
    Side,
    Covered,
}
#[derive(Clone, Debug)]
pub struct Draw {
    pub dry: bool,
    pub ix: Range<u32>,
    pub parents: Range<usize>,
    pub proposal: bool,
    pub submit: bool,
    pub covered: usize,
}

// A single synchronous visitor. On Err no calls have been emitted and the
// caller must use the original reflected_runs. R5 never omits a draw.
// Key::WholeRuns is kept only to reject outdated callers explicitly.
pub fn visit(
    page: &Page,
    current: Upload,
    tiles: &[Tile],
    flags: &[bool],
    view: &View,
    now: Epoch,
    key: Key,
    mut emit: impl FnMut(Draw),
) -> Result<(), &'static str> {
    if view.epoch != now
        || key == Key::WholeRuns
        || current != page.upload
        || flags.len() != tiles.len()
        || !page.boxes.matches(tiles, current.generation)
        || !tiles.iter().zip(&page.gates).all(|(t, g)| gate(t) == *g)
        || !flags
            .iter()
            .zip(&page.boxes.parents)
            .all(|(&dry, b)| dry == b.dry)
    {
        return Err("stale mirror view, upload, tile or clip flag");
    }
    // Exactly planes(rev.vp), visible(sides,t) and range(t,0.18) from 221.
    let m = Mat4::from_cols_array(&view.rev).transpose();
    let w = m.w_axis;
    let sides = [w + m.x_axis, w - m.x_axis, w + m.y_axis, w - m.y_axis]
        .map(|p| p / p.truncate().length().max(1e-5));
    let origin = Vec3::from_slice(&view.origin);
    let absolute = origin + view.eye;
    let selected = |t: &Tile| {
        let c = t.center - origin;
        (c - view.eye).length_squared() <= (view.cutoff + t.radius).powi(2)
            && sides.iter().all(|p| p.dot(c.extend(1.)) >= -t.radius)
            && t.center.distance_squared(absolute) <= (t.reach * 0.18 + t.radius).powi(2)
    };
    // mirror_runs owns all run boundaries. Never feed it a culling predicate.
    let mut cursor = 0;
    mirror_runs(tiles, flags, selected, |dry, ix| {
        while tiles[cursor].far.start < ix.start {
            cursor += 1;
        }
        let start = cursor;
        while cursor < tiles.len() && tiles[cursor].far.end <= ix.end {
            cursor += 1;
        }
        let parents = start..cursor;
        let mut covered = 0;
        let proposal = key != Key::Full
            && current.page != 3
            && !parents.is_empty()
            && page.boxes.parents[parents.clone()]
                .iter()
                .all(|p| match view.proof(p) {
                    Some(Reason::Side) => true,
                    Some(Reason::Covered) => {
                        covered += 1;
                        true
                    }
                    None => false,
                });
        emit(Draw {
            dry,
            ix,
            parents,
            proposal,
            submit: true,
            covered: if proposal { covered } else { 0 },
        });
    });
    Ok(())
}
// Private fixture appended only to the CPU copy of mirror_parent.rs.
pub fn adversarial() {
    let epoch = Epoch {
        serial: 1,
        scene: 1,
        terrain: 1,
        water: 1,
        light: 1,
        material: 1,
    };
    let vp = Mat4::perspective_infinite_reverse_rh(std::f32::consts::FRAC_PI_2, 1., 0.55);
    let rev =
        vp * Mat4::from_translation(Vec3::Y * (-256.)) * Mat4::from_scale(Vec3::new(1., -1., 1.));
    let mask = |a: usize, b: usize| {
        [
            a as f32 / 32. - 1.,
            1. - 38. * (2. / 48.),
            b as f32 / 32. - 1.,
            1. - 10. * (2. / 48.),
        ]
    };
    let whole = [mask(16, 48)];
    let gap = [mask(16, 32), mask(33, 48)];
    let context = Covered {
        epoch,
        cover_inputs: [1, 1],
        rev: rev.to_cols_array(),
        origin: [0., 128., 0., 1.],
        local_eye: Vec3::ZERO,
        size: [768, 541],
        cutoff: f32::INFINITY,
        encoded: &whole,
        all_groups: true,
        mask_enabled: true,
    };
    let v = View::new(Covered { ..context }).unwrap();
    let slit = View::new(Covered {
        encoded: &gap,
        ..context
    })
    .unwrap();
    let p = |b| c04::MirrorParent {
        full: b,
        tight: Some(b),
        dry: true,
    };
    let b = p([-2., 125., -2050., 2., 131., -2046.]);
    assert_eq!(v.proof(&b), Some(Reason::Covered));
    assert_eq!(slit.proof(&b), None);
    assert_eq!(v.proof(&p([-1., 121., -10., 1., 124., -0.55])), None);
    assert_eq!(v.proof(&p([-1., 121., -10., 1., 124., 1.])), None);
    assert_eq!(
        v.proof(&p([1022., 121., -2048., 1024., 124., -2048.])),
        None
    );
    assert_eq!(
        v.proof(&c04::MirrorParent {
            tight: None,
            dry: false,
            ..b.clone()
        }),
        None
    );
    assert!(View::new(Covered {
        encoded: &[mask(16, 39), mask(31, 40)],
        ..context
    })
    .is_none());
    assert!(View::new(Covered {
        encoded: &[[0.1, -0.2, 0.2, 0.9]],
        ..context
    })
    .is_none());
    for cutoff in [0., -1., f32::NAN, f32::NEG_INFINITY] {
        assert!(View::new(Covered { cutoff, ..context }).is_none());
    }
    let vertices: Vec<Vertex> = (0..65537)
        .map(|i| Vertex {
            p: [if i < 3 { 0. } else { 1600. }, 128., -2048.],
            part: 3.5,
            paint: [0.; 4],
        })
        .collect();
    let tiles: Vec<Tile> = (0..2)
        .map(|i| Tile {
            center: Vec3::new(0., 128., -2048.),
            radius: 1800.,
            reach: f32::INFINITY,
            id: i as usize,
            far: (i * 3..i * 3 + 3),
        })
        .collect();
    let u = Upload {
        page: 1,
        generation: 100,
        vertices: 1,
        indices: 2,
        vertex_bytes: 24 * 65537,
        index_bytes: 24,
        width: 4,
    };
    let page = Page::build(u, &vertices, &[0, 1, 2, 3, 4, 5], &tiles, &[true; 2]).unwrap();
    let mut calls = Vec::new();
    visit(
        &page,
        u,
        &tiles,
        &[true; 2],
        &v,
        epoch,
        Key::Observe,
        |d| calls.push(d),
    )
    .unwrap();
    assert_eq!(calls.len(), 1);
    assert_eq!(calls[0].ix, 0..6);
    assert!(calls[0].submit && !calls[0].proposal);
    // R5 observer retains both dry and clipped original parents, including
    // a page-3 u16 start that is not aligned as an isolated Metal draw.
    let short=Upload{page:3,width:2,index_bytes:12,vertex_bytes:24*6,..u};
    let indices=[0,1,2,3,4,5];
    let small=Page::build(short,&vertices[..6],&indices,&tiles,&[true,true]).unwrap();
    let mut retained=Vec::new();
    visit(&small,short,&tiles,&[true,true],&v,epoch,Key::Observe,|d| retained.push(d)).unwrap();
    assert_eq!(retained.len(),1);
    assert!(retained[0].submit && !retained[0].proposal && retained[0].ix==(0..6));
    assert!(visit(&small,short,&tiles,&[true,true],&v,epoch,Key::WholeRuns,|_|panic!()).is_err());
    for invalid in [Upload{indices:3,..short},Upload{generation:101,..short}] {
        assert!(visit(&small,invalid,&tiles,&[true,true],&v,epoch,Key::Observe,|_|panic!()).is_err());
    }
    assert!(visit(&small,short,&tiles,&[true,true],&v,Epoch{water:2,..epoch},Key::Observe,|_|panic!()).is_err());
    // Exercise both real odd offsets as synthetic clip boundaries. These
    // are ranges in the unchanged parent ledger, not isolated witness draws.
    let far=[0..44313,44313..48639,48639..48642];
    let odd: Vec<Tile>=far.iter().enumerate().map(|(id,ix)| Tile {
        center: Vec3::new(0.,128.,-2048.),radius:1800.,reach:f32::INFINITY,id,far:ix.clone()
    }).collect();
    let dry=[true,false,true];
    let index=vec![0u32;48642];
    let source=Upload{index_bytes:2*48642,..short};
    let page3=Page::build(source,&vertices[..6],&index,&odd,&dry).unwrap();
    for key in [Key::Full,Key::Observe] {
        let mut n=0;
        visit(&page3,source,&odd,&dry,&v,epoch,key,|d|{
            assert!(d.submit && !d.proposal && d.ix==far[n] && d.dry==dry[n]);
            n+=1;
        }).unwrap();
        assert_eq!(n,3);
    }
    assert!(visit(&page3,source,&odd,&[true;3],&v,epoch,Key::Observe,|_|panic!()).is_err());
    println!("synthetic u16 page 3 starts 44313/48639 and clip switches retained, stale clip rejected");
    let mut singular=context.rev;
    for j in 0..4 {singular[4*j]=singular[4*j+1];}
    assert!(View::new(Covered { rev:singular,..context }).is_none());
    assert!(v.proof(&p([1.,0.,0.,-1.,0.,0.])).is_none());
    assert!(v.proof(&p([0.,0.,0.,1.,f32::NAN,0.])).is_none());
    println!("page 3 retained, stale source/epoch and invalid matrix/box rejected, observation only");
    let mut stale = tiles;
    stale[0].id += 1;
    assert!(visit(
        &page,
        u,
        &stale,
        &[true; 2],
        &v,
        epoch,
        Key::Observe,
        |_| panic!()
    )
    .is_err());
    println!("gap, near tie, crossing, guard pixels, underwater, overlap, grid, invalid cutoff, mixed parent and stale ID PASS");
}
