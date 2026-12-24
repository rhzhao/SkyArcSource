//! World construction is memory-bound. Flight and map share one permit, so a
//! quick exit and re-entry never holds two half-built worlds at once.
use std::sync::{Mutex, MutexGuard, PoisonError};

static BUILD: Mutex<()> = Mutex::new(());

/// Held while a world is built. Released on drop, including during a panic.
#[must_use = "the permit is released as soon as this is dropped"]
pub(crate) struct Permit(#[allow(dead_code)] MutexGuard<'static, ()>);

/// Wait for the only build permit. This blocks for as long as another world is
/// being built. Call it from a worker, never from the main thread, and never
/// while already holding a permit.
#[allow(dead_code)] // Unused by builds that have neither the map nor the mobile host.
pub(crate) fn exclusive() -> Permit {
    debug_assert!(!main_thread(), "world build permit requested on the main thread");
    // The permit guards no data. A panicked build must not block the next one.
    Permit(BUILD.lock().unwrap_or_else(PoisonError::into_inner))
}

fn main_thread() -> bool {
    #[cfg(target_vendor = "apple")]
    {
        extern "C" {
            fn pthread_main_np() -> std::ffi::c_int;
        }
        // SAFETY: no arguments, no preconditions, callable from any thread.
        unsafe { pthread_main_np() != 0 }
    }
    #[cfg(not(target_vendor = "apple"))]
    false
}

#[cfg(any(target_os = "ios", target_os = "visionos", test))]
pub(crate) use job::Job;

#[cfg(any(target_os = "ios", target_os = "visionos", test))]
mod job {
    use std::sync::{
        atomic::{AtomicBool, Ordering},
        mpsc::{sync_channel, Receiver, TryRecvError},
        Arc,
    };

    /// One background build. Dropping it cancels without joining the worker.
    /// A queued build is skipped. A running one finishes, then its result is
    /// released on the worker before the next build may start.
    pub(crate) struct Job<T> {
        cancelled: Arc<AtomicBool>,
        result: Receiver<T>,
    }
    impl<T: Send + 'static> Job<T> {
        /// `settle` runs before the permit is requested, so waiting for the
        /// previous GPU work never delays an unrelated build.
        pub fn spawn<C: Send + 'static>(
            context: C,
            settle: impl FnOnce(&C) + Send + 'static,
            build: impl FnOnce(&C) -> T + Send + 'static,
        ) -> std::io::Result<Self> {
            let cancelled = Arc::new(AtomicBool::new(false));
            let stop = cancelled.clone();
            let (tx, result) = sync_channel(1);
            std::thread::Builder::new()
                .name("skyarc-prepare".to_owned())
                .spawn(move || {
                    settle(&context);
                    if stop.load(Ordering::Acquire) {
                        return;
                    }
                    let _permit = super::exclusive();
                    if stop.load(Ordering::Acquire) {
                        return;
                    }
                    // Locals drop in reverse order. An abandoned world and its
                    // device handles must go before the permit is released.
                    let context = context;
                    let value = build(&context);
                    if !stop.load(Ordering::Acquire) {
                        // Capacity one and a single send, so this cannot block.
                        // A closed receiver returns the value, dropped here.
                        let _ = tx.send(value);
                    }
                })?;
            Ok(Self { cancelled, result })
        }
        /// Never blocks. `Disconnected` means that the build panicked.
        pub fn poll(&self) -> Result<T, TryRecvError> {
            self.result.try_recv()
        }
    }
    impl<T> Drop for Job<T> {
        fn drop(&mut self) {
            self.cancelled.store(true, Ordering::Release);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{
        sync::{
            atomic::{AtomicBool, AtomicUsize, Ordering::SeqCst},
            mpsc::{channel, TryRecvError},
            Arc,
        },
        time::{Duration, Instant},
    };
    const LIMIT: Duration = Duration::from_secs(10);

    // Tests share the process-wide permit. Run them one at a time.
    static SERIAL: Mutex<()> = Mutex::new(());
    fn serial() -> MutexGuard<'static, ()> {
        SERIAL.lock().unwrap_or_else(PoisonError::into_inner)
    }
    fn wait<T: Send + 'static>(job: &Job<T>) -> Result<T, TryRecvError> {
        let start = Instant::now();
        loop {
            match job.poll() {
                Err(TryRecvError::Empty) if start.elapsed() < LIMIT => {
                    std::thread::sleep(Duration::from_millis(1))
                }
                done => return done,
            }
        }
    }

    #[test]
    fn closing_never_waits_and_worlds_never_overlap() {
        let _serial = serial();
        struct World(Arc<AtomicUsize>);
        impl Drop for World {
            fn drop(&mut self) {
                self.0.fetch_sub(1, SeqCst);
            }
        }
        let alive = Arc::new(AtomicUsize::new(0));
        let (started, entered) = channel();
        let (release, gate) = channel::<()>();
        let count = alive.clone();
        let first = Job::spawn((), |_| (), move |_| {
            assert_eq!(count.fetch_add(1, SeqCst), 0);
            started.send(()).unwrap();
            gate.recv().unwrap();
            World(count)
        })
        .unwrap();
        entered.recv_timeout(LIMIT).unwrap();

        // Queued behind the running build, then abandoned. It must never run.
        let ran = Arc::new(AtomicBool::new(false));
        let flag = ran.clone();
        let skipped = Job::spawn((), |_| (), move |_| flag.store(true, SeqCst)).unwrap();
        let count = alive.clone();
        let last = Job::spawn((), |_| (), move |_| {
            // The cancelled world was released before this permit was granted.
            let previous = count.fetch_add(1, SeqCst);
            (previous, World(count))
        })
        .unwrap();
        // The first build is still blocked here. A joining drop would hang.
        drop(first);
        drop(skipped);
        assert!(matches!(last.poll(), Err(TryRecvError::Empty)));
        release.send(()).unwrap();
        let (previous, world) = wait(&last).unwrap();
        assert_eq!(previous, 0);
        drop(world);
        assert_eq!(alive.load(SeqCst), 0);
        // Every worker that could hold the permit has been cancelled by now.
        drop(last);
        std::thread::sleep(Duration::from_millis(30));
        drop(exclusive());
        assert!(!ran.load(SeqCst));
    }

    #[test]
    fn a_panicked_build_reports_failure_and_frees_the_permit() {
        let _serial = serial();
        let failed = Job::<()>::spawn((), |_| (), |_| panic!("expected test panic")).unwrap();
        assert!(matches!(wait(&failed), Err(TryRecvError::Disconnected)));
        let next = Job::spawn(7, |_| (), |n| n + 1).unwrap();
        assert_eq!(wait(&next).unwrap(), 8);
    }

    #[test]
    fn settling_does_not_hold_the_permit() {
        let _serial = serial();
        let (release, gate) = channel::<()>();
        let slow = Job::spawn((), move |_| { let _ = gate.recv(); }, |_| ()).unwrap();
        let other = Job::spawn((), |_| (), |_| ()).unwrap();
        wait(&other).unwrap();
        release.send(()).unwrap();
        wait(&slow).unwrap();
    }
}
