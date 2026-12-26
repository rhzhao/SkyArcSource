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
    reported: AtomicBool,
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
    first_owner: Option<(usize, u32)>,
}
impl Counts {
    fn read(ids: &[usize], rows: &[[u32; 4]]) -> Self {
        let mut out = Self::default();
        for (&id, &[recovered, rejected, flags, first]) in ids.iter().zip(rows) {
            if recovered == 0 && rejected == 0 {
                continue;
            }
            out.all_leaf += u64::from(recovered);
            out.rejected += u64::from(rejected);
            out.flags |= flags;
            out.first_owner.get_or_insert((id, first));
        }
        out
    }
}
impl Observed {
    fn update(&self, counts: &Counts) -> bool {
        if counts.first_owner.is_none() {
            return false;
        }
        // Every snapshot contains all owners. Never add the same event twice,
        // even if a final asynchronous observation completes out of order.
        self.all_leaf.fetch_max(counts.all_leaf, Relaxed);
        self.rejected.fetch_max(counts.rejected, Relaxed);
        self.flags.fetch_or(counts.flags, Relaxed);
        !self.reported.swap(true, Relaxed)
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
            if self.observed.update(&counts) {
                let (owner, first) = counts.first_owner.unwrap();
                eprintln!("[B261 GPU recovery] owner={owner} first_status={first} all_leaf={} rejected={} flags={} (batch dispatches, cumulative per scene)",counts.all_leaf,counts.rejected,counts.flags);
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
        assert!(!s.update(&zero));
        assert_eq!(s.values(), (0, 0, 0, 0));
        let older = Counts::read(&ids, &[[0; 4], [1, 0, 8, 8], [0; 4]]);
        let latest = Counts::read(&ids, &[[0; 4], [5, 0, 9, 8], [1, 2, 6, 2]]);
        assert_eq!(latest.first_owner, Some((1, 8)));
        assert!(s.update(&latest));
        for value in [&latest, &zero, &older] {
            assert!(!s.update(value));
        }
        assert_eq!(s.values(), (6, 2, 15, 0));
        let next = Observed::default();
        assert!(next.update(&older));
        assert_eq!(next.values(), (1, 0, 8, 0));
        let saturated = Counts::read(&ids, &[[u32::MAX, 0, 8, 8]; 3]);
        assert!(!next.update(&saturated));
        assert_eq!(next.values(), (u64::from(u32::MAX) * 3, 0, 8, 0));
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
