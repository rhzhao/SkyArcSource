//! Arc07 / Dev macOS diagnostics. A page owns a single optional subset of
//! its own final index buffer. No reuse by tile id across uploads or scenes.
use super::{array, w, Geometry, Mesh, Renderer, Tile, Vertex};
use std::ops::Range;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
enum Mode {
    Base,
    Full,
    Glass,
    Frame,
    Skin,
}

impl Mode {
    fn parse(v: &str) -> Option<Self> {
        match v {
            "base" => Some(Self::Base),
            "full" => Some(Self::Full),
            "glass" => Some(Self::Glass),
            "frame" => Some(Self::Frame),
            "skin" => Some(Self::Skin),
            _ => None,
        }
    }
    fn selective(self) -> bool {
        !matches!(self, Self::Base | Self::Full)
    }
    fn keeps(self, key: usize) -> bool {
        match self {
            Self::Base => false,
            Self::Full => true,
            Self::Glass => key < 7,
            Self::Frame => key < 10,
            Self::Skin => key < OTHER,
        }
    }
}

// Known tags, in cumulative diagnostic order. Never round a procedural wall
// to a veneer. 32.25 / 37.25 are real tags on the mixed fused survey.
const TAGS: [f32; 19] = [
    32., 32.25, 37., 37.25, 49., 59., 63., 33., 34., 35., 38., 39., 40., 41., 42., 43., 44., 45.,
    64.,
];
const OTHER: usize = TAGS.len();
const ANCHORS: [[f32; 3]; 2] = [[2453., 67., -4016.], [2950., 48., -2332.]];

fn key([a, b, c]: [&Vertex; 3]) -> usize {
    let k = a.paint[3];
    if a.part != 3.5 || b.part != 3.5 || c.part != 3.5 || k != b.paint[3] || k != c.paint[3] {
        return OTHER;
    }
    TAGS.iter().position(|&v| v == k).unwrap_or(OTHER)
}

#[derive(Clone, Default)]
struct Census {
    tri: [u32; OTHER + 1],
    // 1 m box against triangle AABBs, purely a geometry routing witness.
    local: [[u32; OTHER + 1]; 2],
}
impl Census {
    fn count(&mut self, v: [&Vertex; 3], k: usize) {
        self.tri[k] += 1;
        for (box_counts, anchor) in self.local.iter_mut().zip(ANCHORS) {
            if (0..3).all(|axis| {
                v.iter().any(|q| q.p[axis] <= anchor[axis] + 1.)
                    && v.iter().any(|q| q.p[axis] >= anchor[axis] - 1.)
            }) {
                box_counts[k] += 1;
            }
        }
    }
    fn accumulate(&mut self, other: &Self, mode: Mode) {
        for i in 0..=OTHER {
            if mode.keeps(i) {
                self.tri[i] += other.tri[i];
                self.local[0][i] += other.local[0][i];
                self.local[1][i] += other.local[1][i];
            }
        }
    }
}
fn labels(c: &[u32; OTHER + 1]) -> String {
    let mut s = String::new();
    for (i, n) in c.iter().enumerate().filter(|(_, n)| **n != 0) {
        if !s.is_empty() {
            s.push(',');
        }
        let label = if i == OTHER {
            "other".into()
        } else {
            TAGS[i].to_string()
        };
        s.push_str(&format!("{label}={n}"));
    }
    if s.is_empty() {
        s.push('-');
    }
    s
}

