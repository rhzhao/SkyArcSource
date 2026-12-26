//! Private Mac Dev bundle defaults and ownership of one flight's shutdown.
use std::{
    io::Write,
    path::Path,
    sync::{
        atomic::{AtomicU8, Ordering},
        mpsc::{channel, Receiver, RecvTimeoutError},
        Arc,
    },
    thread,
    time::Duration,
};

fn bundled(exe: &Path) -> bool {
    exe.ends_with("Contents/MacOS/sky-arc")
        && exe
            .ancestors()
            .nth(3)
            .and_then(Path::extension)
            .and_then(|ext| ext.to_str())
            .is_some_and(|ext| ext.eq_ignore_ascii_case("app"))
}

fn process_serial(arg: &str) -> bool {
    let Some((high, low)) = arg.strip_prefix("-psn_").and_then(|s| s.split_once('_')) else {
        return false;
    };
    [high, low]
        .into_iter()
        .all(|s| !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit()))
}

/// Keep positional CLI arguments, including paths which resemble an option.
pub(super) fn args(exe: Option<&Path>, mut args: Vec<String>) -> (Vec<String>, bool) {
    if !cfg!(all(
        target_os = "macos",
        feature = "dev",
        not(any(feature = "apple-native", feature = "survey143"))
    )) || !exe.is_some_and(bundled)
    {
        return (args, false);
    }
    if args.first().is_some_and(|first| process_serial(first)) {
        args.remove(0);
    }
    if args.is_empty() {
        (vec!["--live".into(), "--chase".into()], true)
    } else {
        (args, false)
    }
}

// Local to a single window. Never reset a timed-out stop to an ordinary close.
const CLOSE: u8 = 1;
const ABANDONED: u8 = 2;
const TERMINATION_GRACE: Duration = Duration::from_secs(10);

#[derive(Clone, Default)]
pub(super) struct Stop(Arc<AtomicU8>);

impl Stop {
    pub(super) fn requested(&self) -> bool {
        self.0.load(Ordering::Acquire) >= CLOSE
    }

    pub(super) fn abandoned(&self) -> bool {
        self.0.load(Ordering::Acquire) == ABANDONED
    }
}

pub(super) struct Flight {
    stop: Stop,
    done: Receiver<bool>,
}

impl Flight {
    /// Never join a Metal worker on the AppKit thread. A single sleeping
    /// supervisor owns its handle until all worker destructors have run.
    pub(super) fn start(
        work: impl FnOnce(Stop) -> bool + Send + 'static,
        notify: impl FnOnce() + Send + 'static,
    ) -> Self {
        let stop = Stop::default();
        let worker_stop = stop.clone();
        let (tx, done) = channel();
        thread::Builder::new()
            .name("skyarc-flight-join".into())
            .spawn(move || {
                let ok = match thread::Builder::new()
                    .name("skyarc-flight".into())
                    .spawn(move || work(worker_stop))
                {
                    Ok(worker) => match worker.join() {
                        Ok(value) => value,
                        Err(payload) => {
                            // A panic payload may itself panic on drop.
                            std::mem::forget(payload);
                            let _ =
                                writeln!(std::io::stderr(), "SkyArc Dev: flight worker panicked");
                            false
                        }
                    },
                    Err(error) => {
                        let _ = writeln!(
                            std::io::stderr(),
                            "SkyArc Dev: flight start failed: {error}"
                        );
                        false
                    }
                };
                // Quit may have stopped user-event dispatch already. Make the
                // actual outcome available before trying to wake the event loop.
                if tx.send(ok).is_ok() {
                    notify();
                }
            })
            .expect("flight supervisor");
        Self { stop, done }
    }

    pub(super) fn request(&self) {
        self.stop.0.fetch_max(CLOSE, Ordering::Release);
    }

    pub(super) fn finish(self, pin: impl FnOnce()) -> bool {
        self.wait(TERMINATION_GRACE, pin)
    }

