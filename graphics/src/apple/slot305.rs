//! iOS T2 diagnostic. A rate request is a hint. Observe the real link and drawable separately.
#[derive(Debug, Copy, Clone, Default, Eq, PartialEq)]
#[repr(u8)]
pub(super) enum Arm {
    #[default]
    Off = 0,
    Link = 1,
    Min = 2,
    Both = 3,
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
                        _ => return None,
                    })
                }
                _ => return None,
            }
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
        for bad in ["--j-slot", "--j-slot off", "--townleaf305", "--j-still strips",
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