struct Plan {
    mode: Mode,
    // Aligned with scenery iteration, never indexed by a historical id.
    sub: Box<[Range<u32>]>,
    counts: Option<Box<[Census]>>,
}
impl Plan {
    fn build(m: &Mesh, mode: Mode, log: bool) -> Option<(Self, Vec<u32>)> {
        let mut subset = Vec::new();
        let mut sub = vec![0..0; m.scenery.len()];
        let mut counts = log.then(|| vec![Census::default(); m.scenery.len()].into_boxed_slice());
        let mut last = 0;
        for (n, t) in m.scenery.iter().enumerate() {
            if t.far.start < last
                || t.far.start > t.far.end
                || t.far.len() % 3 != 0
                || t.far.end as usize > m.indices.len()
                || t.reach.is_nan()
                || t.reach <= 0.
            {
                return None;
            }
            last = t.far.end;
            if !t.reach.is_finite() || (!mode.selective() && !log) {
                continue;
            }
            let start = u32::try_from(subset.len()).ok()?;
            for tri in m
                .indices
                .get(t.far.start as usize..t.far.end as usize)?
                .chunks_exact(3)
            {
                let v = [
                    m.vertices.get(tri[0] as usize)?,
                    m.vertices.get(tri[1] as usize)?,
                    m.vertices.get(tri[2] as usize)?,
                ];
                let k = key(v);
                if let Some(stats) = &mut counts {
                    stats[n].count(v, k);
                }
                if mode.selective() && mode.keeps(k) {
                    subset.extend_from_slice(tri);
                }
            }
            sub[n] = start..u32::try_from(subset.len()).ok()?;
        }
        Some((
            Self {
                mode,
                sub: sub.into_boxed_slice(),
                counts,
            },
            subset,
        ))
    }

    /// Keep base and accepted subset in page order. In particular, never
    /// append the distant strips after all the near strips at equal depth.
    fn runs(
        &self,
        tiles: &[Tile],
        pure35: &[bool],
        in_view: impl Fn(&Tile) -> bool,
        near: impl Fn(&Tile) -> bool,
        mut emit: impl FnMut(bool, bool, Range<u32>),
    ) {
        let mut pending: Option<(bool, bool, Range<u32>)> = None;
        for (n, t) in tiles.iter().enumerate() {
            if !in_view(t) {
                continue;
            }
            let extra = t.reach.is_finite() && !near(t);
            let ix = if extra { &self.sub[n] } else { &t.far };
            if ix.is_empty() {
                continue;
            }
            let pure = pure35.get(n).copied().unwrap_or(false);
            if let Some((was_extra, all_pure, prev)) = &mut pending {
                if extra == *was_extra && prev.end == ix.start {
                    prev.end = ix.end;
                    *all_pure &= pure;
                    continue;
                }
            }
            if let Some((source, route, r)) = pending.replace((extra, pure, ix.clone())) {
                emit(source, route, r);
            }
        }
        if let Some((source, route, r)) = pending {
            emit(source, route, r);
        }
    }
}

pub(super) struct Page {
    plan: Plan,
    buffer: Option<w::Buffer>,
    bytes: usize,
}
impl Page {
    pub(super) fn new(d: &w::Device, m: &Mesh) -> Option<Box<Self>> {
        if !m.tiles.is_empty() || !m.scenery.iter().any(|t| t.reach.is_finite()) {
            return None;
        }
        let mode = Mode::parse(&std::env::var("SKY261_A").ok()?)?;
        let log = std::env::var("SKY261_A_LOG").as_deref() == Ok("1");
        if mode == Mode::Base && !log {
            return None;
        }
        let Some((plan, subset)) = Plan::build(m, mode, log) else {
            eprintln!("SKY261_A fallback invalid_page mode={mode:?}");
            return None;
        };
        let bytes = std::mem::size_of_val(subset.as_slice());
        if bytes as u64 > d.limits().max_buffer_size {
            eprintln!("SKY261_A fallback max_buffer_size mode={mode:?} bytes={bytes}");
            return None;
        }
        let buffer = (!subset.is_empty()).then(|| {
            array(
                d,
                "Arc07 main facade subset",
                &subset,
                w::BufferUsages::INDEX,
            )
        });
        Some(Box::new(Self {
            plan,
            buffer,
            bytes,
        }))
    }

