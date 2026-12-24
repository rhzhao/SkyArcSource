mod page_model;
use page_model::*;
use std::{cell::RefCell, ops::Range};
struct Tile {
    far: Range<u32>,
    visible: bool,
}
#[derive(Clone, Copy)]
enum MTLIndexType {
    UInt16,
    UInt32,
}
enum MTLPrimitiveType {
    Triangle,
}
struct Geometry {
    v: Binding,
    i: u64,
    index_type: MTLIndexType,
}
type RenderPipelineStateRef = u32;
type RenderCommandEncoderRef = Encoder;

#[derive(Default)]
struct Encoder(RefCell<Vec<Op>>);
impl Encoder {
    fn emit(&self, o: Op) {
        self.0.borrow_mut().push(o)
    }
    fn set_render_pipeline_state(&self, id: &u32) {
        self.emit(Op::Pipe(*id))
    }
    fn set_vertex_buffer(&self, slot: u64, v: Option<&Binding>, offset: u64) {
        assert_eq!(slot, 0);
        self.emit(Op::Bind(Binding {
            offset,
            ..*v.unwrap()
        }));
    }
    fn draw_indexed_primitives(
        &self,
        _: MTLPrimitiveType,
        count: u64,
        ty: MTLIndexType,
        i: &u64,
        offset: u64,
    ) {
        let width = if matches!(ty, MTLIndexType::UInt16) {
            2
        } else {
            4
        };
        self.emit(Op::Draw(Index {
            id: *i,
            width,
            count,
            offset,
        }));
    }
}
impl Geometry {
        pub fn draw(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>) {
        if ix.is_empty() {
            return;
        }
        let width = match self.index_type {
            MTLIndexType::UInt16 => 2,
            MTLIndexType::UInt32 => 4,
        };
        enc.set_vertex_buffer(0, Some(&self.v), 0);
        enc.draw_indexed_primitives(
            MTLPrimitiveType::Triangle,
            ix.len() as u64,
            self.index_type,
            &self.i,
            u64::from(ix.start) * width,
        );
    }

}
mod world {
    pub mod survey {
        use super::super::{Range, Tile};
        pub(crate) fn mirror_runs(
    tiles: &[Tile],
    flags: &[bool],
    mut visible: impl FnMut(&Tile) -> bool,
    mut draw: impl FnMut(bool, Range<u32>),
) {
    assert_eq!(tiles.len(), flags.len());
    let mut pending: Option<(bool, Range<u32>)> = None;
    for (tile, &dry) in tiles.iter().zip(flags) {
        if tile.far.is_empty() || !visible(tile) {
            continue;
        }
        if let Some((mode, ix)) = &mut pending {
            if *mode == dry && ix.end == tile.far.start {
                ix.end = tile.far.end;
                continue;
            }
        }
        if let Some((prev, ix)) = pending.replace((dry, tile.far.clone())) {
            draw(prev, ix);
        }
    }
    if let Some((mode, ix)) = pending {
        draw(mode, ix);
    }
}


    }
}
fn subset<'a>(
    m: &Geometry,
    e: &Encoder,
    tiles: &'a [Tile],
    mut visible: impl FnMut(&'a Tile) -> bool,
) {
    let mut ix: Range<u32> = 0..0;
    for t in tiles.iter().filter(|t| visible(t)) {
        if ix.end != t.far.start {
            m.draw(e, ix);
            ix = t.far.clone()
        } else {
            ix.end = t.far.end;
        }
    }
    m.draw(e, ix);
}
// Same uniforms, material functions, depth state and triangle order as
// the clipped pass. Only use the no-discard entry when every primitive
// in the run has been proved to survive both mirror clip conditions.
fn reflected_runs(
    m: &Geometry,
    e: &Encoder,
    tiles: &[Tile],
    flags: &[bool],
    opaque: &RenderPipelineStateRef,
    clipped: &RenderPipelineStateRef,
    visible: impl FnMut(&Tile) -> bool,
) {
    let mut mode = None;
    crate::world::survey::mirror_runs(tiles, flags, visible, |dry, ix| {
        if mode != Some(dry) {
            e.set_render_pipeline_state(if dry { opaque } else { clipped });
            mode = Some(dry);
        }
        m.draw(e, ix);
    });
}



