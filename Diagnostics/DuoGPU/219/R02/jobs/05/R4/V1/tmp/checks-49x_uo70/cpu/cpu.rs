// CPU unit fixture. Extracts run the real insertions against a recording
// encoder; there is no Metal library, device, application or thread pool.
#![allow(dead_code)]
extern crate self as sky_world;
pub mod kovik;
use std::cell::{Cell, RefCell};
use std::ops::Range;

mod world {
    use super::*;
    #[derive(Clone, Debug)]
    pub struct Vertex {
        pub p: [f32; 3],
        pub part: f32,
        pub paint: [f32; 4],
    }
    #[derive(Clone, Debug)]
    pub struct Center(pub [f32; 3]);
    impl Center {
        pub fn to_array(&self) -> [f32; 3] {
            self.0
        }
    }
    #[derive(Clone, Debug)]
    pub struct Tile {
        pub center: Center,
        pub radius: f32,
        pub reach: f32,
        pub id: usize,
        pub far: Range<u32>,
        pub visible: bool,
        pub detail: bool,
    }
    #[derive(Default, Clone)]
    pub struct Mesh {
        pub vertices: Vec<Vertex>,
        pub indices: Vec<u32>,
        pub scenery: Vec<Tile>,
        pub tiles: Vec<Tile>,
        pub glass_start: u32,
        pub cut: u32,
        pub casters: Range<u32>,
    }
    impl Mesh {
        pub fn blocks(&mut self, x: f32, y: f32, z: f32, n: usize) {
            for _ in 0..n {
                let a = self.vertices.len() as u32;
                for (dx, dy) in [(0., 0.), (1., 0.), (1., 1.), (0., 1.)] {
                    self.vertices.push(Vertex {
                        p: [x + dx, 100. + y + dy, z],
                        part: 3.5,
                        paint: [0., 0., 0., 33.],
                    });
                }
                self.indices.extend([a, a + 1, a + 2, a, a + 2, a + 3]);
            }
        }
        pub fn parent(&mut self, visible: bool, detail: bool) {
            let start = self.scenery.last().map_or(0, |t| t.far.end);
            self.scenery.push(Tile {
                center: Center([0., 0., 0.]),
                radius: 128.,
                reach: f32::INFINITY,
                id: self.scenery.len(),
                far: start..self.indices.len() as u32,
                visible,
                detail,
            });
        }
    }
}
use world::{Mesh, Tile, Vertex};

mod lab218 {
    use super::*;
    #[derive(PartialEq, Copy, Clone)]
    pub enum Arm {
        A,
        VS,
        VO,
        V,
        G,
    }
    thread_local! { pub static ARM: Cell<Arm> = const {Cell::new(Arm::A)}; }
    pub fn arm() -> Arm {
        ARM.with(Cell::get)
    }
    #[derive(Default, Clone, Copy, Debug, Eq, PartialEq)]
    pub struct Stats {
        pub batches: u32,
        pub rejected: u32,
        pub selected: u64,
        pub triangles: u64,
    }
}
use lab218::{Arm, Stats, ARM};

