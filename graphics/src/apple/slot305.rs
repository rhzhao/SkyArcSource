//! iOS T2 diagnostic. A rate request is a hint. Observe the real link and drawable separately.
#[derive(Debug, Copy, Clone, Default, Eq, PartialEq)]
#[repr(u8)]
pub(super) enum Arm {
    #[default]
    Off = 0,
    Link = 1,
    Min = 2,
    Both = 3,
    Auto = 4,
    AutoLink = 5,
    #[cfg(feature = "jitter-lab")]
    AutoLoad = 6,
}

// Target timestamps can arrive early. Do not use the display hold threshold
// for callback admission; it discards 121/19388 measured 60 Hz update pairs.
// This is a spacing tolerance, not an absolute 60 Hz cap.
const ADMIT: f64 = 1. / 60. - 0.002;
// Leave half a millisecond for the drawable hold request's rounding.
// A 120 Hz clock normally admits every second tick. Intermediate refresh
// rates can alias (80 -> 40), so record the grant and check it in analysis.
pub(super) const HOLD: f64 = 1. / 60. - 0.0005;

impl Arm {
    pub(super) fn adaptive(self) -> bool {
        #[cfg(feature = "jitter-lab")]
        if self == Self::AutoLoad { return true; }
        matches!(self, Self::Auto | Self::AutoLink)
    }

    pub(super) fn link(self) -> bool {
        matches!(self, Self::Link | Self::Both)
    }

    pub(super) fn hold(self) -> bool {
        matches!(self, Self::Min | Self::Both)
    }

    // The caller rejects stale or expired targets first. Use only the last
    // simulated target. An in-flight rejection must not close the next slot.
    pub(super) fn skip(self, previous: Option<f64>, target: f64) -> bool {
        self.link() && previous.is_some_and(|t| target > t && target - t < ADMIT)
    }

    // Called only by the scripted pilot. Never persist an arm in global state.
    // Keep ordinary launches and unrelated diagnostic arguments untouched.
    pub(super) fn parse(args: &[String]) -> Option<Self> {
        if !args.iter().any(|k| k == "--j-slot") {
            return Some(Self::Off);
        }
        Self::dedicated(args)
    }

    // A dedicated package also needs an unmodified pilot control. Only the
    // arm flag may be omitted. Keep the same clock, route and camera.
    pub(super) fn dedicated(args: &[String]) -> Option<Self> {
        let count = |key: &str| args.iter().filter(|s| *s == key).count();
        if [
            "--fly",
            "--quality",
            "--j-live",
            "--only-period",
            "--j-clock",
            "--j-track",
        ]
        .iter()
        .any(|k| count(k) != 1)
        {
            return None;
        }
        let mut it = args.iter().map(String::as_str).peekable();
        if it.peek().is_some_and(|v| !v.starts_with('-')) {
            it.next();
        }
        let mut result = Some(Self::Off);
        while let Some(k) = it.next() {
            if count(k) != 1 {
                return None;
            }
            match k {
                "--fly" | "--scene-display-link" | "--j-stick" | "--j-track" => {}
                "--townleaf305" => {}
                "--j-live" => {
                    let name = it.next()?;
                    if name.is_empty()
                        || name.len() > 48
                        || name.starts_with('-')
                        || !name
                            .bytes()
                            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_'))
                    {
                        return None;
                    }
                }
                "--quality" if it.next() == Some("1") => {}
                "--only-period" if it.next() == Some("0") => {}
                "--j-clock" if it.next() == Some("conserved") => {}
                "--j-slot" => {
                    result = Some(match it.next()? {
                        "both" => Self::Both,
                        "link" => Self::Link,
                        "min" => Self::Min,
                        "auto" => Self::Auto,
                        "auto-link" => Self::AutoLink,
                        #[cfg(feature = "jitter-lab")]
                        "auto-load" => Self::AutoLoad,
                        _ => return None,
                    })
                }
                _ => return None,
            }
        }
        // All adaptive and joint trials require the same labelled stick
        // route whose A/L render receipts can be audited on every submit.
        if (result.is_some_and(Self::adaptive) || count("--townleaf305") == 1)
            && (count("--j-stick") != 1 || count("--scene-display-link") != 1)
        {
            return None;
        }
        result
    }
}

