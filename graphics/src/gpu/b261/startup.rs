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

pub(super) fn direct(share: bool) -> bool {
    let requested = std::env::var("SKY261_B_DIRECT").as_deref() == Ok("1");
    let grouped =
        std::env::var("SKY261_B_BATCH").is_ok_and(|v| v.parse::<usize>().unwrap_or(0) > 1);
    if requested && (!share || grouped) {
        eprintln!("[B261] direct binding disabled, use MEMORY=share or both and individual pages");
        return false;
    }
    requested
}

impl Scene {
    // The same verified representation of the original ordered stream is also
    // complete when a later district fails and the entire DAG is discarded.
    // The mutable counter only records the original GPU bytes never allocated.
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
