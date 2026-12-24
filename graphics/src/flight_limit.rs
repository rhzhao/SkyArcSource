//! Bound the number of high-quality flight submissions. A surface can recycle a
//! drawable before *all* passes have retired. This uses the FIFO retirement
//! watermark, not a renderer-success or presentation signal.
use super::Gpu;
use std::sync::{atomic::{AtomicU64, Ordering}, Arc};
use std::time::{Duration, Instant};

const BUDGET: Duration = Duration::from_secs(60);
const STEP: Duration = Duration::from_millis(1);

#[derive(Default)]
pub(super) struct Limit {
    issued: u64,
    retired: Arc<AtomicU64>,
}

impl Limit {
    pub(super) fn full(&self) -> bool {
        self.issued.saturating_sub(self.retired.load(Ordering::Acquire)) >= 2
    }

    pub(super) fn mark(&mut self) -> impl FnOnce() + Send + 'static {
        self.issued += 1;
        let id = self.issued;
        let completed = self.retired.clone();
        move || { completed.fetch_max(id, Ordering::Release); }
    }

    pub(super) fn done(&self) -> bool {
        self.retired.load(Ordering::Acquire) == self.issued
    }
}

fn check(elapsed: Duration, ready: bool) -> Result<Option<Duration>, ()> {
    if elapsed >= BUDGET {
        Err(())
    } else if ready {
        Ok(None)
    } else {
        Ok(Some((BUDGET - elapsed).min(STEP)))
    }
}

pub(super) fn wait(start: Instant, ready: bool) -> Result<bool, ()> {
    match check(start.elapsed(), ready)? {
        None => Ok(true),
        Some(step) => {
            std::thread::sleep(step);
            Ok(false)
        }
    }
}

/// Surface::present adds a separate command on the same Metal queue.
/// A subsequent empty submission orders the fence behind it. Only call at
/// transaction boundaries. The regular render loop never adds a submission.
pub(super) fn drain(gpu: &Gpu, phase: &str, trace: bool) -> bool {
    let start = Instant::now();
    if phase != "warmup" {
        gpu.queue.submit(std::iter::empty::<wgpu::CommandBuffer>());
    }
    let signal = start.elapsed();
    let ok = loop {
        let empty = gpu.device.poll(wgpu::Maintain::Poll).is_queue_empty();
        match wait(start, empty) {
            Ok(true) => break true,
            Ok(false) => continue,
            Err(()) => break false,
        }
    };
    if trace || !ok {
        eprintln!("Flight drain phase={phase} signal_ms={:.2} elapsed_ms={:.2} retired={ok}",
            signal.as_secs_f64() * 1000., start.elapsed().as_secs_f64() * 1000.);
    }
    ok
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn fifo_watermark_never_moves_back() {
        let mut limit = Limit::default();
        assert!(limit.done());
        let first = limit.mark();
        assert!(!limit.full());
        let second = limit.mark();
        assert!(limit.full());
        first();
        assert!(!limit.full());
        let third = limit.mark();
        assert!(limit.full());
        third();
        second();
        assert!(limit.done());
    }
    #[test]
    fn late_poll_is_not_success() {
        assert_eq!(check(Duration::ZERO, true), Ok(None));
        assert_eq!(check(Duration::ZERO, false), Ok(Some(STEP)));
        let tiny = Duration::from_nanos(90);
        assert_eq!(check(BUDGET - tiny, false), Ok(Some(tiny)));
        assert_eq!(check(BUDGET, true), Err(()));
        assert_eq!(check(BUDGET, false), Err(()));
    }
}
