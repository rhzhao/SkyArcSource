//! Isolated command-state model for test_page.py. No renderer, shader or selector.
use std::{cell::RefCell, ops::Range};
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum MTLIndexType {
    UInt16,
    UInt32,
}
enum MTLPrimitiveType {
    Triangle,
}
type RenderCommandEncoderRef = Encoder;
type RenderPipelineStateRef = u8;
struct Tile {
    far: Range<u32>,
    visible: bool,
}
struct Geometry {
    v: u32,
    i: u32,
    index_type: MTLIndexType,
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct Scope {
    frame: u32,
    scene: u32,
    pass: u32,
    encoder: u32,
    page: u32,
    pipe: u8,
    layout: u8,
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct Binding {
    slot: u8,
    vertex: u32,
    offset: u64,
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct Draw {
    scope: Scope,
    bound: Binding,
    index: u32,
    width: MTLIndexType,
    offset: u64,
    count: u64,
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Mode {
    Original,
    Local,
    StaleFlag,
}
struct State {
    mode: Mode,
    scope: Scope,
    current: Option<Binding>,
    cached: Option<(Scope, Binding)>,
    binds: usize,
    draws: Vec<Draw>,
}
struct Encoder(RefCell<State>);
impl Encoder {
    fn new(mode: Mode) -> Self {
        Self(RefCell::new(State {
            mode,
            scope: Scope {
                frame: 1,
                scene: 9,
                pass: 0,
                encoder: 1,
                page: 0,
                pipe: 0,
                layout: 1,
            },
            current: None,
            cached: None,
            binds: 0,
            draws: vec![],
        }))
    }
    fn visit(&self, page: u32) {
        let mut s = self.0.borrow_mut();
        s.scope.page = page;
        s.cached = None; // even another traversal of the same page starts unbound
    }
    fn overwrite(&self, other: Binding) {
        let mut s = self.0.borrow_mut();
        s.current = Some(other);
        if s.mode != Mode::StaleFlag {
            s.cached = None;
        }
    }
    fn set_render_pipeline_state(&self, pipe: &u8) {
        let mut s = self.0.borrow_mut();
        s.scope.pipe = *pipe;
        s.cached = None; // no layout-continuity assumption, including dry/wet/dry
    }
    // Captures the exact set requests made by 218 draw. Only audited city
    // requests in this fixture are eligible. Unknown writes use overwrite().
    fn set_vertex_buffer(&self, slot: u8, v: Option<&u32>, offset: u64) {
        let mut s = self.0.borrow_mut();
        let b = Binding {
            slot,
            vertex: *v.unwrap(),
            offset,
        };
        if match s.mode {
            Mode::Original => false,
            Mode::Local => s.cached == Some((s.scope, b)),
            Mode::StaleFlag => s.cached.is_some(),
        } {
            return;
        }
        s.current = Some(b);
        s.cached = Some((s.scope, b));
        s.binds += 1;
    }
    fn draw_indexed_primitives(
        &self,
        _: MTLPrimitiveType,
        count: u64,
        width: MTLIndexType,
        i: &u32,
        offset: u64,
    ) {
        let mut s = self.0.borrow_mut();
        let d = Draw {
            scope: s.scope,
            bound: s.current.unwrap(),
            index: *i,
            width,
            offset,
            count,
        };
        s.draws.push(d);
    }
}
fn page(id: u32) -> Geometry {
    Geometry {
        v: id * 10 + 1,
        i: id * 10 + 2,
        index_type: if id == 3 {
            MTLIndexType::UInt16
        } else {
            MTLIndexType::UInt32
        },
    }
}
// Synthetic per-sample witness. Compare the whole update trace and the final
// sample. A reverse-Z tie is won by the later fragment, even across draws.
#[derive(Clone, Debug, PartialEq, Eq)]
struct Sample {
    z: u32,
    hit: (u32, u64),
    rgba: [u8; 4],
}
fn replay(draws: &[Draw]) -> (Vec<(usize, Sample, bool)>, [Option<Sample>; 3]) {
    let mut fb = [None, None, None];
    let mut steps = vec![];
    for d in draws {
        let bytes = match d.width {
            MTLIndexType::UInt16 => 2,
            MTLIndexType::UInt32 => 4,
        };
        let first = d.offset / bytes;
        assert_eq!(d.offset % bytes, 0);
        assert_eq!(d.count % 3, 0);
        for t in (first..first + d.count).step_by(3) {
            for (s, z) in [7, 9 - (t % 3) as u32, 1 + (t % 5) as u32]
                .into_iter()
                .enumerate()
            {
                let v = Sample {
                    z,
                    hit: (d.index, t),
                    rgba: [
                        d.bound.vertex as u8,
                        t as u8,
                        d.scope.pipe,
                        if d.scope.pipe == 3 { 127 } else { 255 },
                    ],
                };
                let won = fb[s].as_ref().is_none_or(|p: &Sample| v.z >= p.z);
                if won {
                    fb[s] = Some(v.clone());
                }
                steps.push((s, v, won));
            }
        }
    }
    (steps, fb)
}
fn pair(run: impl Fn(&Encoder)) -> (usize, usize, Vec<Draw>) {
    let a = Encoder::new(Mode::Original);
    let b = Encoder::new(Mode::Local);
    run(&a);
    run(&b);
    let a = a.0.into_inner();
    let b = b.0.into_inner();
    assert_eq!(a.draws, b.draws);
    assert_eq!(a.binds, a.draws.len());
    assert!(b.binds <= a.binds);
    assert_eq!(replay(&a.draws), replay(&b.draws));
    (a.binds, b.binds, a.draws)
}
#[test]
fn empty_page_and_original_order() {
    let (a, b, d) = pair(|e| {
        e.visit(1);
        subset(&page(1), e, &[], |_| true);
        reflected_runs(
            &page(1),
            e,
            &[Tile {
                far: 0..0,
                visible: true,
            }],
            &[true],
            &2,
            &3,
            |_| true,
        );
        assert_eq!(e.0.borrow().binds, 0);
        for id in [3, 1, 3] {
            e.visit(id);
            e.set_render_pipeline_state(&1);
            let tiles = [3..6, 6..9, 12..15].map(|far| Tile { far, visible: true });
            subset(&page(id), e, &tiles, |t| t.visible);
        }
    });
    assert_eq!((a, b), (6, 3));
    assert_eq!(
        d.iter()
            .map(|x| (x.index, x.offset, x.count))
            .collect::<Vec<_>>(),
        vec![
            (32, 6, 6),
            (32, 24, 3),
            (12, 12, 6),
            (12, 48, 3),
            (32, 6, 6),
            (32, 24, 3)
        ]
    );
}
#[test]
fn mixed_reflection_ties_and_disjoint_runs() {
    let (a, b, d) = pair(|e| {
        e.visit(3);
        let tiles = [3..6, 6..9, 9..12, 15..18].map(|far| Tile { far, visible: true });
        reflected_runs(
            &page(3),
            e,
            &tiles,
            &[true, false, true, true],
            &2,
            &3,
            |t| t.visible,
        );
    });
    assert_eq!((a, b), (4, 3));
    assert_eq!(
        d.iter().map(|x| x.scope.pipe).collect::<Vec<_>>(),
        [2, 3, 2, 2]
    );
    let (steps, fb) = replay(&d);
    assert_eq!(fb[0].as_ref().unwrap().hit, (32, 15));
    assert_eq!(steps[3].1.rgba[3], 127);
    let mut swapped = d.clone();
    swapped.swap(2, 3);
    assert_ne!(fb, replay(&swapped).1);
    let mut merged = d.clone();
    merged[0].count += 3;
    merged.remove(1);
    assert_ne!(steps, replay(&merged).0);
}
#[test]
fn overwritten_slot_breaks_naive_flag() {
    for other in [
        Binding {
            slot: 0,
            vertex: 99,
            offset: 0,
        },
        Binding {
            slot: 0,
            vertex: 31,
            offset: 24,
        },
    ] {
        let run = |e: &Encoder| {
            e.visit(3);
            page(3).draw(e, 3..6);
            e.overwrite(other); // cover bytes, aircraft, alias or an unaudited call
            page(3).draw(e, 9..12);
        };
        let (a, b, original) = pair(run);
        assert_eq!((a, b), (2, 2));
        let bad = Encoder::new(Mode::StaleFlag);
        run(&bad);
        assert_ne!(original, bad.0.into_inner().draws);
    }
}
#[test]
fn lifetime_and_binding_boundaries() {
    let (a, b, _) = pair(|e| {
        e.visit(3);
        page(3).draw(e, 0..3);
        for edit in 0..8 {
            let mut s = e.0.borrow_mut();
            match edit {
                0 => s.scope.encoder += 1,
                1 => s.scope.pass += 1,
                2 => s.scope.scene += 1,
                3 => s.scope.frame += 1,
                4 => s.scope.layout += 1,
                _ => (),
            }
            drop(s);
            if edit == 5 {
                e.visit(3)
            }
            if edit == 6 {
                e.set_render_pipeline_state(&1)
            }
            page(if edit == 7 { 1 } else { 3 }).draw(e, 3..6);
        }
    });
    assert_eq!((a, b), (9, 9));
}
#[test]
fn visibility_and_material_matrix() {
    let mut n = 0;
    for id in [1, 3] {
        for mask in 0..8 {
            for dry in 0..8 {
                let tiles = [0, 1, 2].map(|i| Tile {
                    far: (3 + i * 3)..(6 + i * 3),
                    visible: mask & (1 << i) != 0,
                });
                let flags = [0, 1, 2].map(|i| dry & (1 << i) != 0);
                pair(|e| {
                    e.visit(id);
                    subset(&page(id), e, &tiles, |t| t.visible);
                    e.visit(id);
                    reflected_runs(&page(id), e, &tiles, &flags, &2, &3, |t| t.visible);
                });
                n += 1;
            }
        }
    }
    assert_eq!(n, 128);
    println!("{n} synthetic visibility/dry/width combinations, no real mirror evidence");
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
mod world {pub mod survey {use crate::{Range,Tile};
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
}}}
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

