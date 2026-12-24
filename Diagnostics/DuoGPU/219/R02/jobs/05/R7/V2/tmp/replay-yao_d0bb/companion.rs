//! One offline VO frame, with V-B explicitly requested. Never a run seal.
//! Selection comes from the original CPU traversal. Receipt is independently
//! recorded at completion. Missing input is distinct from a completed empty tap.
use crate::{
    binding219::{audit, Capture, Plan, ReadbackOnly},
    hiz_math::{Layout, MAX_QUERIES},
    v3_core::{self as core, Draw, Page, Slot, Totals, GROUP},
};
use std::ops::Range;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Programs {
    R5Frozen,
    R6Used {
        seq: u64,
        generation: u64,
        installed: u64,
    },
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Frame {
    pub programs: Programs,
    pub serial: u32,
    pub world: u64,
    pub seal: u64,
    pub command: u64,
    pub size: [u32; 2],
    pub vp: [u32; 16],
    pub origin: [u32; 4],
    pub period: u8,
    pub library: u8,
}
#[derive(Clone, Copy)]
pub struct Visit<'a> {
    pub object: usize,
    pub page: usize,
    pub generation: u64,
    pub width: u32,
    pub indices: u32,
    pub selected: &'a [(usize, Range<u32>, u32)], // tile, far, reach bits
}

pub struct Selection<'a> {
    pub frame: Frame,
    pub pages: &'a [Page],
    pub visits: &'a [Visit<'a>], // exactly base plus every compact page, in order
    pub slots: &'a [Slot],
}
#[derive(Clone, Copy)]
pub struct Receipt<'a> {
    pub completed: Option<Frame>,
    pub pages: &'a [Page],
    pub tap: Option<&'a [Slot]>,
    pub draws: Option<&'a [Draw]>,
    pub totals: Totals,
    pub va: &'a [Vec<u64>],
    pub vb: Option<Capture<'a>>,
}

#[derive(Debug, PartialEq, Eq)]
pub enum Diagnostic {
    EmptyVaOnly,
    Readback(ReadbackOnly),
}

fn same_slots(a: &[Slot], b: &[Slot]) -> bool {
    a.len() == b.len()
        && a.iter().zip(b).all(|(x, y)| {
            x.page == y.page
                && x.tile == y.tile
                && x.parent == y.parent
                && x.first == y.first
                && x.count == y.count
                && x.plane == y.plane
                && x.bounds.map(f32::to_bits) == y.bounds.map(f32::to_bits)
        })
}