struct DeviceRef;
struct MirrorFlags;
impl MirrorFlags {
    fn new(_: &Mesh, _: bool) -> Self {
        Self
    }
}
struct FacadeVertex([u8; 24]);
impl FacadeVertex {
    fn supports(m: &Mesh) -> bool {
        !m.scenery.is_empty()
            && !m.vertices.is_empty()
            && m.tiles.is_empty()
            && m.vertices.iter().all(|v| {
                v.part == 3.5 && (v.paint[3] as i8 as f32).to_bits() == v.paint[3].to_bits()
            })
    }
    fn encode(_: &Vertex) -> Self {
        Self([0; 24])
    }
}
struct SurveyVertex;
impl SurveyVertex {
    fn quantize(_: &Vertex) -> Self {
        Self
    }
}
struct Buffer(Box<u8>, u64);
impl Buffer {
    fn length(&self) -> u64 {
        self.1
    }
    fn contents(&self) -> *const u8 {
        &*self.0
    }
}
fn pack<S, T>(_: &DeviceRef, data: &[S], _: impl Fn(&S) -> T) -> Result<Buffer, String> {
    Ok(Buffer(
        Box::new(8),
        (data.len() * std::mem::size_of::<T>()) as u64,
    ))
}
fn store<S>(_: &DeviceRef, data: &[S]) -> Result<Buffer, String> {
    Ok(Buffer(Box::new(8), std::mem::size_of_val(data) as u64))
}
#[derive(Clone, Copy)]
enum MTLIndexType {
    UInt16,
    UInt32,
}
enum MTLPrimitiveType {
    Triangle,
}
#[derive(Default)]
struct RenderCommandEncoderRef(RefCell<Vec<Range<u32>>>);
type Encoder = RenderCommandEncoderRef;
impl Encoder {
    fn set_vertex_buffer(&self, _: u64, _: Option<&Buffer>, _: u64) {}
    fn set_render_pipeline_state(&self, _: &u8) {}
    fn draw_indexed_primitives(
        &self,
        _: MTLPrimitiveType,
        count: u64,
        ty: MTLIndexType,
        _: &Buffer,
        offset: u64,
    ) {
        let width = match ty {
            MTLIndexType::UInt16 => 2,
            MTLIndexType::UInt32 => 4,
        };
        assert_eq!(offset % width, 0);
        if matches!(lab218::arm(), Arm::VS | Arm::VO | Arm::V) {
            assert_eq!(offset % 4, 0);
        }
        let i = (offset / width) as u32;
        assert_eq!((i % 3, count % 3), (0, 0));
        self.0.borrow_mut().push(i..i + count as u32);
    }
}
mod geometry;
use geometry::{
    v219::{Page, Record, View as CoreView},
    Geometry,
};
const VP: [f32; 16] = [
    1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 0., -1., 0., 0., 0.5, 0.,
];
#[derive(Clone, Copy, Default)]
struct View {
    map: bool,
    preview: bool,
}
struct Pipes {
    facade: u8,
}
#[derive(Clone, Copy)]
struct Uniforms {
    vp: [f32; 16],
    origin: [f32; 4],
}
const U: Uniforms = Uniforms {
    vp: VP,
    origin: [0., 100., 0., 0.],
};
mod scene;
use scene::Scene;