const MAIN: Selection = Selection {
    main: true,
    mirror: false,
};
const BOTH: Selection = Selection {
    main: true,
    mirror: true,
};
const MIRROR: Selection = Selection {
    main: false,
    mirror: true,
};
fn page(id: u32, pass: Pass) -> Page {
    Page {
        epoch: 4,
        frame: 69,
        pass,
        encoder: if pass == Pass::Mirror { 12 } else { 11 },
        page: id,
        generation: 90 + u64::from(id),
        vertex: 100 + u64::from(id),
        index: 500 + u64::from(id),
        width: if id == 3 { 2 } else { 4 },
        count: 90,
        layout: 24,
        exclusive: true,
        planar_encoded: pass == Pass::Mirror,
    }
}
fn record(p: Page, vis: u32, dry: u32) -> Vec<Op> {
    let g = Geometry {
        v: Binding {
            id: p.vertex,
            generation: p.generation,
            offset: 0,
        },
        i: p.index,
        index_type: if p.width == 2 {
            MTLIndexType::UInt16
        } else {
            MTLIndexType::UInt32
        },
    };
    let e = Encoder::default();
    let tiles: Vec<_> = (0..6)
        .map(|n| Tile {
            far: (3 + n * 3)..(6 + n * 3),
            visible: vis & (1 << n) != 0,
        })
        .collect();
    let flags: Vec<_> = (0..6).map(|n| dry & (1 << n) != 0).collect();
    e.emit(Op::Begin(p));
    if p.pass == Pass::Mirror {
        reflected_runs(&g, &e, &tiles, &flags, &21, &22, |t| t.visible);
    } else {
        e.set_render_pipeline_state(if p.page == 0 { &10 } else { &11 });
        subset(&g, &e, &tiles, |t| t.visible);
    }
    e.emit(Op::End);
    e.0.into_inner()
}
fn binds(trace: &[Op]) -> usize {
    trace.iter().filter(|x| matches!(x, Op::Bind(_))).count()
}
fn samples(rows: usize) -> Vec<Fragments> {
    (0..rows)
        .map(|i| {
            let hit = 1 + i as u64;
            let s = Sample {
                z_bits: 0.5f32.to_bits(),
                hit,
                rgba: [i as u32, 1, 2, 0x3f800000],
            };
            [
                Some(s),
                None,
                Some(Sample {
                    z_bits: if i == 0 { 0.9f32 } else { 0.2f32 }.to_bits(),
                    ..s
                }),
                if i % 2 == 0 { Some(s) } else { None },
            ]
        })
        .collect()
}
fn validate(a: &[Op], sel: Selection) -> Vec<Op> {
    let b = delayed(a, sel).unwrap();
    let f = samples(effective(a).unwrap().len());
    compare(a, &b, &f, &f).unwrap();
    b
}
#[test]
fn empty_pages_never_bind_and_missing_pass_is_not_positive() {
    for pass in [Pass::Main, Pass::Mirror] {
        let p = page(3, pass);
        let a = record(p, 0, 0);
        assert_eq!(binds(&validate(&a, BOTH)), 0);
        assert!(effective(&a).unwrap().is_empty());
    }
    let mut extra = record(page(3, Pass::Main), 0, 0);
    extra.insert(
        2,
        Op::Bind(Binding {
            id: 103,
            generation: 93,
            offset: 0,
        }),
    );
    assert!(effective(&extra).is_err());
    assert!(delayed(&[], MAIN).is_err());
    let mut p = page(3, Pass::Mirror);
    p.planar_encoded = false;
    assert!(delayed(&record(p, 7, 5), MIRROR).is_err());
}
#[test]
fn main_odd_u16_gaps_and_first_nonempty_only() {
    let a = record(page(3, Pass::Main), 0b10101, 0);
    let b = validate(&a, MAIN);
    assert_eq!((binds(&a), binds(&b)), (3, 1));
    let rows = effective(&b).unwrap();
    assert_eq!(
        rows.iter()
            .map(|r| (r.index.offset, r.index.count, r.index.width))
            .collect::<Vec<_>>(),
        [(6, 3, 2), (18, 3, 2), (30, 3, 2)]
    );
    assert_eq!(validate(&a, MIRROR), a);
    let town = record(page(0, Pass::Main), 0b11011, 0);
    assert_eq!(
        effective(&validate(&town, MAIN)).unwrap()[0].index,
        Index {
            id: 500,
            width: 4,
            offset: 12,
            count: 6
        }
    );
}
#[test]
fn real_mirror_runs_preserve_dry_wet_dry_and_pipeline_rebinds() {
    let a = record(page(3, Pass::Mirror), 7, 5);
    let b = validate(&a, MIRROR);
    assert_eq!(binds(&b), 3);
    assert_eq!(
        effective(&b)
            .unwrap()
            .iter()
            .map(|r| r.pipe)
            .collect::<Vec<_>>(),
        [21, 22, 21]
    );
    let mut lost = b.clone();
    lost.remove(5);
    assert!(effective(&lost).is_err() || compare(&a, &lost, &samples(3), &samples(3)).is_err());
    let gap = record(page(3, Pass::Mirror), 21, 21);
    assert_eq!(binds(&validate(&gap, MIRROR)), 1);
    assert_eq!(validate(&gap, MAIN), gap);
}
#[test]
fn visibility_and_dry_masks_exhaustive_two_widths() {
    for id in [3, 4] {
        for vis in 0..64 {
            let a = record(page(id, Pass::Main), vis, 0);
            assert_eq!(binds(&validate(&a, MAIN)), usize::from(vis != 0));
            for dry in 0..64 {
                let a = record(page(id, Pass::Mirror), vis, dry);
                let b = validate(&a, MIRROR);
                assert_eq!(
                    binds(&b),
                    a.iter().filter(|x| matches!(x, Op::Pipe(_))).count()
                );
            }
        }
    }
}
#[test]
fn cross_page_encoder_generation_frame_and_pass() {
    let p = page(3, Pass::Main);
    for other in [
        page(4, Pass::Main),
        Page { encoder: 99, ..p },
        page(3, Pass::Mirror),
        p,
    ] {
        let a = [record(p, 21, 0), record(other, 21, 21)].concat();
        let mut b = validate(&a, BOTH);
        assert_eq!(binds(&b), 2);
        let n = b.iter().rposition(|x| matches!(x, Op::Bind(_))).unwrap();
        b.remove(n);
        assert!(effective(&b).is_err());
    }
    for stale in [
        Page { frame: 70, ..p },
        Page { epoch: 3, ..p },
        Page {
            generation: 98,
            ..p
        },
        Page { index: 620, ..p },
        Page { vertex: 101, ..p },
        Page { layout: 12, ..p },
    ] {
        assert!(delayed(&[record(p, 21, 0), record(stale, 21, 0)].concat(), MAIN).is_err());
    }
    for other in [
        Page {
            exclusive: false,
            ..p
        },
        page(3, Pass::Other),
    ] {
        let a = record(other, 21, 0);
        assert_eq!(validate(&a, BOTH), a);
    }
}
#[test]
fn cover_aircraft_and_unreviewed_writes_invalidate_slot_zero() {
    for kind in [Foreign::Cover, Foreign::Aircraft, Foreign::Unknown] {
        let mut a = record(page(3, Pass::Main), 21, 0);
        a.splice(4..4, [Op::Clobber(kind), Op::Pipe(11)]);
        let mut b = validate(&a, MAIN);
        assert_eq!(binds(&b), if kind == Foreign::Unknown { 3 } else { 2 });
        assert!(matches!(b.remove(6), Op::Bind(_)));
        assert!(effective(&b).is_err());
    }
}
#[test]
fn every_effective_field_and_order_matters() {
    let a = record(page(3, Pass::Main), 21, 0);
    let b = validate(&a, MAIN);
    let f = samples(3);
    let bad = |v: &[Op]| assert!(compare(&a, v, &f, &f).is_err());
    for field in 0..10 {
        let mut x = b.clone();
        match field {
            0 => {
                if let Op::Bind(v) = &mut x[2] {
                    v.id += 1
                }
            }
            1 => {
                if let Op::Bind(v) = &mut x[2] {
                    v.generation += 1
                }
            }
            2 => {
                if let Op::Bind(v) = &mut x[2] {
                    v.offset = 24
                }
            }
            3 => {
                if let Op::Draw(i) = &mut x[3] {
                    i.id += 1
                }
            }
            4 => {
                if let Op::Draw(i) = &mut x[3] {
                    i.width = 4
                }
            }
            5 => {
                if let Op::Draw(i) = &mut x[3] {
                    i.offset = 0
                }
            }
            6 => {
                if let Op::Draw(i) = &mut x[3] {
                    i.count = 6
                }
            }
            7 => x[1] = Op::Pipe(42),
            8 => x.swap(3, 4),
            _ => {
                x.remove(4);
            }
        }
        bad(&x);
    }
}
#[test]
fn invalid_or_incomplete_trace_cannot_publish_a_prefix() {
    let p = page(3, Pass::Main);
    let a = record(p, 21, 0);
    for n in 0..a.len() {
        assert!(delayed(&a[..n], MAIN).is_err())
    }
    for bad in [
        Page { layout: 0, ..p },
        Page { generation: 0, ..p },
        Page { count: 14, ..p },
        Page { encoder: 0, ..p },
    ] {
        assert!(delayed(&record(bad, 21, 0), MAIN).is_err());
    }
    let mut drift = a.clone();
    if let Op::Bind(v) = &mut drift[4] {
        v.offset = 24
    }
    assert!(delayed(&drift, MAIN).is_err());
    drift = a.clone();
    if let Op::Draw(i) = &mut drift[3] {
        i.width = 0
    }
    assert!(delayed(&drift, MAIN).is_err());
}
#[test]
fn holes_equal_z_later_wins_and_deeper_fragment_loses() {
    let a = record(page(3, Pass::Main), 21, 0);
    let b = validate(&a, MAIN);
    let f = samples(3);
    let h = history(&effective(&b).unwrap(), &f).unwrap();
    assert_eq!(
        h[2].map(|x| x.map(|s| s.hit)),
        [Some(3), None, Some(1), Some(3)]
    );
    for field in 0..5 {
        let mut g = f.clone();
        let s = g[1][0].as_mut().unwrap();
        match field {
            0 => s.z_bits += 1,
            1 => s.hit = 44,
            2 => s.rgba[3] = 0,
            3 => g[1][1] = g[1][0],
            _ => g[1][2].as_mut().unwrap().rgba[1] = 19,
        }
        assert!(compare(&a, &b, &f, &g).is_err());
    }
    assert!(compare(&a, &b, &f, &f[1..]).is_err());
}

#[test]
fn independent_and_combined_modes_do_not_reuse_a_main_plan_for_the_mirror() {
    let main = record(page(3, Pass::Main), 21, 0);
    let mirror = record(page(3, Pass::Mirror), 0b101010, 0b101010);
    let a = [main, mirror].concat();
    assert_eq!(binds(&a), 6);
    assert_eq!(binds(&validate(&a, MAIN)), 4);
    assert_eq!(binds(&validate(&a, MIRROR)), 4);
    let b = validate(&a, BOTH);
    assert_eq!(binds(&b), 2);
    let rows = effective(&b).unwrap();
    assert_eq!(rows[3].index.offset, 12);
    let target = history(&rows, &samples(rows.len())).unwrap();
    assert_eq!(target[2][2].unwrap().hit, 1);
    assert_eq!(target[3][2].unwrap().hit, 4);
    assert!(target[3][3].is_none());
    assert_eq!(
        validate(
            &a,
            Selection {
                main: false,
                mirror: false
            }
        ),
        a
    );
}