pub fn inspect(
    s: &Selection<'_>,
    r: Receipt<'_>,
    plan: Option<&Plan<'_>>,
) -> Result<Diagnostic, String> {
    let f = s.frame;
    let n = s.slots.len();
    let vp = f.vp.map(f32::from_bits);
    let origin = f.origin.map(f32::from_bits);
    if let Programs::R6Used {
        seq,
        generation,
        installed,
    } = f.programs
    {
        if seq == 0 || generation == 0 || generation != installed {
            return Err("unbound program instance".into());
        }
    }
    if r.completed != Some(f)
        || !(1..=core::FRAMES).contains(&f.serial)
        || f.command == 0
        || !vp.iter().chain(&origin).all(|x| x.is_finite())
        || origin[3] != 0.
        || [vp[2], vp[6], vp[10]] != [0.; 3]
        || !(0.01..=16.).contains(&vp[14])
        || f.world == 0
        || f.seal == 0
        || f.size[0] < 2
        || Layout::new(f.size).is_none()
        || f.period > 1
        || !(f.library == 1 || f.library == 2 + f.period)
        || n > MAX_QUERIES
        || s.pages != r.pages
        || s.visits.len() != core::FROZEN.len() + 1
        || !r.tap.is_some_and(|t| same_slots(s.slots, t))
        || r.va.len() != n.div_ceil(GROUP).max(1)
    {
        return Err("stale, incomplete or unsupported frame".into());
    }
    core::inventory(s.pages)?;
    let mut original = core::Summary::default();
    let mut parents = Vec::new();
    let mut draws = Vec::new();
    for (i, v) in s.visits.iter().enumerate() {
        if v.page != i
            || v.object == 0
            || s.visits[..i].iter().any(|x| x.object == v.object)
            || v.indices == 0
            || v.indices % 3 != 0
        {
            return Err("missing or repeated original page".into());
        }
        if i != 0 {
            let p = s.pages[i - 1];
            if (p.generation, p.main_width, p.indices) != (v.generation, v.width, v.indices) {
                return Err("wrong original upload".into());
            }
        }
        for (tile, ix, _) in v.selected {
            if ix.end > v.indices || (i != 0 && *tile >= s.pages[i - 1].tiles) {
                return Err("invalid original selection".into());
            }
            if i != 0 {
                parents.push((i, *tile, ix.clone()));
            }
        }
        for range in original.page(i, v.generation, v.width, v.selected.iter().cloned())? {
            draws.push(Draw {
                object: v.object,
                generation: v.generation,
                width: v.width.into(),
                range,
            });
        }
    }
    core::actual(&draws, r.draws)?;
    if core::coverage(s.pages, &parents, s.slots)? != r.totals {
        return Err("V1/VA counts".into());
    }
    if n == 0 {
        if r.vb.is_some() || plan.is_some() {
            return Err("unexpected empty-frame VB payload".into());
        }
        core::controls(&r.va[0], 0)?;
        return Ok(Diagnostic::EmptyVaOnly);
    }
    let (Some(p), Some(c)) = (plan, r.vb) else {
        return Err("absent VB on nonempty selection".into());
    };
    if p.command != f.command
        || p.vp.map(f32::to_bits) != f.vp
        || p.origin.map(f32::to_bits) != f.origin
        || p.stamp[1] != f.serial
        || p.size != f.size
        || p.pages != s.pages
        || p.parents != parents
        || !same_slots(s.slots, p.slots)
        || c.clear != r.va
    {
        return Err("unrelated VB plan or clear counts".into());
    }
    for (g, chunk) in s.slots.chunks(GROUP).enumerate() {
        for (slot, &hits) in chunk.iter().zip(core::controls(&r.va[g], chunk.len())?) {
            core::reject_hit(slot, hits)?;
            if hits > u64::from(f.size[0]) * u64::from(f.size[1]) * u64::from(slot.count / 3) {
                return Err("impossible VA sample count".into());
            }
        }
    }
    audit(p, c).map(Diagnostic::Readback)
}

// Offline continuity only. The terminal, callback and file ledgers remain mandatory.
// A cancelled command never reaches push; any invalid receipt poisons this sequence.
#[derive(Default)]
pub struct Sequence {
    serial: u32,
    failed: bool,
    first: Option<Frame>,
    pages: Vec<Page>,
    commands: std::collections::HashSet<u64>,
    ticket: Option<(u32, u32)>,
    va: core::Evidence,
    vb: core::Evidence,
}
impl Sequence {
    pub fn push(
        &mut self,
        s: &Selection<'_>,
        r: Receipt<'_>,
        plan: Option<&Plan<'_>>,
    ) -> Result<Diagnostic, String> {
        if self.failed {
            return Err("sequence already invalid".into());
        }
        self.failed = true;
        let f = s.frame;
        if self.serial + 1 != f.serial || !self.commands.insert(f.command) {
            return Err("out of order or duplicate command token".into());
        }
        let verdict = inspect(s, r, plan)?;
        if let Some(first) = self.first {
            if first.programs != f.programs
                || first.world != f.world
                || first.seal != f.seal
                || first.size != f.size
                || first.period != f.period
                || first.library != f.library
                || self.pages != s.pages
            {
                return Err("frozen snapshot changed".into());
            }
        } else {
            self.first = Some(f);
            self.pages = s.pages.to_vec();
        }
        if let (Some(p), Some(c)) = (plan, r.vb) {
            let [generation, _, view, table] = p.stamp;
            if self
                .ticket
                .is_some_and(|(old, last)| old != generation || view <= last)
            {
                return Err("stale VB ticket".into());
            }
            self.ticket = Some((generation, table));
            for (i, slot) in s.slots.iter().enumerate() {
                let (g, j) = (i / GROUP, i % GROUP + 1);
                self.va.note(f.serial, slot.plane != 0, r.va[g][j]);
                self.vb
                    .note(f.serial, c.rows[i].meta[1] != 0, c.direct[g][j]);
            }
        }
        self.serial = f.serial;
        self.failed = false;
        Ok(verdict)
    }
    pub fn controls_complete(&self) -> bool {
        !self.failed && self.serial == core::FRAMES && self.va.complete() && self.vb.complete()
    }
}