fn scene(arm: Arm, m: Mesh) -> Scene {
    ARM.with(|x| x.set(arm));
    let mut city = vec![
        Geometry::upload(&DeviceRef, Mesh::default()).unwrap(),
        Geometry::district(&DeviceRef, m).unwrap(),
    ];
    for _ in 2..=22 {
        let mut hidden = Mesh::default();
        hidden.blocks(0., 0., -10., 1);
        hidden.parent(false, true);
        city.push(Geometry::district(&DeviceRef, hidden).unwrap());
    }
    Scene {
        city,
        experiment218: Stats::default(),
        receipt219: None,
        edges219: geometry::v219::Edges::new(true),
    }
}
fn run(s: &mut Scene, u: Uniforms, map: bool, v: View) -> (Vec<Range<u32>>, Stats) {
    let e = Encoder::default();
    s.experiment218 = Stats::default();
    s.draw(u, &e, map, v);
    (e.0.into_inner(), s.experiment218)
}
fn records(s: &Scene, u: Uniforms) -> Vec<Record> {
    let mut out = vec![];
    for (page, m) in s.city.iter().enumerate() {
        m.visit219(
            page,
            &u.vp,
            &u.origin,
            |t| t.visible && t.detail,
            |parent, r| {
                assert_eq!(parent, m.scenery[r.tile].far);
                assert!(parent.start <= r.first && parent.end >= r.first + r.count);
                assert_eq!(page, r.page);
                out.push(r);
            },
        );
    }
    out
}
fn simple() -> Mesh {
    let mut m = Mesh::default();
    for x in [-50., 0., 48., 4.] {
        m.blocks(x, 0., -10., 192);
    }
    m.parent(true, true);
    m.blocks(0., 33., -10., 192);
    m.parent(true, true);
    m.blocks(15., 10., -10., 192);
    m.parent(true, false);
    m.blocks(0., 0., -10., 192);
    m.parent(false, true);
    m.blocks(1., 0., -10., 193);
    m.parent(true, true);
    m
}
#[test]
fn exact_order_and_parent_lod() {
    let m = simple();
    let (a, empty) = run(&mut scene(Arm::A, m.clone()), U, false, View::default());
    assert_eq!(a, [0..5760, 8064..9222]);
    assert_eq!(empty, Stats::default());
    for other in [Arm::A, Arm::G] {
        let mut s = scene(other, m.clone());
        assert!(s.city[1].cuts219().is_none());
        assert_eq!(run(&mut s, U, false, View::default()), (a.clone(), empty));
    }
    let mut s = scene(Arm::VS, m.clone());
    let (vs, stats) = run(&mut s, U, false, View::default());
    assert_eq!(vs, a);
    assert_eq!(
        vs.into_iter().flatten().collect::<Vec<_>>(),
        a.clone().into_iter().flatten().collect::<Vec<_>>()
    );
    assert_eq!(
        stats,
        Stats {
            batches: 6,
            rejected: 0,
            selected: 2306,
            triangles: 0
        }
    );
    let mut s = scene(Arm::VO, m.clone());
    let (vo, stats) = run(&mut s, U, false, View::default());
    assert_eq!(vo, a);
    assert_eq!(
        stats,
        Stats {
            batches: 6,
            rejected: 2,
            selected: 2306,
            triangles: 768
        }
    );
    let r = records(&s, U);
    assert_eq!(
        r.iter().map(|s| s.plane).collect::<Vec<_>>(),
        [1, 0, 0, 0, 4, 0]
    ); // small inner gap retained
    let mut s = scene(Arm::V, m);
    let (v, actual) = run(&mut s, U, false, View::default());
    assert_eq!(v, [1152..4608, 8064..9222]);
    assert_eq!(actual, stats);
    assert_eq!(
        v.into_iter().flatten().collect::<Vec<_>>(),
        r.iter()
            .filter(|r| r.plane == 0)
            .flat_map(|r| r.first..r.first + r.count)
            .collect::<Vec<_>>()
    );
}
#[test]
fn middle_gap_prefix_suffix_and_one_draw_for_adjacent_parents() {
    let mut m = Mesh::default();
    m.blocks(-61., 0., -10., 192);
    m.blocks(1., 0., -10., 192);
    m.blocks(55., 0., -10., 384);
    m.blocks(-60., 0., -10., 192);
    m.blocks(1., 0., -10., 192);
    m.parent(true, true);
    m.blocks(2., 1., -10., 192);
    m.blocks(55., 0., -10., 192);
    m.parent(true, true);
    let mut s = scene(Arm::V, m);
    let r = records(&s, U);
    assert_eq!(
        r.iter().map(|s| s.plane).collect::<Vec<_>>(),
        [1, 0, 0, 0, 0, 0, 2]
    );
    let (v, c) = run(&mut s, U, false, View::default());
    assert_eq!(v, [1152..8064]);
    assert_eq!(c.triangles, 768);
}
#[test]
fn exact_quad_corners_and_camera_guards() {
    let mut m = Mesh::default();
    m.blocks(31., 0., -10., 1);
    m.vertices[3].p[0] = 0.;
    m.parent(true, true);
    let mut s = scene(Arm::V, m);
    assert_eq!(records(&s, U)[0].bounds, [0., 100., -10., 32., 101., -10.]);
    assert_eq!(run(&mut s, U, false, View::default()).0, [0..6]);
    for (x, y, z, expected) in [
        (-40., 0., -10., 1),
        (40., 0., -10., 2),
        (0., -40., -10., 3),
        (0., 40., -10., 4),
        (10., 0., -10., 0),
        (10.5, 0., -10., 0),
        (40., 0., -0.5, 0),
        (40., 0., 0., 0),
        (40., 0., 10., 0),
    ] {
        let mut m = Mesh::default();
        m.blocks(x, y, z, 1);
        m.parent(true, true);
        assert_eq!(records(&scene(Arm::V, m), U)[0].plane, expected);
    }
    let mut m = Mesh::default();
    m.blocks(100., 5., -100., 1);
    m.vertices[3].p[2] = 1.;
    m.parent(true, true);
    assert_eq!(records(&scene(Arm::V, m), U)[0].plane, 0);
}
#[test]
fn stale_page_and_invalid_input_always_keep_original() {
    for arm in [Arm::VS, Arm::VO, Arm::V] {
        let mut s = scene(arm, simple());
        let full = (vec![0..5760, 8064..9222], Stats::default());
        for (map, preview, vmap) in [
            (true, false, false),
            (false, true, false),
            (false, false, true),
        ] {
            assert_eq!(run(&mut s, U, map, View { preview, map: vmap }), full);
        }
        let full = (
            full.0,
            Stats {
                rejected: u32::MAX,
                ..Stats::default()
            },
        );
        for v in [f32::NAN, f32::INFINITY, 40000.] {
            let mut u = U;
            u.origin[0] = v;
            assert_eq!(run(&mut s, u, false, View::default()), full);
        }
        for (i, x) in [
            (0, f32::NAN),
            (0, 1e10),
            (3, f32::INFINITY),
            (2, 1.),
            (11, 0.),
            (14, 0.),
        ] {
            let mut u = U;
            u.vp[i] = x;
            assert_eq!(run(&mut s, u, false, View::default()), full);
        }
        let mut rev = U;
        rev.origin[3] = 1.;
        assert_eq!(run(&mut s, rev, false, View::default()), full);
        s.city[1].scenery[0].far.end -= 6;
        assert!(s.city[1].cuts219().is_none());
        s.city[1].scenery[0].far.end += 6;
        s.city[1].v = Buffer(Box::new(9), s.city[1].v.1);
        assert!(s.city[1].cuts219().is_none());
        assert_eq!(run(&mut s, U, false, View::default()), full);
    }
    let mut m = simple();
    m.vertices[0].part = 88.;
    let mut s = scene(Arm::V, m);
    assert!(s.city[1].cuts219().is_none());
    assert_eq!(run(&mut s, U, false, View::default()).1.rejected, u32::MAX);
}
#[test]
fn mutation_move_delete_undo_and_camera_turn() {
    let mut a = Mesh::default();
    a.blocks(30., 0., -10., 1);
    a.parent(true, true);
    let mut b = a.clone();
    for v in &mut b.vertices {
        v.p[0] -= 30.;
    }
    let mut sa = scene(Arm::V, a.clone());
    let mut sb = scene(Arm::V, b);
    let mut removed = scene(Arm::V, Mesh::default());
    let mut undo = scene(Arm::V, a);
    let mut turn = U;
    turn.origin[0] = 30.;
    for _ in 0..3 {
        assert!(run(&mut sa, U, false, View::default()).0.is_empty());
        assert_eq!(run(&mut sb, U, false, View::default()).0, [0..6]);
        assert!(run(&mut removed, U, false, View::default()).0.is_empty());
        assert_eq!(run(&mut sa, turn, false, View::default()).0, [0..6]);
        assert!(run(&mut undo, U, false, View::default()).0.is_empty());
    }
}
#[test]
fn malformed_geometry_and_alignment_rejected() {
    let bad = |m: &Mesh| {
        Page::build(
            &m.vertices,
            &m.indices,
            &m.scenery,
            1,
            m.vertices.len() <= 65536,
            |_, _| 1.,
        )
        .is_none()
    };
    let mut m = simple();
    m.scenery[1].far.start += 3;
    assert!(bad(&m));
    m.scenery[1].far.start -= 3;
    m.scenery[1].far.end -= 1;
    assert!(bad(&m));
    m.scenery[1].far.end += 1;
    m.vertices[1].p[0] = f32::NAN;
    assert!(bad(&m));
    m.vertices[1].p[0] = 0.;
    m.vertices[1].part = 4.;
    assert!(bad(&m));
    m.vertices[1].part = 3.5;
    m.indices[1] = u32::MAX;
    assert!(bad(&m));
    let mut m = Mesh::default();
    m.blocks(4., 0., -10., 2);
    m.indices = vec![0, 1, 2];
    m.parent(true, true);
    m.indices.extend([4, 5, 6]);
    m.parent(true, true);
    assert!(!bad(&m)); // logical only, witness on u32
    m.vertices.resize(65537, m.vertices[0].clone());
    assert!(!bad(&m));
}

