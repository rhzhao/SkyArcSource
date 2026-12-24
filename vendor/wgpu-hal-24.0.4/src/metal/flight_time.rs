//! SkyArc iOS addition. Measure one complete submission, not the present
//! command or unrelated uploads. No queue stalls, log files or private API.
use objc::{msg_send, sel, sel_impl};
use std::{
    cell::RefCell,
    sync::{
        atomic::{AtomicU32, AtomicU64, AtomicUsize, Ordering},
        Arc,
    },
};

thread_local! {
    static NEXT: RefCell<Option<Arc<AtomicU32>>> = const { RefCell::new(None) };
}

/// Set before queue.submit on the same thread, clear immediately afterwards.
/// Receives elapsed microseconds between first and last GPU commands.
pub fn sample_next(target: Option<Arc<AtomicU32>>) {
    NEXT.with(|slot| *slot.borrow_mut() = target);
}

struct Interval {
    first: AtomicU64,
    last: AtomicU64,
    remaining: AtomicUsize,
    target: Arc<AtomicU32>,
}

pub(super) fn attach(commands: &[&super::CommandBuffer]) {
    if commands.is_empty() {
        return;
    }
    let Some(target) = NEXT.with(|slot| slot.borrow_mut().take()) else {
        return;
    };
    let shared = Arc::new(Interval {
        first: AtomicU64::new(u64::MAX),
        last: AtomicU64::new(0),
        remaining: AtomicUsize::new(commands.len()),
        target,
    });
    for command in commands {
        let state = shared.clone();
        let handler = block::ConcreteBlock::new(move |cb: &metal::CommandBufferRef| {
            // SAFETY: Metal invokes this handler on the completed command
            // buffer. Both MTLCommandBuffer properties return CFTimeInterval.
            let start: f64 = unsafe { msg_send![cb, GPUStartTime] };
            let end: f64 = unsafe { msg_send![cb, GPUEndTime] };
            if end >= start && start > 0.0 {
                state
                    .first
                    .fetch_min((start * 1e9) as u64, Ordering::Relaxed);
                state.last.fetch_max((end * 1e9) as u64, Ordering::Relaxed);
            }
            if state.remaining.fetch_sub(1, Ordering::AcqRel) == 1 {
                let span = state
                    .last
                    .load(Ordering::Relaxed)
                    .saturating_sub(state.first.load(Ordering::Relaxed))
                    / 1000;
                if (1..1_000_000).contains(&span) {
                    state.target.store(span as u32, Ordering::Release);
                }
            }
        })
        .copy();
        command.raw.add_completed_handler(&handler);
    }
}
