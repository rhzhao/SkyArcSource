// Call tick() at the very start of Client::tick. A ready process stays idle
// after either terminal result. All entry points run on the winit UI thread.
#[cfg(not(target_os = "ios"))]
pub fn tick(_: bool, _: bool) -> bool {
    false
}
#[cfg(not(target_os = "ios"))]
pub fn keep_awake() {}
#[cfg(not(target_os = "ios"))]
pub fn interrupt() {}

#[cfg(target_os = "ios")]
pub use self::ios::{interrupt, keep_awake, tick};

#[cfg(target_os = "ios")]
mod ios {
    #![allow(unexpected_cfgs)]
    use objc::{
        class, msg_send,
        runtime::{Object, BOOL, NO, YES},
        sel, sel_impl,
    };
    use std::{
        cell::{Cell, RefCell},
        env,
        fs::{self, File},
        io::{self, Write},
        path::PathBuf,
        time::Duration,
    };

    const SAMPLE: Duration = Duration::from_millis(500);
    const LIMIT: Duration = Duration::from_secs(240);
    const MINIMUM: Duration = Duration::from_secs(120);
    const STEADY: Duration = Duration::from_secs(60);

    // Darwin CLOCK_MONOTONIC counts time asleep. A resumed process must
    // never use a sleep interval as evidence of continuous nominal state.
    fn clock() -> Duration {
        extern "C" {
            fn clock_gettime_nsec_np(clock_id: i32) -> u64;
        }
        Duration::from_nanos(unsafe { clock_gettime_nsec_np(6) })
    }

    enum Mode {
        Off,
        Test,
        Start(Option<String>),
        Sampling(Run),
        Done,
    }

    fn launch() -> Mode {
        let args: Vec<_> = env::args_os().skip(1).collect();
        let count = |key: &str| args.iter().filter(|a| a.to_str() == Some(key)).count();
        let value = |key: &str| {
            args.windows(2)
                .find(|p| p[0] == key)
                .and_then(|p| p[1].to_str())
        };
        let label = value("--run").filter(|s| {
            count("--run") == 1
                && !s.is_empty()
                && s.len() <= 48
                && !s.starts_with('-')
                && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-')
        });
        let malformed_ready = args
            .iter()
            .any(|a| a.to_string_lossy().starts_with("--v3-ready="));
        if count("--v3-ready") > 0 || malformed_ready {
            let conflict = [
                "--duo",
                "--check-reflight",
                "--fly",
                "--map",
                "--verify",
                "--verify-tour",
                "--drone",
                "--arc49",
                "--cold",
                "--rt-off",
            ]
            .iter()
            .any(|key| count(key) != 0);
            let valid = count("--v3-ready") == 1
                && !conflict
                && !malformed_ready
                && !args
                    .iter()
                    .any(|a| a.to_string_lossy().starts_with("--run="))
                && (count("--quality") == 0
                    || (count("--quality") == 1 && value("--quality") == Some("1")));
            return Mode::Start(label.filter(|_| valid).map(str::to_owned));
        }
        if count("--check-reflight") == 1
            || (label.is_some()
                && count("--duo") == 1
                && matches!(value("--duo"), Some("coast" | "nora" | "timing")))
        {
            Mode::Test
        } else {
            Mode::Off
        }
    }

    thread_local! {
        static MODE: RefCell<Mode> = RefCell::new(launch());
        static OWN_TIMER: Cell<bool> = const { Cell::new(false) };
    }

    // The existing winit host normally owns the assertion. Leave it intact.
    // Only undo a change this module actually made. No preferences are written.
    fn foreground(hold: bool) -> bool {
        unsafe {
            let app: *mut Object = msg_send![class!(UIApplication), sharedApplication];
            if app.is_null() {
                return false;
            }
            let state: isize = msg_send![app, applicationState];
            if hold && state == 0 {
                let set: BOOL = msg_send![app, isIdleTimerDisabled];
                if set == NO {
                    let _: () = msg_send![app, setIdleTimerDisabled: YES];
                    OWN_TIMER.with(|own| own.set(true));
                }
            } else if OWN_TIMER.with(|own| own.replace(false)) {
                let _: () = msg_send![app, setIdleTimerDisabled: NO];
            }
            state == 0
        }
    }

    pub fn keep_awake() {
        if MODE.with(|m| {
            matches!(
                &*m.borrow(),
                Mode::Test | Mode::Start(Some(_)) | Mode::Sampling(_)
            )
        }) {
            foreground(true);
        }
    }

    fn heat() -> Option<(isize, i8)> {
        unsafe {
            let info: *mut Object = msg_send![class!(NSProcessInfo), processInfo];
            if info.is_null() {
                return None;
            }
            let thermal: isize = msg_send![info, thermalState];
            let low: BOOL = msg_send![info, isLowPowerModeEnabled];
            Some((thermal, (low != NO) as i8))
        }
    }

    struct Run {
        name: String,
        csv: File,
        start: Duration,
        next: Duration,
        last: Option<Duration>,
        since: Option<Duration>,
    }