mod district;

// A single stale late page must suppress any already planned trims.
#[test]
fn generation_reach_buffer_and_late_page_are_atomic() {
    for arm in [Arm::VS, Arm::VO, Arm::V] {
        let mut s = scene(arm, simple());
        let second = Geometry::district(&DeviceRef, simple()).unwrap();
        assert_ne!(s.city[1].generation219(), 0);
        assert!(s.city[1].generation219() < second.generation219());
        s.city[22] = second;
        let old = s.city[22].generation219();
        let m = &mut s.city[22];
        assert!(m.cuts219().is_some());
        m.scenery[0].reach = 5000.;
        assert!(m.cuts219().is_none());
        m.scenery[0].reach = f32::INFINITY;
        m.scenery[0].id += 1;
        assert!(m.cuts219().is_none());
        m.scenery[0].id -= 1;
        m.scenery[0].center.0[1] = 0.01;
        assert!(m.cuts219().is_none());
        m.scenery[0].center.0[1] = 0.;
        m.scenery[0].radius += 1.;
        assert!(m.cuts219().is_none());
        m.scenery[0].radius -= 1.;
        m.v.1 -= 24;
        assert!(m.cuts219().is_none());
        m.v.1 += 24;
        assert!(m.cuts219().is_some());
        m.invalidate219();
        assert_eq!(m.generation219(), 0);
        assert!(m.cuts219().is_none());
        assert!(!m.visit219(1, &U.vp, &U.origin, |_| true, |_, _| panic!()));
        let (actual, stats) = run(&mut s, U, false, View::default());
        assert_eq!(actual, [0..5760, 8064..9222, 0..5760, 8064..9222]);
        assert_eq!(
            stats,
            Stats {
                rejected: u32::MAX,
                ..Default::default()
            }
        );
        let mut edited = simple();
        for v in &mut edited.vertices {
            v.paint[3] = 32.;
        }
        s.city[22] = Geometry::district(&DeviceRef, edited).unwrap();
        assert!(s.city[22].generation219() > old && s.city[22].cuts219().is_some());
        assert!(run(&mut s, U, false, View::default()).1.batches > 0);
        for page in &mut s.city {
            for t in &mut page.scenery {
                t.visible = false;
            }
        }
        let (draws, stats) = run(&mut s, U, false, View::default());
        assert!(draws.is_empty());
        assert_eq!(stats, Stats::default());
    }
    let m = simple();
    let make = |g| Page::build(&m.vertices, &m.indices, &m.scenery, g, true, |_, _| 1.);
    assert!(make(0).is_none());
    let n = m.indices.len() as u32;
    let p = make(9).unwrap();
    let bytes = [m.vertices.len() as u64 * 24, n as u64 * 2];
    assert!(p.matches(&m.scenery, n, 9, 2, bytes));
    assert!(!p.matches(&m.scenery, n, 10, 2, bytes));
    assert!(!p.matches(&m.scenery, n, 9, 4, bytes));
    assert!(!p.matches(&m.scenery, n, 9, 2, [bytes[0], bytes[1] + 2]));
}