    // Normally Finished has already arrived. Only applicationWillTerminate
    // or an exceptional event-loop return can reach here with work in flight.
    fn wait(self, limit: Duration, pin: impl FnOnce()) -> bool {
        self.request();
        match self.done.recv_timeout(limit) {
            Ok(true) => true,
            Ok(false) => {
                let _ = writeln!(
                    std::io::stderr(),
                    "SkyArc Dev: flight failed or GPU did not drain"
                );
                false
            }
            Err(error) => {
                self.stop.0.store(ABANDONED, Ordering::Release);
                pin();
                let reason = match error {
                    RecvTimeoutError::Timeout => "SkyArc Dev: flight cleanup timed out",
                    RecvTimeoutError::Disconnected => "SkyArc Dev: flight supervisor disconnected",
                };
                let _ = writeln!(
                    std::io::stderr(),
                    "{reason}, keeping display alive until process termination"
                );
                false
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const APP: &str = "/tmp/SkyArc Dev259.app/Contents/MacOS/sky-arc";

    #[cfg(all(
        target_os = "macos",
        feature = "dev",
        not(any(feature = "apple-native", feature = "survey143"))
    ))]
    #[test]
    fn direct_start_from_the_finder_is_a_free_flight() {
        for input in [vec![], vec!["-psn_0_12".into()]] {
            let (options, defaulted) = args(Some(Path::new(APP)), input);
            assert!(defaulted);
            assert_eq!(options, ["--live", "--chase"]);
            let game = super::super::Game::new(&options);
            assert!(game.s.live && !game.s.is_arc49() && !game.s.is_quad());
            assert!(game.s.rays && game.fast && game.hud);
            assert_eq!(game.opt.camera, 0);
            assert_eq!(game.opt.time_of_day, super::super::gpu::TimeOfDay::Dusk);
        }
        assert!(bundled(Path::new("/tmp/test.APP/Contents/MacOS/sky-arc")));
    }

    #[test]
    fn direct_start_outside_a_bundle_stays_as_it_was() {
        for path in [
            "/tmp/sky-arc",
            "/tmp/Contents/MacOS/sky-arc",
            "/tmp/test.app/Contents/Helpers/sky-arc",
            "/tmp/test.app/Contents/MacOS/another",
        ] {
            assert_eq!(
                args(Some(Path::new(path)), vec![]),
                (Vec::<String>::new(), false)
            );
        }
        assert_eq!(args(None, vec![]), (Vec::<String>::new(), false));
        for options in [
            vec!["--studio", "-psn_0_12", "--live"],
            vec!["--shots", "out", "1280"],
            vec!["--video", "out"],
            vec!["--day"],
            vec!["-psn_bad"],
        ] {
            let original: Vec<String> = options.into_iter().map(String::from).collect();
            assert_eq!(
                args(Some(Path::new(APP)), original.clone()),
                (original, false)
            );
        }
    }

    #[test]
    fn direct_notifies_only_after_join_and_carries_failure_without_dispatch() {
        let (notify, notified) = channel();
        let (dropped, seen) = channel();
        let flight = Flight::start(
            move |stop| {
                while !stop.requested() {
                    thread::park_timeout(Duration::from_millis(1));
                }
                dropped.send(()).unwrap();
                true
            },
            move || notify.send(()).unwrap(),
        );
        flight.request();
        flight.request();
        notified.recv_timeout(Duration::from_secs(3)).unwrap();
        assert!(seen.try_recv().is_ok());
        assert!(flight.wait(Duration::ZERO, || panic!("already joined")));
        for panics in [false, true] {
            let failed = Flight::start(
                move |_| {
                    assert!(!panics, "fixture");
                    false
                },
                || {},
            );
            assert!(!failed.wait(Duration::from_secs(3), || panic!("must report failure")));
        }
    }

    #[test]
    fn direct_timeout_pins_display_and_prevents_late_success() {
        let (release, wait) = channel();
        let (tx, rx) = channel();
        let flight = Flight::start(
            move |stop| {
                wait.recv().unwrap();
                tx.send(stop.requested() && stop.abandoned()).unwrap();
                true
            },
            || {},
        );
        let mut pinned = false;
        assert!(!flight.wait(Duration::ZERO, || pinned = true));
        assert!(pinned);
        release.send(()).unwrap();
        assert!(rx.recv_timeout(Duration::from_secs(3)).unwrap());
        let (tx, done) = channel();
        drop(tx);
        let disconnected = Flight {
            stop: Stop::default(),
            done,
        };
        pinned = false;
        assert!(!disconnected.wait(Duration::ZERO, || pinned = true));
        assert!(pinned);
    }
}