    impl Run {
        fn open(name: &str) -> io::Result<Self> {
            let start = clock();
            let home = env::var_os("HOME")
                .map(PathBuf::from)
                .filter(|p| p.is_absolute())
                .ok_or_else(|| io::Error::other("missing HOME"))?;
            let root = home.join("Documents/SkyTrials");
            fs::create_dir_all(&root)?;
            let dir = root.join(name);
            fs::create_dir(&dir)?; // Reserve the entire run, including interrupted runs.
            let mut csv = File::options()
                .write(true)
                .create_new(true)
                .open(dir.join("ready.csv"))?;
            writeln!(csv, "elapsed_s,thermal,low_power,nominal_s,ok,reason")?;
            Ok(Self {
                name: name.to_owned(),
                csv,
                start,
                next: Duration::ZERO,
                last: None,
                since: None,
            })
        }

        // One real observation per half-second slot. Do not fill missed slots.
        fn step(&mut self, interrupted: bool) -> bool {
            let now = clock();
            let t = now.saturating_sub(self.start);
            let invalid_clock =
                self.start.is_zero() || now < self.start || self.last.is_some_and(|v| t < v);
            if !interrupted && !invalid_clock && t < self.next && t < LIMIT {
                return false;
            }
            let active = !interrupted && foreground(true);
            let (thermal, low) = if active { heat() } else { None }.unwrap_or((-1, -1));
            let missed = t >= self.next + SAMPLE
                || self
                    .last
                    .is_some_and(|v| t.saturating_sub(v) > Duration::from_millis(750));
            let stop = if interrupted {
                Some("interrupted")
            } else if invalid_clock {
                Some("clock")
            } else if !active {
                Some("inactive")
            } else if !(0..=3).contains(&thermal) {
                Some("thermal_invalid")
            } else if thermal >= 2 {
                Some("hot")
            } else if t >= LIMIT {
                Some("timeout")
            } else if missed {
                Some("sample_gap")
            } else {
                None
            };
            if thermal == 0 && stop.is_none() {
                self.since.get_or_insert(t);
            } else {
                self.since = None;
            }
            let nominal = self.since.map_or(Duration::ZERO, |since| t - since);
            let (ok, reason) = match stop {
                Some(reason) => (0, reason),
                None if t >= MINIMUM && nominal >= STEADY => (1, "nominal"),
                None => (-1, "sampling"),
            };
            self.last = Some(t);
            self.next += SAMPLE;
            let elapsed = t.as_secs_f64();
            let steady = nominal.as_secs_f64();
            let row = format!("{elapsed:.6},{thermal},{low},{steady:.6},{ok},{reason}\n");
            let result = self.csv.write_all(row.as_bytes()).and_then(|()| {
                if ok >= 0 {
                    self.csv.sync_data()
                } else {
                    Ok(())
                }
            });
            if let Err(err) = result {
                eprintln!(
                    "V3 ready done ok=0 run={} reason=write error={err}",
                    self.name
                );
                return true;
            }
            if ok < 0 {
                return false;
            }
            eprintln!("V3 ready done ok={ok} run={} elapsed_s={elapsed:.6} nominal_s={steady:.6} thermal={thermal} low_power={low} reason={reason}", self.name);
            true
        }
    }

    pub fn tick(ready: bool, failed: bool) -> bool {
        MODE.with(|slot| {
            let mut mode = slot.borrow_mut();
            if let Mode::Start(label) = &*mode {
                if failed {
                    eprintln!("V3 ready done ok=0 reason=gpu");
                    *mode = Mode::Done;
                    return true;
                }
                if !ready {
                    return true;
                }
                *mode = match label {
                    None => {
                        eprintln!("V3 ready done ok=0 reason=arguments");
                        Mode::Done
                    }
                    Some(name) => match Run::open(name) {
                        Ok(run) => Mode::Sampling(run),
                        Err(err) => {
                            eprintln!("V3 ready done ok=0 run={name} reason=open error={err}");
                            foreground(false);
                            Mode::Done
                        }
                    },
                };
            }
            match &mut *mode {
                Mode::Off | Mode::Test => false,
                Mode::Sampling(run) => {
                    if run.step(false) {
                        foreground(false);
                        *mode = Mode::Done;
                    }
                    true
                }
                Mode::Done | Mode::Start(_) => true,
            }
        })
    }

    // Call on loss of foreground and on a real view/scale change. Ignore
    // initial layout before the first tick. This also releases a test hold.
    pub fn interrupt() {
        MODE.with(|slot| {
            let mut mode = slot.borrow_mut();
            if let Mode::Start(_) = &*mode {
                eprintln!("V3 ready done ok=0 reason=interrupted-before-ready");
                *mode = Mode::Done;
            }
            if let Mode::Sampling(run) = &mut *mode {
                run.step(true);
                *mode = Mode::Done;
            }
            if OWN_TIMER.with(Cell::get) {
                foreground(false);
            }
        });
    }
}