#[test]
fn all_interior_gaps_are_retained_including_parent_seams() {
    for n in [6, 255, 256, 257, 2048] {
        let mut m = Mesh::default();
        m.blocks(0., 0., -10., 1);
        m.blocks(150., 0., -10., n);
        m.parent(true, true);
        m.blocks(-150., 0., -10., n);
        m.blocks(0., 0., -10., 1);
        m.parent(true, true);
        let end = m.indices.len() as u32;
        let mut s = scene(Arm::V, m);
        let (draws, stats) = run(&mut s, U, false, View::default());
        assert_eq!(stats.triangles, 0);
        assert_eq!(draws, [0..end]);
        let r = records(&s, U);
        assert_eq!(r.iter().map(|s| s.plane).collect::<Vec<_>>(), [0, 0, 0, 0]);
        s.city[1].scenery[1].visible = false;
        let (draws, stats) = run(&mut s, U, false, View::default());
        assert_eq!(draws, [0..6]);
        assert_eq!(stats.triangles, n as u64 * 2);
    }
    let mut m = Mesh::default();
    for visible in [true, false, true] {
        m.blocks(0., 0., -10., 1);
        m.parent(visible, true);
    }
    for arm in [Arm::VS, Arm::VO, Arm::V] {
        assert_eq!(
            run(&mut scene(arm, m.clone()), U, false, View::default()).0,
            [0..6, 12..18]
        );
    }
}