    fn report(
        &self,
        renderer: &Renderer,
        g: &Geometry,
        time: f32,
        in_view: impl Fn(&Tile) -> bool,
        near: impl Fn(&Tile) -> bool,
    ) {
        let Some(counts) = &self.plan.counts else {
            return;
        };
        let mode = self.plan.mode;
        let page = renderer
            .places
            .iter()
            .position(|p| std::ptr::eq(p, g))
            .unwrap();
        let (mut potential, mut extra) = (Census::default(), Census::default());
        let (mut near_tri, mut far_tiles, mut extra_tiles) = (0u64, 0, 0);
        for (n, t) in g.scenery.iter().enumerate() {
            if !in_view(t) {
                continue;
            }
            if near(t) {
                near_tri += t.far.len() as u64 / 3;
                continue;
            }
            far_tiles += 1;
            potential.accumulate(&counts[n], Mode::Full);
            extra.accumulate(&counts[n], mode);
            if mode == Mode::Full || !self.plan.sub[n].is_empty() {
                extra_tiles += 1;
            }
            if counts[n].local.iter().flatten().any(|v| *v != 0) {
                let mut local = Census::default();
                local.accumulate(&counts[n], mode);
                eprintln!("SKY261_A anchor mode={mode:?} t={time:.6} page={page} tile={} reach={} ix={}..{} L={} R={} add_L={} add_R={}",
                    t.id,t.reach,t.far.start,t.far.end,labels(&counts[n].local[0]),labels(&counts[n].local[1]),labels(&local.local[0]),labels(&local.local[1]));
            }
        }
        eprintln!("SKY261_A main mode={mode:?} t={time:.6} page={page} facade={} pure_pipeline={} subset_bytes={} base_tri={near_tri} far_tiles={far_tiles} add_tiles={extra_tiles} far_tri={} add_tri={} far_by_tag={} add_by_tag={}",
            g.facade,!g.facade && renderer.city_pure35.is_some(),self.bytes,potential.tri.iter().sum::<u32>(),extra.tri.iter().sum::<u32>(),labels(&potential.tri),labels(&extra.tri));
    }

