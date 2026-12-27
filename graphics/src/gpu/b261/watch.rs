//! The GPU keeps a sticky counter per owner, including between observations.
//! Reuse the caller's existing submission. The callback owns its generation
//! and can outlive the renderer without updating a new city.
use super::{buffer, w, Batch, Scene, U};
use std::{
    cell::Cell,
    sync::{
        atomic::{AtomicBool, AtomicU32, AtomicU64, Ordering::Relaxed},
        Arc,
    },
};
const WIDTH: u64 = 16;
const EVERY: u32 = 60;
#[derive(Default)]
pub(super) struct Gauge {
    active: Cell<bool>,
    frames: Cell<u32>,
    observed: Arc<Observed>,
}
#[derive(Default)]
struct Observed {
    pending: AtomicBool,
    reported_leaf: AtomicBool,
    reported_rejected: AtomicBool,
    all_leaf: AtomicU64,
    rejected: AtomicU64,
    flags: AtomicU32,
    missed: AtomicU64,
}
#[derive(Default, Debug, PartialEq)]
struct Counts {
    all_leaf: u64,
    rejected: u64,
    flags: u32,
    affected: Alerts,
}
#[derive(Clone, Copy, Default, Debug, PartialEq)]
struct Alerts {
    leaf: Option<usize>,
    rejected: Option<usize>,
}
impl Counts {
    fn read(ids: &[usize], rows: &[[u32; 4]]) -> Self {
        let mut out = Self::default();
        for (&id, &[recovered, rejected, flags, _first]) in ids.iter().zip(rows) {
            if recovered == 0 && rejected == 0 {
                continue;
            }
            out.all_leaf += u64::from(recovered);
            out.rejected += u64::from(rejected);
            out.flags |= flags;
            if recovered != 0 {
                out.affected.leaf.get_or_insert(id);
            }
            if rejected != 0 {
                out.affected.rejected.get_or_insert(id);
            }
        }
        out
    }
}
impl Observed {
    fn update(&self, counts: &Counts) -> Alerts {
        if counts.affected == Alerts::default() {
            return Alerts::default();
        }
        // Every snapshot contains all owners. Never add the same event twice,
        // even if a final asynchronous observation completes out of order.
        self.all_leaf.fetch_max(counts.all_leaf, Relaxed);
        self.rejected.fetch_max(counts.rejected, Relaxed);
        self.flags.fetch_or(counts.flags, Relaxed);
        // A full-leaf recovery can precede an undrawable batch by many frames.
        // Each class owns its notice, including when both arrive in one sample.
        Alerts {
            leaf: counts.affected.leaf.filter(|_| !self.reported_leaf.swap(true, Relaxed)),
            rejected: counts.affected.rejected.filter(|_| !self.reported_rejected.swap(true, Relaxed)),
        }
    }
    fn values(&self) -> (u64, u64, u32, u64) {
        (
            self.all_leaf.load(Relaxed),
            self.rejected.load(Relaxed),
            self.flags.load(Relaxed),
            self.missed.load(Relaxed),
        )
    }
}
pub(in super::super) struct Ticket {
    buffer: w::Buffer,
    owners: Vec<usize>,
    observed: Arc<Observed>,
    releases: bool,
}
impl Drop for Ticket {
    fn drop(&mut self) {
        if self.releases {
            self.observed.pending.store(false, Relaxed);
        }
    }
}
impl Ticket {
    pub(in super::super) fn submitted(self) {
        let source = self.buffer.clone();
        source.slice(..).map_async(w::MapMode::Read, move |result| {
            if result.is_err() {
                if self.observed.missed.fetch_add(1, Relaxed) == 0 {
                    eprintln!("[B261] GPU recovery counters unavailable for this sample");
                }
                return;
            }
            let data = self.buffer.slice(..).get_mapped_range();
            let counts = Counts::read(&self.owners, bytemuck::cast_slice(&data));
            drop(data);
            self.buffer.unmap();
            let notices = self.observed.update(&counts);
            if let Some(owner) = notices.leaf {
                eprintln!("[B261 GPU recovery] event=all_leaf owner={owner} all_leaf={} rejected={} flags={} (batch dispatches, cumulative per scene)",counts.all_leaf,counts.rejected,counts.flags);
            }
            if let Some(owner) = notices.rejected {
                eprintln!("[B261 GPU recovery] event=rejected owner={owner} all_leaf={} rejected={} flags={} (batch dispatches, cumulative per scene)",counts.all_leaf,counts.rejected,counts.flags);
            }
        });
    }
}
impl Gauge {
    pub(super) fn active(&self) {
        self.active.set(true);
    }
    fn due(&self, last: bool) -> bool {
        let active = self.active.replace(false);
        if !active && !last {
            return false;
        }
        let n = self.frames.get();
        if active {
            self.frames.set(n.wrapping_add(1));
        }
        (last && (n != 0 || active)) || (active && n % EVERY == 0)
    }
}
impl Scene {
    pub(in super::super) fn health(&self) -> (u64, u64, u32, u64) {
        self.gauge.observed.values()
    }
    pub(in super::super) fn sample(
        &self,
        d: &w::Device,
        e: &mut w::CommandEncoder,
        last: bool,
    ) -> Option<Ticket> {
        if !self.gauge.due(last) {
            return None;
        }
        let observed = &self.gauge.observed;
        if !last && observed.pending.load(Relaxed) {
            return None;
        }
        let mut owners = Vec::new();
        for (id, page) in self.pages.iter().enumerate() {
            let Some(page) = page else {
                continue;
            };
            // A follower shares the owner's command and has zero capacity.
            if page.capacity == 0 {
                continue;
            }
            #[allow(irrefutable_let_patterns)]
            if let Batch::Gpu { args, .. } = &page.batch {
                owners.push((id, args));
            }
        }
        if owners.is_empty() {
            return None;
        }
        let releases = !observed.pending.swap(true, Relaxed);
        if !releases && !last {
            return None;
        }
        let out = buffer(
            d,
            "B261 sticky GPU counters",
            WIDTH * owners.len() as u64,
            U::MAP_READ | U::COPY_DST,
        );
        for (slot, &(_, args)) in owners.iter().enumerate() {
            e.copy_buffer_to_buffer(args, 24, &out, WIDTH * slot as u64, WIDTH);
        }
        Some(Ticket {
            buffer: out,
            owners: owners.into_iter().map(|p| p.0).collect(),
            observed: observed.clone(),
            releases,
        })
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn b261_sticky_faults_are_cumulative_and_generation_local() {
        let ids = [0usize, 1, 12];
        let s = Observed::default();
        let zero = Counts::read(&ids, &[[0; 4]; 3]);
        assert_eq!(s.update(&zero), Alerts::default());
        assert_eq!(s.values(), (0, 0, 0, 0));
        let older = Counts::read(&ids, &[[0; 4], [1, 0, 8, 8], [0; 4]]);
        let latest = Counts::read(&ids, &[[0; 4], [5, 0, 9, 8], [1, 2, 6, 2]]);
        assert_eq!(latest.affected, Alerts { leaf: Some(1), rejected: Some(12) });
        assert_eq!(s.update(&latest), latest.affected);
        for value in [&latest, &zero, &older] {
            assert_eq!(s.update(value), Alerts::default());
        }
        assert_eq!(s.values(), (6, 2, 15, 0));
        let next = Observed::default();
        assert_eq!(next.update(&older), older.affected);
        assert_eq!(next.values(), (1, 0, 8, 0));
        let saturated = Counts::read(&ids, &[[u32::MAX, 0, 8, 8]; 3]);
        assert_eq!(next.update(&saturated), Alerts::default());
        assert_eq!(next.values(), (u64::from(u32::MAX) * 3, 0, 8, 0));
    }
    #[test]
    fn b261_leaf_and_rejection_alerts_are_independent() {
        let ids = [1, 12];
        let leaf = Counts::read(&ids, &[[1, 0, 8, 8], [0; 4]]);
        let reject = Counts::read(&ids, &[[0; 4], [0, 1, 4, 4]]);
        let both = Counts::read(&ids, &[[1, 0, 8, 8], [0, 1, 4, 4]]);
        let same = Counts::read(&ids, &[[2, 3, 12, 8], [0; 4]]);
        let empty = Alerts::default();
        for (first, second) in [(&leaf, &reject), (&reject, &leaf)] {
            let o = Observed::default();
            assert_eq!(o.update(first), first.affected);
            assert_eq!(o.update(first), empty);
            assert_eq!(o.update(&both), second.affected);
            assert_eq!(o.update(second), empty);
            assert_eq!(o.update(&both), empty);
            assert_eq!(o.values(), (1, 1, 12, 0));
        }
        let o = Observed::default();
        assert_eq!(o.update(&same), Alerts { leaf: Some(1), rejected: Some(1) });
        assert_eq!(o.update(&same), empty);
        assert_eq!(o.values(), (2, 3, 12, 0));
    }
    #[test]
    fn b261_sample_first_live_every_sixty_and_last() {
        let gauge = Gauge::default();
        assert!(!gauge.due(true));
        for i in 0..195 {
            assert!(!gauge.due(false));
            gauge.active();
            assert_eq!(gauge.due(false), i % 60 == 0);
        }
        assert!(gauge.due(true));
    }
}