#[test]
fn original_u32_values_on_short_odd_parent_and_no_quad_splitting() {
    let mut m = Mesh::default();
    m.blocks(0., 0., -10., 2);
    m.indices = vec![0, 1, 2];
    m.parent(true, true);
    m.indices.extend([4, 5, 6]);
    m.parent(true, true);
    let mut a = scene(Arm::A, m.clone());
    assert_eq!(a.city[1].index_bytes219(), 2);
    let original = run(&mut a, U, false, View::default()).0;
    for arm in [Arm::VS, Arm::VO, Arm::V] {
        let mut s = scene(arm, m.clone());
        assert_eq!(s.city[1].main_index_bytes219(), 2);
        assert_eq!(
            s.city[1].index_bytes219(),
            if arm == Arm::VO { 4 } else { 2 }
        );
        let (draws, stats) = run(&mut s, U, false, View::default());
        assert_eq!(stats.batches, 2);
        assert!(draws
            .iter()
            .cloned()
            .flatten()
            .eq(original.iter().cloned().flatten()));
        assert_eq!(draws, original);
        if arm == Arm::VO {
            let e = Encoder::default();
            for r in records(&s, U) {
                assert_eq!(r.plane, 0);
                s.city[1]
                    .witness_draw219(&e, r.first..r.first + r.count)
                    .unwrap();
            }
            assert_eq!(e.0.into_inner(), [0..3, 3..6]);
        }
    }
}

#[test]
fn inland_water_and_material_only_edits() {
    let stage = kovik::stage(2464., -3328.).unwrap() as f32;
    assert!((stage - 19.6).abs() < 0.002);
    let u = Uniforms {
        vp: VP,
        origin: [2364., 19., -3318., 0.],
    };
    let mut last = 0;
    for (y, k, skip) in [
        (20., 33., false),
        (31., 33., true),
        (31., 31., false),
        (31., 33., true),
    ] {
        let mut m = Mesh::default();
        m.blocks(2464., y - 100., -3328., 1);
        for v in &mut m.vertices {
            v.paint[3] = k;
        }
        m.parent(true, true);
        let mut s = scene(Arm::V, m);
        let g = s.city[1].generation219();
        assert!(g > last);
        last = g;
        assert_eq!(records(&s, u)[0].plane != 0, skip);
        assert_eq!(run(&mut s, u, false, View::default()).0.is_empty(), skip);
    }
}

