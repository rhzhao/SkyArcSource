//! One material library per run: A, F (facade split), D (64 m bound before `detail_sun`) or FD.
//! The answer is read once in `Scene::build`. There is no branch per draw or per pixel.
use super::pipeline::Programs;
use metal::DeviceRef;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(super) enum Pick {
    #[default]
    A,
    F,
    D,
    Fd,
    H,
    Hf,
    G,
    Gf,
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
        [Self::A, Self::F, Self::D, Self::Fd, Self::H, Self::Hf, Self::G, Self::Gf].into_iter().find(|p| p.name() == s)
    }

    pub(super) fn name(self) -> &'static str {
        match self {
            Self::A => "A",
            Self::F => "F",
            Self::D => "D",
            Self::Fd => "FD",
            Self::H => "H",
            Self::Hf => "HF",
            Self::G => "G",
            Self::Gf => "GF",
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
            (Self::H, false) => text!("daylight_h"),
            (Self::Hf, false) => text!("daylight_hf"),
            (Self::G, false) => text!("daylight_g"),
            (Self::Gf, false) => text!("daylight_gf"),
            (Self::A, true) => text!("clear_dusk"),
            (Self::F, true) => text!("clear_dusk_f"),
            (Self::D, true) => text!("clear_dusk_d"),
            (Self::Fd, true) => text!("clear_dusk_fd"),
            (Self::H, true) => text!("clear_dusk_h"),
            (Self::Hf, true) => text!("clear_dusk_hf"),
            (Self::G, true) => text!("clear_dusk_g"),
            (Self::Gf, true) => text!("clear_dusk_gf"),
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
    log(format!("asked={} got={} bytes={}", asked.name(), got.name(), text.len()));
    Ok((programs, got))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::cell::RefCell;
    const ALL: [Pick; 8] = [Pick::A, Pick::F, Pick::D, Pick::Fd, Pick::H, Pick::Hf, Pick::G, Pick::Gf];

    #[test]
    fn names_are_closed() {
        for p in ALL {
            assert_eq!(Pick::parse(p.name()), Some(p));
        }
        for s in ["", "a", "f", "h", "hf", "g", "gf", "DF", "Fd", "Hf", "Gf", "FH", "FG", "H2", "G2", "HFM", "GFM", "HD", "SH", "SG", "KG", "GH", "A ", "FD2"] {
            assert_eq!(Pick::parse(s), None, "{s}");
        }
        assert_eq!(Pick::default(), Pick::A);
        assert_eq!(ALL.map(Pick::code), [0, 10, 20, 30, 40, 50, 60, 70]);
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
                assert_eq!(text.contains("facade_landscape("), matches!(p, Pick::F | Pick::Fd | Pick::Hf | Pick::Gf));
                assert_eq!(text.contains("detail_clear("), matches!(p, Pick::D | Pick::Fd));
                let helpers = if matches!(p, Pick::H | Pick::Hf) { 4 } else { 0 };
                assert_eq!(text.matches("simd_is_helper_thread()").count(), helpers, "{}", p.name());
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

    #[test]
    fn helper246_edits_only_the_four_safe_queries_and_leaves_native_hit_untouched() {
        let body_of = |src: &str, name: &str| -> String {
            let pat = format!(" {name}(\n");
            assert_eq!(src.matches(&pat).count(), 1, "expected unique {name}");
            let start = src.find(&pat).unwrap();
            let open = start + src[start..].find('{').unwrap();
            let end = open + src[open..].find("\n}\n").unwrap();
            src[open..end].to_string()
        };
        let strip_helper = |src: &str, prefix: &str| -> String {
            const GUARD: &str = "    if (metal::simd_is_helper_thread()) return metal::float2(";
            const TAIL: &str = ", -1.0f);\n";
            let mut rest = src.strip_prefix(prefix).expect("missing pick240 header");
            let mut removed = 0usize;
            let mut out = String::with_capacity(rest.len());
            while let Some(i) = rest.find(GUARD) {
                out.push_str(&rest[..i]);
                let after = &rest[i + GUARD.len()..];
                let end = after.find(TAIL).expect("malformed helper246 guard");
                let arg = &after[..end];
                assert!(!arg.is_empty() && arg.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_'));
                rest = &after[end + TAIL.len()..];
                removed += 1;
            }
            out.push_str(rest);
            assert_eq!(removed, 4);
            out
        };
        for dusk in [false, true] {
            for (pick, base, header, base_header) in [
                (Pick::H, Pick::A, "// pick240 H\n", ""),
                (Pick::Hf, Pick::F, "// pick240 HF\n", "// pick240 F\n"),
            ] {
                let text = pick.source(dusk);
                let orig = base.source(dusk);
                for q in ["nativeAny", "reflectedHit", "reliefHit", "airHit"] {
                    let b = body_of(text, q);
                    assert_eq!(b.matches("simd_is_helper_thread()").count(), 1, "{} {q}", pick.name());
                    assert!(b.find("simd_is_helper_thread()").unwrap() < b.find("ray r;").unwrap(), "{} {q}", pick.name());
                }
                assert_eq!(body_of(text, "nativeHit"), body_of(orig, "nativeHit"), "{} nativeHit changed", pick.name());
                assert!(!body_of(text, "nativeHit").contains("simd_is_helper_thread"), "{} nativeHit touched", pick.name());
                let want = orig.strip_prefix(base_header).unwrap();
                assert_eq!(strip_helper(text, header), want, "{} non-helper drift", pick.name());
            }
        }
    }

    #[test]
    fn terrain246_keeps_rt_entries_and_isolates_terrain_changes() {
        let body_of = |src: &str, name: &str| -> String {
            let pat = format!(" {name}(\n");
            assert_eq!(src.matches(&pat).count(), 1, "expected unique {name}");
            let start = src.find(&pat).unwrap();
            let open = start + src[start..].find('{').unwrap();
            let end = open + src[open..].find("\n}\n").unwrap();
            src[open..end].to_string()
        };
        for dusk in [false, true] {
            for p in ALL {
                let text = p.source(dusk);
                let is_g = matches!(p, Pick::G | Pick::Gf);
                for sym in ["crag_field(", "relief_umbra(", "ridge_shared("] {
                    assert_eq!(text.contains(sym), is_g, "{} {sym}", p.name());
                }
            }
            for p in [Pick::G, Pick::Gf] {
                let text = p.source(dusk);
                assert_eq!(text.matches("simd_is_helper_thread()").count(), 0, "{}", p.name());
                assert!(!body_of(text, "hills_lit").contains("fwidth("), "{} hills_lit derivative", p.name());
                assert!(body_of(text, "hills").contains("fwidth("), "{} hills derivative", p.name());
                for (q, hit_op) in [
                    ("nativeAny", "tracer.intersect("),
                    ("nativeHit", "tracer.intersect("),
                    ("reflectedHit", "opaque.intersect("),
                    ("reliefHit", "tracer.intersect("),
                    ("airHit", "tracer.intersect("),
                ] {
                    let b = body_of(text, q);
                    assert!(b.contains(hit_op) && b.contains("intersection_type::none"), "{} {q}", p.name());
                    assert!(!b.contains("simd_is_helper_thread"), "{} {q}", p.name());
                }
            }
        }
    }
}
