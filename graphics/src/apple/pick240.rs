//! One material library per run: A, F (facade split), D (64 m bound before `detail_sun`) or FD.
//! The answer is read once in `Scene::build`. There is no branch per draw or per pixel.
#[cfg(target_os = "ios")]
compile_error!("helper243 borrows the number of library D and is for the Mac lab only");
use super::pipeline::Programs;
use metal::DeviceRef;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(super) enum Pick {
    #[default]
    A,
    F,
    D,
    Fd,
}

macro_rules! text {
    ($name:literal) => {
        include_str!(concat!(env!("OUT_DIR"), "/", $name, ".metal"))
    };
}

impl Pick {
    /// `None` for anything else. The caller must refuse the run, not fall back to A.
    #[allow(dead_code)]
    pub(super) fn parse(s: &str) -> Option<Self> {
        [Self::A, Self::F, Self::D, Self::Fd].into_iter().find(|p| p.name() == s)
    }

    pub(super) fn name(self) -> &'static str {
        match self {
            Self::A => "A",
            Self::F => "F",
            Self::D => "D",
            Self::Fd => "FD",
        }
    }

    /// Tens digit of the `library` column in route218.csv.
    pub(super) fn code(self) -> u8 {
        10 * self as u8
    }

    fn source(self, dusk: bool) -> &'static str {
        match (self, dusk) {
            (Self::A, false) => text!("daylight"),
            (Self::F, false) => text!("daylight_f"),
            (Self::D, false) => text!("daylight_d"),
            (Self::Fd, false) => text!("daylight_fd"),
            (Self::A, true) => text!("clear_dusk"),
            (Self::F, true) => text!("clear_dusk_f"),
            (Self::D, true) => text!("clear_dusk_d"),
            (Self::Fd, true) => text!("clear_dusk_fd"),
        }
    }

    /// Reads the label that the build wrote into the text itself. A has none.
    fn of(text: &str) -> Self {
        text.strip_prefix("// pick240 ")
            .and_then(|t| Self::parse(t.split_whitespace().next()?))
            .unwrap_or_default()
    }
}

/// Compiles the asked library. If that fails, the caller gets A of the same period and `Pick::A`.
/// Only a failure of A itself is an error, and scene.rs handles it as before.
pub(super) fn load(d: &DeviceRef, asked: Pick, dusk: bool) -> Result<(Programs, Pick), String> {
    let period = if dusk { "dusk" } else { "day" };
    let build = |text: &str| Programs::compile(d, true, text);
    choose(asked, dusk, build, |line| eprintln!("Duo240 library {period} {line}"))
}

fn choose<T>(
    asked: Pick,
    dusk: bool,
    build: impl Fn(&str) -> Result<T, String>,
    log: impl Fn(String),
) -> Result<(T, Pick), String> {
    let text = asked.source(dusk);
    let (text, programs) = match build(text) {
        Err(e) if asked != Pick::A => {
            log(format!("asked={} REJECTED: {e}", asked.name()));
            let text = Pick::A.source(dusk);
            (text, build(text)?)
        }
        result => (text, result?),
    };
    let got = Pick::of(text);
    let note = text.lines().next().and_then(|l| l.split_once(" helper243=")).map_or("none", |l| l.1);
    log(format!("asked={} got={} bytes={} helper243={note}", asked.name(), got.name(), text.len()));
    Ok((programs, got))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::cell::RefCell;
    const ALL: [Pick; 4] = [Pick::A, Pick::F, Pick::D, Pick::Fd];

    #[test]
    fn names_are_closed() {
        for p in ALL {
            assert_eq!(Pick::parse(p.name()), Some(p));
        }
        for s in ["", "a", "f", "DF", "Fd", "A ", "FD2"] {
            assert_eq!(Pick::parse(s), None, "{s}");
        }
        assert_eq!(Pick::default(), Pick::A);
        assert_eq!(ALL.map(Pick::code), [0, 10, 20, 30]);
    }

    #[test]
    fn a_failed_candidate_falls_back_to_the_same_period() {
        for dusk in [false, true] {
            for asked in ALL {
                let log = RefCell::new(vec![]);
                let say = |s: String| log.borrow_mut().push(s);
                let (text, got) = choose(asked, dusk, |t| Ok(t.len()), say).unwrap();
                assert_eq!((text, got), (asked.source(dusk).len(), asked));
                assert_eq!(log.borrow().len(), 1);

                log.borrow_mut().clear();
                let only_a = |t: &str| if Pick::of(t) == Pick::A { Ok(t.len()) } else { Err("no".into()) };
                let (text, got) = choose(asked, dusk, only_a, say).unwrap();
                assert_eq!((text, got), (Pick::A.source(dusk).len(), Pick::A));
                assert_eq!(log.borrow().iter().any(|s| s.contains("REJECTED")), asked != Pick::A);
                assert!(log.borrow().last().unwrap().contains("got=A"));

                assert!(choose(asked, dusk, |_| Err::<(), _>("no".into()), say).is_err());
            }
        }
    }

    #[test]
    fn libraries_keep_every_hardware_query() {
        let clear = |s: &str| {
            s.replace("g.sun.w", "0.24f").replace("g.climate.x", "0.0f").replace("g.atmosphere.x", "0.0f")
        };
        for dusk in [false, true] {
            let a = Pick::A.source(dusk);
            assert!(!a.contains("facade_landscape") && !a.contains("detail_clear"));
            for p in ALL {
                let text = p.source(dusk);
                assert_eq!(Pick::of(text), p);
                assert_eq!(text.contains("facade_landscape("), matches!(p, Pick::F | Pick::Fd));
                assert_eq!(text.contains("detail_clear("), p == Pick::Fd);
                let five = if p == Pick::D { 5 } else { 0 };
                assert_eq!(text.matches("simd_is_helper_thread()").count(), five);
                assert_eq!(text.lines().next() == Some("// pick240 D helper243=N"), p == Pick::D);
                for word in [
                    "tracer.intersect(",
                    "opaque.intersect(",
                    "intersection_query<triangle_data>",
                    "accept_any_intersection(true)",
                    "fragment ",
                    "vertex ",
                    "discard_fragment()",
                ] {
                    assert!(a.contains(word), "{word}");
                    assert_eq!(text.matches(word).count(), a.matches(word).count(), "{} {word}", p.name());
                }
                assert_eq!(Pick::source(p, true), clear(Pick::source(p, false)));
            }
        }
    }
}