#[test]
fn locked_v_never_skips() {
    assert!(!geometry::v219::EDGE_ENABLED);
    let m = simple();
    let mut s = scene(Arm::V, m.clone());
    let (got, stats) = run(&mut s, U, false, View::default());
    assert_eq!(got, run(&mut scene(Arm::A, m), U, false, View::default()).0);
    assert_eq!(
        stats,
        Stats {
            rejected: u32::MAX,
            ..Default::default()
        }
    );
}
#[test]
fn physical_split_is_a_hard_failure_even_with_identical_indices() {
    let m = simple();
    let mut f = geometry::v219::Frame::default();
    f.check(0, 4, 0, &[], |_| false, None).unwrap();
    assert!(f
        .check(
            1,
            2,
            1,
            &m.scenery,
            |t| t.visible && t.detail,
            Some(&[0..1152, 1152..5760, 8064..9222]),
        )
        .is_none());
}

#[test]
fn true_empty_requires_a_full_valid_page_set() {
    for arm in [Arm::VS, Arm::VO, Arm::V] {
        let mut m = Mesh::default();
        m.blocks(0., 0., -10., 1);
        m.parent(false, true);
        let mut s = scene(arm, m);
        let (got, stats) = run(&mut s, U, false, View::default());
        assert!(got.is_empty());
        assert_eq!(stats, Stats::default());
        s.city[22].invalidate219();
        assert_eq!(run(&mut s, U, false, View::default()).1.rejected, u32::MAX);
        s.city.pop();
        assert_eq!(run(&mut s, U, false, View::default()).1.rejected, u32::MAX);
    }
}

#[test]
fn missing_added_or_misplaced_pages_keep_the_nonempty_frame() {
    for arm in [Arm::VS, Arm::VO, Arm::V] {
        let mut s = scene(arm, simple());
        let fail = |s: &mut Scene| {
            let (calls, stats) = run(s, U, false, View::default());
            assert_eq!(calls, [0..5760, 8064..9222]);
            assert_eq!(
                stats,
                Stats {
                    rejected: u32::MAX,
                    ..Default::default()
                }
            );
        };
        let last = s.city.pop().unwrap();
        fail(&mut s);
        s.city.push(last);
        s.city.swap(0, 22);
        fail(&mut s);
        s.city.swap(0, 22);
        s.city
            .push(Geometry::upload(&DeviceRef, Mesh::default()).unwrap());
        fail(&mut s);
        s.city.pop();
        let accepted = run(&mut s, U, false, View::default());
        assert_ne!(accepted.1.rejected, u32::MAX);
        s.city[22].invalidate219();
        fail(&mut s);
    }
}

#[test]
fn material_disagreement_on_any_corner_and_misaligned_witness() {
    for corner in 0..4 {
        let mut m = simple();
        m.vertices[corner].paint[3] = 51.;
        let mut s = scene(Arm::V, m);
        assert!(s.city[1].cuts219().is_none());
        let (draws, counts) = run(&mut s, U, false, View::default());
        assert_eq!(draws, [0..5760, 8064..9222]);
        assert_eq!(counts.rejected, u32::MAX);
    }
    let s = scene(Arm::VO, simple());
    let e = Encoder::default();
    for bad in [0..0, 1..4, 3..6, 0..4, 6..3, 0..99999, 0..u32::MAX] {
        assert!(s.city[1].witness_draw219(&e, bad).is_err());
    }
    assert!(e.0.borrow().is_empty());
    s.city[1].witness_draw219(&e, 0..6).unwrap();
    assert_eq!(e.0.into_inner(), [0..6]);
}