#[derive(Debug, Copy, Clone, Default)]
pub(super) struct Sample {
    pub arm: Arm,
    // CADisplayLink.targetTimestamp - timestamp, in ms. Not presentedTime.
    pub tick_ms: f64,
    pub callbacks: u64,
    pub skipped: u64,
    // Set only when the minimum-duration selector was actually issued.
    pub hold_ms: f64,
    pub pref_hz: u8,
    pub changes: u32,
    pub reason: u8,
}

pub(super) fn fine_tick(ms: f64) -> bool {
    ms > 7. && ms < 10.
}

impl Sample {
    pub(super) fn hold(self) -> bool {
        self.arm.hold() || (self.arm == Arm::Auto && self.pref_hz == 120 && fine_tick(self.tick_ms))
    }

    // A request can take effect several updates later. Never halve an
    // intermediate grant. Still gate fine ticks in flight during a downshift.
    pub(super) fn skip(self, previous: Option<f64>, target: f64) -> bool {
        if self.arm.adaptive() {
            fine_tick(self.tick_ms) && Arm::Both.skip(previous, target)
        } else {
            self.arm.skip(previous, target)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn p(s: &str) -> Option<Arm> {
        Arm::parse(&s.split_whitespace().map(String::from).collect::<Vec<_>>())
    }
    const BASE: &str = "app --quality 1 --scene-display-link --fly --j-live r1 --only-period 0 --j-clock conserved --j-track";

    #[test]
    fn dedicated_off_uses_the_same_pilot() {
        let run = |line: &str| Arm::dedicated(&line.split_whitespace().map(String::from).collect::<Vec<_>>());
        assert_eq!(run(BASE), Some(Arm::Off));
        assert_eq!(run(&format!("{BASE} --j-stick")), Some(Arm::Off));
        assert_eq!(run(&format!("{BASE} --j-stick --townleaf305")), Some(Arm::Off));
        for bad in ["--j-slot", "--j-slot off", "--townleaf305 --townleaf305", "--j-still strips",
                    "--j-stages", "--j-aq", "--j-slot both --j-slot link"] {
            assert_eq!(run(&format!("{BASE} --j-stick {bad}")), None);
        }
        assert_eq!(run("app --duo nora --only-period 0 --run r1"), None);
        assert_eq!(run(&BASE.replace("--j-track", "")), None);
    }

    #[test]
    fn explicitly_named_pilot_only() {
        assert_eq!(p(BASE), Some(Arm::Off));
        assert_eq!(p("app --fly --quality 1 --period 0"), Some(Arm::Off));
        for (v, arm) in [("link", Arm::Link), ("min", Arm::Min), ("both", Arm::Both)] {
            let a = format!("{BASE} --j-slot {v}");
            assert_eq!(p(&a), Some(arm));
            assert_eq!(p(&format!("{a} --j-stick")), Some(arm));
        }
        let a = format!("{BASE} --j-slot both");
        for extra in [
            "--j-slot",
            "--j-slot both",
            "--j-aq",
            "--duo nora",
            "--j-still strips",
            "--j-stages",
            "--j-clock host",
            "--j-no-trace",
            "--j-track --j-track",
            "--j-stick --j-stick",
            "--arc49",
            "--town305",
            "--townleaf305",
            "--j-aq-wall",
            "--j-leaf cone",
            "--j-leaf-snap",
            "--j-stages-sim",
            "--j-ga3",
            "--helper305",
            "--glass305",
            "--j-agl",
        ] {
            assert_eq!(p(&format!("{a} {extra}")), None, "{extra}");
        }
        for bad in ["--j-slot", "--j-slot x"] {
            assert_eq!(p(&format!("{BASE} {bad}")), None);
        }
        for (old, new) in [
            ("r1", "../x"),
            ("r1", "-x"),
            ("--only-period 0", ""),
            ("--only-period 0", "--only-period 1"),
            ("--only-period 0", "--only-period 4"),
            ("--j-clock conserved", ""),
            ("--j-clock conserved", "--j-clock target"),
            ("--j-track", ""),
            ("--quality 1", "--quality 2"),
            ("--fly", ""),
            ("--j-live r1", ""),
        ] {
            assert_eq!(p(&a.replace(old, new)), None);
        }
    }

    #[test]
    fn adaptive_and_joint_require_the_audited_stick_route() {
        let run = format!("{BASE} --j-stick --j-slot auto");
        assert_eq!(p(&run), Some(Arm::Auto));
        assert_eq!(p(&format!("{run} --townleaf305")), Some(Arm::Auto));
        for extra in ["--j-still strips", "--duo nora", "--j-slot both", "--town305"] {
            assert_eq!(p(&format!("{run} --townleaf305 {extra}")), None);
        }
        for required in ["--j-stick", "--scene-display-link", "--j-track", "--j-clock conserved"] {
            assert_eq!(p(&run.replace(required, "")), None);
        }
        for (name, arm) in [("link", Arm::Link), ("min", Arm::Min), ("both", Arm::Both)] {
            assert_eq!(p(&format!("{BASE} --j-stick --townleaf305 --j-slot {name}")), Some(arm));
        }
    }

    #[test]
    fn auto_link_never_issues_a_hold() {
        let route = format!("{BASE} --j-stick --j-slot auto-link");
        assert_eq!(p(&route), Some(Arm::AutoLink));
        assert_eq!(p(&format!("{route} --townleaf305")), Some(Arm::AutoLink));
        assert_eq!(p(&format!("{route} --j-slot auto")), None);
        assert_eq!(p(&route.replace("--j-stick", "")), None);
        for tick_ms in [8.334, 12.501, 16.668] {
            for pref_hz in [60, 120] {
                let s = Sample { arm: Arm::AutoLink, tick_ms, pref_hz, ..Default::default() };
                assert!(s.arm.adaptive());
                assert!(!s.hold());
                assert_eq!(s.skip(Some(1.), 1.008334), tick_ms == 8.334);
            }
        }
    }

    #[cfg(feature = "jitter-lab")]
    #[test]
    fn auto_load_is_a_separate_no_hold_lab_arm() {
        let args = format!("{BASE} --j-stick --j-slot auto-load");
        assert_eq!(p(&args), Some(Arm::AutoLoad));
        assert_eq!(p(&format!("{args} --townleaf305")), Some(Arm::AutoLoad));
        assert_eq!(p(&format!("{args} --j-slot auto-link")), None);
        assert_eq!(p(&args.replace("--j-stick", "")), None);
        assert_eq!(p(&args.replace("--scene-display-link", "")), None);
        assert_eq!(Arm::AutoLoad as u8, 6);
        for tick_ms in [8.334, 12.501, 16.668] {
            for pref_hz in [60, 120] {
                let s = Sample { arm: Arm::AutoLoad, tick_ms, pref_hz, ..Default::default() };
                assert!(s.arm.adaptive());
                assert!(!s.hold());
                assert_eq!(s.skip(Some(1.), 1.008334), tick_ms == 8.334);
            }
        }
    }

    #[test]
    fn count_steady_and_variable_grants() {
        for (hz, admitted) in [(120, 60), (80, 40), (60, 60), (48, 48), (40, 40), (30, 30)] {
            let mut last = None;
            let mut n = 0;
            for i in 0..hz * 100 {
                let t =
                    976970. + i as f64 / hz as f64 + if i % 2 == 0 { 0.00002 } else { -0.00002 };
                if !Arm::Both.skip(last, t) {
                    last = Some(t);
                    n += 1;
                }
            }
            assert_eq!(n, admitted * 100);
        }
        assert!(!Arm::Both.skip(Some(9.), 9.025));
        assert!(!Arm::Link.skip(Some(9.), 9.0166));
        assert!(!Arm::Link.skip(Some(9.), 9.01583));
        assert!(Arm::Link.skip(Some(9.), 9.00834));
        assert!(!Arm::Min.skip(Some(9.), 9.00834));
        assert!(!Arm::Off.skip(Some(9.), 9.00834));
        assert!(!Arm::Both.skip(None, 9.00834));
        assert!(!Arm::Both.skip(Some(9.), 8.));
        assert!(Arm::Both.hold() && Arm::Min.hold() && !Arm::Link.hold() && !Arm::Off.hold());
    }
}