    /// None resumes existing draws. Full uses the original draw code, removing
    /// only its distance test and keeping the fog cutoff and all four planes.
    pub(super) fn full(&self) -> bool {
        self.plan.mode == Mode::Full
    }
    pub(super) fn selective_draw(
        &self,
        renderer: &Renderer,
        g: &Geometry,
        p: &mut w::RenderPass,
        time: f32,
        in_view: impl Fn(&Tile) -> bool,
        near: impl Fn(&Tile) -> bool,
    ) -> Option<u64> {
        self.report(renderer, g, time, &in_view, &near);
        let subset = self.buffer.as_ref()?;
        let pure = if !g.facade {
            renderer.city_pure35.as_ref()
        } else {
            None
        };
        let (mut bound_extra, mut bound_pure, mut submitted) = (false, false, 0u64);
        self.plan.runs(
            &g.scenery,
            &g.pure35,
            in_view,
            near,
            |extra, is_pure, ix| {
                if extra != bound_extra {
                    if extra {
                        p.set_index_buffer(subset.slice(..), w::IndexFormat::Uint32);
                    } else {
                        p.set_index_buffer(g.i.slice(..), g.index_format);
                    }
                    bound_extra = extra;
                }
                if let Some(pipe) = pure {
                    if is_pure != bound_pure {
                        p.set_pipeline(if is_pure {
                            &pipe.main
                        } else {
                            &renderer.city[0].main
                        });
                        bound_pure = is_pure;
                    }
                }
                submitted += ix.len() as u64;
                p.draw_indexed(ix, 0, 0..1);
            },
        );
        Some(submitted)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn mesh(tags: &[f32]) -> Mesh {
        let mut m = Mesh::default();
        for (id, &w) in tags.iter().enumerate() {
            let first = m.indices.len() as u32;
            for _ in 0..3 {
                m.vertices.push(Vertex {
                    p: ANCHORS[id % 2],
                    n: [1., 0., 0.],
                    paint: [0., 0., 0., w],
                    part: 3.5,
                });
            }
            m.indices.extend([first + 1, first + 2, first]);
            m.scenery.push(Tile {
                id,
                center: Default::default(),
                radius: 1.,
                reach: 2500.,
                far: first..first + 3,
            });
        }
        m
    }

    #[test]
    fn exact_tags_and_original_index_order() {
        let mut m = mesh(&[
            32.25, 37.25, 49., 59., 63., 33., 34., 35., 38., 39., 45., 64., 2.25, 3.25, 46.,
            32.125, 32., 33., 39.,
        ]);
        m.vertices[16 * 3].part = 3.51;
        m.vertices[17 * 3 + 1].paint[3] = 34.;
        m.vertices[18 * 3].paint[3] = f32::NAN;
        let indices = m.indices.clone();
        for (mode, n) in [(Mode::Glass, 5), (Mode::Frame, 8), (Mode::Skin, 12)] {
            let (plan, subset) = Plan::build(&m, mode, true).unwrap();
            assert_eq!(subset, &m.indices[..n * 3]);
            assert_eq!(plan.counts.as_ref().unwrap()[9].local[1][11], 1);
            assert_eq!(plan.counts.as_ref().unwrap()[0].local[0][1], 1);
        }
        for mode in [Mode::Full, Mode::Base] {
            let (plan, subset) = Plan::build(&m, mode, false).unwrap();
            assert!(subset.is_empty() && plan.counts.is_none());
        }
        assert_eq!(m.indices, indices);
        assert_eq!(Mode::parse("unexpected"), None);
        assert_eq!(Mode::parse("glass"), Some(Mode::Glass));
    }

    #[test]
    fn ordered_visibility_and_distance_exhaustive() {
        let mut m = mesh(&[32., 33., 2.25, 39., 37.25, 35., 45.]);
        m.scenery[0].reach = f32::INFINITY;
        m.scenery[5].reach = 5000.;
        m.scenery[6].reach = 10000.;
        let pure = [false, true, false, true, true, false, true];
        for (mode, selected) in [
            (
                Mode::Glass,
                [false, false, false, false, true, false, false],
            ),
            (Mode::Frame, [false, true, false, false, true, true, false]),
            (Mode::Skin, [false, true, false, true, true, true, true]),
        ] {
            let (plan, subset) = Plan::build(&m, mode, true).unwrap();
            for state in 0..3usize.pow(7) {
                let status = |i: usize| state / 3usize.pow(i as u32) % 3;
                let in_view = |t: &Tile| status(t.id) != 0;
                let near = |t: &Tile| status(t.id) == 1 || t.reach.is_infinite();
                let mut expected = vec![];
                let mut counted = 0usize;
                for t in &m.scenery {
                    if in_view(t) && (near(t) || selected[t.id]) {
                        expected.extend_from_slice(
                            &m.indices[t.far.start as usize..t.far.end as usize],
                        );
                        if !near(t) {
                            counted += 1;
                        }
                    }
                }
                let mut actual = vec![];
                let mut added = 0;
                plan.runs(&m.scenery, &pure, in_view, near, |extra, fast, r| {
                    let src = if extra { &subset } else { &m.indices };
                    let ix = &src[r.start as usize..r.end as usize];
                    assert_eq!(fast, ix.iter().all(|&i| pure[i as usize / 3]));
                    if extra {
                        added += ix.len() / 3;
                    }
                    actual.extend_from_slice(ix);
                });
                assert_eq!(actual, expected, "state={state}, mode={mode:?}");
                assert_eq!(added, counted);
            }
        }
    }

    #[test]
    fn compacted_multi_material_tile_keeps_triangle_winding_and_skips_empty() {
        let mut m = mesh(&[33., 32.25, 3.25, 37.25, 39., 1.25]);
        m.scenery.truncate(2);
        m.scenery[0].far = 0..15;
        m.scenery[1].far = 15..18;
        let (plan, subset) = Plan::build(&m, Mode::Glass, true).unwrap();
        assert_eq!(subset, [4, 5, 3, 10, 11, 9]);
        assert_eq!(&*plan.sub, &[0..6, 6..6]);
        let mut calls = vec![];
        plan.runs(
            &m.scenery,
            &[],
            |_| true,
            |_| false,
            |a, b, r| calls.push((a, b, r)),
        );
        assert_eq!(calls, [(true, false, 0..6)]);
        let mut actual = Census::default();
        actual.accumulate(&plan.counts.unwrap()[0], Mode::Glass);
        assert_eq!(labels(&actual.tri), "32.25=1,37.25=1");
    }

    #[test]
    fn malformed_ranges_and_bad_indices_fall_back() {
        let mut m = mesh(&[32., 39.]);
        for bad in [0..9, 0..1, 0..6, 1..0] {
            m.scenery[0].far = bad;
            assert!(Plan::build(&m, Mode::Glass, false).is_none());
        }
        m.scenery[0].far = 0..3;
        m.scenery[1].reach = f32::NAN;
        assert!(Plan::build(&m, Mode::Glass, false).is_none());
        m.scenery[1].reach = 2500.;
        m.indices[4] = u32::MAX;
        assert!(Plan::build(&m, Mode::Glass, false).is_none());
    }
}