#[test]
fn preallocated_edge_storage_and_one_gate_visit_per_parent() {
    use geometry::v219::*;
    let mut disabled = Edges::new(false);
    assert!(disabled.begin().is_none());
    let mut edges = Edges::new(true);
    let mut m = Mesh::default();
    for i in 0..914 {
        m.blocks(0., 0., -10., 1);
        m.parent(i % 2 == 0, true);
    }
    let large = Page::build(&m.vertices, &m.indices, &m.scenery, 1, true, shore).unwrap();
    let view = geometry::v219::View::new(&VP, &U.origin).unwrap();
    let mut seen = 0usize;
    edges.begin().unwrap();
    assert!(edges
        .plan(1, &large, &m.scenery, &view, |t| {
            seen += 1;
            t.visible
        })
        .is_none());
    assert!(seen > 0);
    assert!(!edges.complete(&Counts::default()));
    let scene = scene(Arm::V, simple());
    for _ in 0..3 {
        let mut combined = Counts::default();
        let mut tested = 0usize;
        edges.begin().unwrap();
        for (p, g) in scene.city.iter().enumerate().skip(1) {
            let table = g.cuts219().unwrap();
            let counts = edges
                .plan(p, table, &g.scenery, &view, |t| {
                    tested += 1;
                    t.visible && t.detail
                })
                .unwrap();
            combined.add(counts).unwrap();
        }
        assert_eq!(tested, 26);
        assert!(edges.complete(&combined));
        assert_eq!(edges.pages().next().unwrap(), [1152..4608, 8064..9222]);
        edges.begin().unwrap();
        assert_eq!(edges.pages().count(), 0);
        assert!(edges.plan(2, &large, &m.scenery, &view, |_| true).is_none());
        assert_eq!(edges.pages().count(), 0);
    }
}

#[test]
fn frozen_inventory_and_width_gate_all_arms() {
    use geometry::v219::*;
    for mode in [Mode::Split, Mode::Observe, Mode::Cull] {
        assert!(layout(0, 1, 0, 4, 4, mode));
        assert!(!layout(0, 1, 0, 2, 2, mode));
        for (idx, &(n, len)) in FROZEN.iter().enumerate() {
            let p = idx + 1;
            let width = if p == 3 { 2 } else { 4 };
            let witness = if mode == Mode::Observe { 4 } else { width };
            assert!(layout(p, n, len, width, witness, mode));
            assert!(!layout(p, n - 1, len, width, witness, mode));
            assert!(!layout(p, n, len + 3, width, witness, mode));
            assert!(!layout(p, n, len, 6 - width, witness, mode));
            assert!(!layout(p, n, len, width, 6 - witness, mode));
        }
        assert!(!layout(23, 44, 401946, 4, 4, mode));
    }
}

#[test]
fn rejected_witness_never_draws_on_stale_binding_or_invalid_length() {
    let mut s = scene(Arm::VO, simple());
    let e = Encoder::default();
    s.city[1].v.1 -= 24;
    assert!(s.city[1].witness_draw219(&e, 0..6).is_err());
    s.city[1].v.1 += 24;
    s.city[1].len -= 6;
    assert!(s.city[1].witness_draw219(&e, 0..6).is_err());
    s.city[1].len += 6;
    s.city[1].v = Buffer(Box::new(7), s.city[1].v.1);
    assert!(s.city[1].witness_draw219(&e, 0..6).is_err());
    s.city[1].invalidate219();
    assert!(s.city[1].witness_draw219(&e, 0..6).is_err());
    assert!(e.0.borrow().is_empty());
}

#[test]
fn photos_only_no_live_arm_in_r4() {
    use geometry::v219::edge_photo;
    for a in ["--duo nora-photos", "--duo photos"] {
        assert!(edge_photo(a.split_whitespace().map(str::to_string)));
    }
    for a in [
        "",
        "--duo nora",
        "--duo nora-stages",
        "--duo photos --duo nora",
        "--duo photos --duo",
    ] {
        assert!(!edge_photo(a.split_whitespace().map(str::to_string)));
    }
}
