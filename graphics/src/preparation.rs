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
    debug_assert!(
        !main_thread(),
        "world build permit requested on the main thread"
    );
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
    use std::{
        mem::replace,
        sync::{mpsc::TryRecvError, Arc, Mutex, MutexGuard, PoisonError},
    };

    enum State<T> {
        Pending,
        Ready(T),
        Cancelled,
        // Taken by the host, or the build panicked.
        Finished,
    }
    /// Publishing and cancelling are one decision under this lock. A separate
    /// flag and channel would let a result slip out after cancellation. Values
    /// are always returned, never dropped, while the lock is held.
    pub(super) struct Slot<T>(Mutex<State<T>>);
    impl<T> Slot<T> {
        pub fn new() -> Self {
            Self(Mutex::new(State::Pending))
        }
        fn state(&self) -> MutexGuard<'_, State<T>> {
            self.0.lock().unwrap_or_else(PoisonError::into_inner)
        }
        fn cancelled(&self) -> bool {
            matches!(*self.state(), State::Cancelled)
        }
        /// Gives the value back when the host has already gone.
        pub fn publish(&self, value: T) -> Option<T> {
            let mut state = self.state();
            if matches!(*state, State::Pending) {
                *state = State::Ready(value);
                None
            } else {
                Some(value)
            }
        }
        /// Gives back a result that was published but never collected.
        pub fn cancel(&self) -> Option<T> {
            match replace(&mut *self.state(), State::Cancelled) {
                State::Ready(value) => Some(value),
                _ => None,
            }
        }
        pub fn take(&self) -> Result<T, TryRecvError> {
            let mut state = self.state();
            match replace(&mut *state, State::Finished) {
                State::Ready(value) => Ok(value),
                State::Pending => {
                    *state = State::Pending;
                    Err(TryRecvError::Empty)
                }
                State::Cancelled | State::Finished => Err(TryRecvError::Disconnected),
            }
        }
    }
    // Reports a panicked build. A no-op once a result or cancellation is set.
    struct Finish<T>(Arc<Slot<T>>);
    impl<T> Drop for Finish<T> {
        fn drop(&mut self) {
            let mut state = self.0.state();
            if matches!(*state, State::Pending) {
                *state = State::Finished;
            }
        }
    }

    /// One background build. Dropping it cancels without joining the worker.
    /// A queued build is skipped. A running one finishes, then its result is
    /// released on the worker before the next build may start. A result that
    /// was already published is released by the dropping thread, like a live
    /// world, so it is gone before the host can open another one.
    pub(crate) struct Job<T>(Arc<Slot<T>>);
    impl<T: Send + 'static> Job<T> {
        /// `settle` runs before the permit is requested, so waiting for the
        /// previous GPU work never delays an unrelated build.
        pub fn spawn<C: Send + 'static>(
            context: C,
            settle: impl FnOnce(&C) + Send + 'static,
            build: impl FnOnce(&C) -> T + Send + 'static,
        ) -> std::io::Result<Self> {
            let slot = Arc::new(Slot::new());
            let finish = Finish(slot.clone());
            std::thread::Builder::new()
                .name("skyarc-prepare".to_owned())
                .spawn(move || {
                    let finish = finish;
                    settle(&context);
                    if finish.0.cancelled() {
                        return;
                    }
                    let _permit = super::exclusive();
                    if finish.0.cancelled() {
                        return;
                    }
                    // Locals drop in reverse order. An abandoned world and its
                    // device handles must go before the permit is released.
                    let context = context;
                    let abandoned = finish.0.publish(build(&context));
                    drop(abandoned);
                })?;
            Ok(Self(slot))
        }
        /// Never blocks on a build. `Disconnected` means that it panicked.
        pub fn poll(&self) -> Result<T, TryRecvError> {
            self.0.take()
        }
    }
    impl<T> Drop for Job<T> {
        fn drop(&mut self) {
            let uncollected = self.0.cancel();
            drop(uncollected);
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
        let first = Job::spawn(
            (),
            |_| (),
            move |_| {
                assert_eq!(count.fetch_add(1, SeqCst), 0);
                started.send(()).unwrap();
                gate.recv().unwrap();
                World(count)
            },
        )
        .unwrap();
        entered.recv_timeout(LIMIT).unwrap();

        // Queued behind the running build, then abandoned. It must never run.
        let ran = Arc::new(AtomicBool::new(false));
        let flag = ran.clone();
        let skipped = Job::spawn((), |_| (), move |_| flag.store(true, SeqCst)).unwrap();
        let count = alive.clone();
        let last = Job::spawn(
            (),
            |_| (),
            move |_| {
                // The cancelled world was released before this permit was granted.
                let previous = count.fetch_add(1, SeqCst);
                (previous, World(count))
            },
        )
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
    fn publishing_and_cancelling_have_one_owner_in_either_order() {
        let slot = super::job::Slot::new();
        assert!(slot.cancel().is_none());
        assert_eq!(slot.publish(1), Some(1)); // Stays with the worker.
        assert!(matches!(slot.take(), Err(TryRecvError::Disconnected)));

        let slot = super::job::Slot::new();
        assert!(slot.publish(2).is_none());
        assert_eq!(slot.cancel(), Some(2)); // Moves to the closing host.
        assert!(slot.cancel().is_none());
    }

    // Close at every point around completion. A world that the host did not
    // receive must be gone before the next permit, or before close returns.
    #[test]
    fn closing_during_completion_leaves_no_world_behind() {
        let _serial = serial();
        struct World(Arc<AtomicUsize>);
        impl Drop for World {
            fn drop(&mut self) {
                self.0.fetch_sub(1, SeqCst);
            }
        }
        let alive = Arc::new(AtomicUsize::new(0));
        for n in 0..400u64 {
            let count = alive.clone();
            let (built, done) = channel();
            let job = Job::spawn(
                (),
                |_| (),
                move |_| {
                    count.fetch_add(1, SeqCst);
                    built.send(()).unwrap();
                    World(count)
                },
            )
            .unwrap();
            done.recv_timeout(LIMIT).unwrap();
            for _ in 0..n * 8 {
                std::hint::spin_loop();
            }
            drop(job);
            let _next = exclusive();
            assert_eq!(alive.load(SeqCst), 0);
        }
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
        let slow = Job::spawn(
            (),
            move |_| {
                let _ = gate.recv();
            },
            |_| (),
        )
        .unwrap();
        let other = Job::spawn((), |_| (), |_| ()).unwrap();
        wait(&other).unwrap();
        release.send(()).unwrap();
        wait(&slow).unwrap();
    }
}
