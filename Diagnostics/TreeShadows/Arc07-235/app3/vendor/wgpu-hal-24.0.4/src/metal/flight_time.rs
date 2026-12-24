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
    static TRACKED: RefCell<Option<Vec<metal::CommandBuffer>>> = const { RefCell::new(None) };
    static NEXT: RefCell<Option<Arc<AtomicU32>>> = const { RefCell::new(None) };
}

/// Set before queue.submit on the same thread, clear immediately afterwards.
/// Receives elapsed microseconds between first and last GPU commands.
pub fn sample_next(target: Option<Arc<AtomicU32>>) {
    NEXT.with(|slot| *slot.borrow_mut() = target);
}

/// Retain the Metal commands for a single synchronous queue submission.
/// Unlike a wgpu fence, each status distinguishes success from retirement
/// after an error. The caller releases these as soon as each frame retires.
pub fn track_submission(submit: impl FnOnce()) -> Vec<metal::CommandBuffer> {
    struct Scope;
    impl Drop for Scope {
        fn drop(&mut self) {
            TRACKED.with(|slot| slot.take());
        }
    }
    TRACKED.with(|slot| {
        assert!(slot.borrow().is_none());
        *slot.borrow_mut() = Some(Vec::new());
    });
    let _scope = Scope;
    submit();
    TRACKED.with(|slot| slot.take().unwrap_or_default())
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
    TRACKED.with(|slot| {
        if let Some(buffers) = slot.borrow_mut().as_mut() {
            buffers.extend(commands.iter().map(|c| c.raw.to_owned()));
        }
    });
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
