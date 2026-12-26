//! Opt-in constructor diagnostics and direct binding. Stage totals are
//! inclusive and may be nested. No clock is called in the per-frame path.
use super::{Mesh, Scene};
use std::{
    cell::RefCell,
    time::{Duration, Instant},
};
use wgpu as w;

#[derive(Clone, Copy)]
pub(in super::super) enum Phase {
    Compute,
    Terrain,
    Districts,
    Source,
    Base,
    Transitions,
    Upload,
    Shared,
    Original,
    Publication,
}
const LABELS: [&str; 10] = [
    "compute",
    "terrain_check",
    "districts",
    "read_district",
    "read_base",
    "transition",
    "upload",
    "remap",
    "original",
    "publish",
];
#[derive(Default)]
struct Timings {
    elapsed: [Duration; 10],
    calls: [u32; 10],
    saved: u64,
}
thread_local! {
    static CONSTRUCTION:RefCell<Option<Timings>>=const{RefCell::new(None)};
}

pub(in super::super) struct Construction(Option<Instant>);
impl Construction {
    pub(in super::super) fn begin() -> Self {
        if !cfg!(target_os = "macos") || std::env::var("SKY261_B_START").as_deref() != Ok("1") {
            return Self(None);
        }
        CONSTRUCTION.with(|p| *p.borrow_mut() = Some(Timings::default()));
        Self(Some(Instant::now()))
    }
}
impl Drop for Construction {
    fn drop(&mut self) {
        if let Some(start) = self.0 {
            let totals = CONSTRUCTION.with(|p| p.borrow_mut().take());
            if let Some(t) = totals {
                let labels = LABELS
                    .iter()
                    .enumerate()
                    .map(|(i, label)| {
                        format!(
                            "{label}={}x{:.2}",
                            t.calls[i],
                            t.elapsed[i].as_secs_f64() * 1000.
                        )
                    })
                    .collect::<Vec<_>>()
                    .join(" ");
                eprintln!(
                    "[B261 start] total_ms={:.2} skipped_original_bytes={} calls_x_sum_ms {labels}",
                    start.elapsed().as_secs_f64() * 1000.,
                    t.saved
                );
            }
        }
    }
}
struct Timer(Phase, Instant);
impl Drop for Timer {
    fn drop(&mut self) {
        let k = self.0 as usize;
        let elapsed = self.1.elapsed();
        CONSTRUCTION.with(|p| {
            if let Some(t) = p.borrow_mut().as_mut() {
                t.elapsed[k] += elapsed;
                t.calls[k] += 1;
            }
        });
    }
}
pub(in super::super) fn timed<T>(phase: Phase, f: impl FnOnce() -> T) -> T {
    let _timer = CONSTRUCTION.with(|p| p.borrow().is_some().then(|| Timer(phase, Instant::now())));
    f()
}

// The renderer under construction is private. If a later page or publication
// fails, release every provisional binding before the embedded districts are
// replayed. A previously ordinary base is preserved, including live lake data.
pub(in super::super) fn settle<T>(
    places: &mut Vec<T>,
    district_direct: bool,
    base_direct: bool,
    accepted: bool,
    replay: impl FnOnce(Option<T>, &mut Vec<T>),
) {
    if accepted || !(district_direct || base_direct) {
        return;
    }
    let original_base = (!base_direct).then(|| places.swap_remove(0));
    places.clear();
    CONSTRUCTION.with(|p| {
        if let Some(t) = p.borrow_mut().as_mut() {
            t.saved = 0;
        }
    });
    eprintln!("[B261] discarded staged direct buffers, replaying Dev259 city bindings");
    timed(Phase::Original, || replay(original_base, places));
}
#[cfg(test)]
mod direct_checks {
    use super::*;
    #[test]
    fn b261_r4_rollback_every_late_failure() {
        // An id with the high bit set models a direct binding. Fail every
        // district in order, then the mixed page and finally publication.
        let source = (0u32..=22).collect::<Vec<_>>();
        for prefix in 0..=22 {
            for base in [false, true] {
                let mut places = source.clone();
                if base {
                    places[0] |= 1 << 31;
                }
                for slot in places.iter_mut().skip(1).take(prefix) {
                    *slot |= 1 << 31;
                }
                let accepted = places.clone();
                settle(&mut places, prefix > 0, base, true, |_, _| {
                    panic!("published twice")
                });
                assert_eq!(places, accepted);
                let mut replayed = false;
                settle(&mut places, prefix > 0, base, false, |old, out| {
                    assert!(out.is_empty());
                    assert_eq!(old, (!base).then_some(0));
                    replayed = true;
                    out.extend_from_slice(&source);
                });
                assert_eq!(replayed, prefix > 0 || base);
                assert_eq!(places, source);
            }
        }
    }
}

impl Scene {
    // Prepared handles are private to the pending generation until settle.
    pub(in super::super) fn stream(
        &self,
        id: usize,
        mesh: &Mesh,
    ) -> Option<(w::Buffer, w::Buffer)> {
        if !self.direct {
            return None;
        }
        let page = self.pages.get(id)?.as_ref()?;
        let original = page.original.as_ref()?;
        let stride = if id == 0 { 28 } else { 24 };
        let small = crate::world::stream::small_indices(mesh);
        let ibytes = (mesh.indices.len() as u64 * if small { 2 } else { 4 })
            .next_multiple_of(w::COPY_BUFFER_ALIGNMENT);
        let bytes = mesh.vertices.len() as u64 * stride + ibytes;
        page.skipped.set(bytes);
        CONSTRUCTION.with(|p| {
            if let Some(t) = p.borrow_mut().as_mut() {
                t.saved += bytes;
            }
        });
        Some((page.vertices.clone(), original.clone()))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn b261_nested_constructor_steps() {
        CONSTRUCTION.with(|p| *p.borrow_mut() = Some(Timings::default()));
        let sum = timed(Phase::Districts, || {
            let a = timed(Phase::Shared, || 10);
            let b = timed(Phase::Shared, || 20);
            a + b
        });
        assert_eq!(sum, 30);
        let t = CONSTRUCTION.with(|p| p.borrow_mut().take()).unwrap();
        assert_eq!(t.calls[Phase::Shared as usize], 2);
        assert_eq!(t.calls[Phase::Districts as usize], 1);
        assert!(t.elapsed[Phase::Districts as usize] >= t.elapsed[Phase::Shared as usize]);
    }
}
