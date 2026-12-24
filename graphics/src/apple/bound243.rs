//! DIAGNOSTIC for the Mac lab. Not an optimisation: its pictures are wrong on purpose.
//! `L_BOUND=1` lends the places of F, D and FD to three upper bounds of material cost:
//! F = main-view facades, D = main-view terrain, FD = main-view trees, all else = nothing (null).
//! A bound draws the same triangles with the same vertex function, order and depth state. Only
//! the body of its fragment function is replaced. Trees keep their atlas taps and alpha test.
//! Mirror, shadow, sea and every other pass keep the texts of A.
//! This module exists only in Mac unit tests, see the `cfg` on its declaration in phase242.rs.
use super::{Pick, Programs, Rival};
use metal::DeviceRef;
use std::cell::Cell;

const TEXTS: [&str; 2] = [
    include_str!(concat!(env!("OUT_DIR"), "/daylight.metal")),
    include_str!(concat!(env!("OUT_DIR"), "/clear_dusk.metal")),
];
thread_local! {static DREW: Cell<Option<Part>> = const { Cell::new(None) };}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(in crate::apple) enum Part {
    Null,
    Facade,
    Terrain,
    Trees,
}
impl Part {
    fn of(pick: Pick) -> Self {
        match pick {
            Pick::A => Self::Null,
            Pick::F => Self::Facade,
            Pick::D => Self::Terrain,
            Pick::Fd => Self::Trees,
        }
    }
    pub(in crate::apple) fn name(self) -> &'static str {
        match self {
            Self::Null => "null",
            Self::Facade => "facade-flat",
            Self::Terrain => "terrain-flat",
            Self::Trees => "trees-flat",
        }
    }
    /// Fragment entry, the interpolants its original reads by day, and its flat colour.
    fn entries(self) -> &'static [(&'static str, &'static str, &'static str)] {
        const LAND: &str = "metal::float4(V.p, 0.0) + metal::float4(V.n, 0.0) + V.paint + metal::float4(V.local, 0.0)";
        match self {
            Self::Null => &[],
            Self::Facade => &[(
                "facade_fs",
                "metal::float4(V.p, V.occlusion.y) + metal::float4(V.n, 0.0) + V.paint + metal::float4(V.local, 0.0)",
                "0.30, 0.31, 0.33",
            )],
            // Streamed near tiles use terrain_fs, the permanent survey ridge_fs.
            Self::Terrain => &[
                ("terrain_fs", LAND, "0.16, 0.20, 0.13"),
                (
                    "ridge_fs",
                    "metal::float4(V.p, V.paint.w) + metal::float4(V.n, 0.0) + metal::float4(V.local, 0.0)",
                    "0.16, 0.20, 0.13",
                ),
            ],
            Self::Trees => &[(
                "tree_fs",
                "metal::float4(V.p, V.part) + metal::float4(V.n, V.occlusion.x) + V.paint + metal::float4(V.local, V.occlusion.y) + leaf",
                "0.06, 0.11, 0.05",
            )],
        }
    }
}

pub(in crate::apple) fn wanted() -> bool {
    match std::env::var("L_BOUND").as_deref() {
        Err(std::env::VarError::NotPresent) => false,
        Ok("1") => true,
        other => panic!("L_BOUND must be 1 or absent, got {other:?}"),
    }
}
/// The bound that stands in for a lab arm, or None in ordinary lab runs.
pub(in crate::apple) fn part(arm: &str) -> Option<Part> {
    wanted().then(|| named(arm).unwrap_or_else(|| panic!("no bound for arm {arm}")))
}
fn named(arm: &str) -> Option<Part> {
    Some(match arm {
        "S" => Part::Null,
        "F" | "SF" => Part::Facade,
        "D" | "SD" => Part::Terrain,
        "FD" | "SFD" => Part::Trees,
        _ => return None,
    })
}
/// What the main pass used since the last call.
pub(in crate::apple) fn drew() -> Option<Part> {
    DREW.take()
}

/// Start and end of the body of one fragment function, and the name of its `stage_in` argument.
fn body<'a>(msl: &'a str, entry: &str) -> (usize, usize, &'a str) {
    let head = format!("\nfragment {entry}Output {entry}(\n");
    assert_eq!(msl.matches(&head).count(), 1, "{entry}");
    let at = msl.find(&head).unwrap();
    let from = at + msl[at..].find("\n) {\n").unwrap() + "\n) {\n".len();
    let to = from + msl[from..].find("\n}\n").unwrap() + 1;
    let input = msl[at..from].split_once(&format!("  {entry}Input ")).unwrap().1;
    (from, to, input.split_whitespace().next().unwrap())
}
/// `live` reads every interpolant the original reads, so the vertex stage exports the same data.
/// It adds at most 1/1024 to the colour.
fn flatten(msl: &str, (entry, reads, colour): (&str, &str, &str)) -> String {
    let (from, to, input) = body(msl, entry);
    let kept = if entry == "tree_fs" {
        const TEST: &str = "        metal::discard_fragment();\n    }\n";
        let old = &msl[from..to];
        assert_eq!(old.matches(TEST).count(), 1);
        let kept = &old[..old.find(TEST).unwrap() + TEST.len()];
        assert_eq!(kept.matches("grove_atlas.sample(").count(), 2);
        assert!(kept.contains("< 0.415)") && kept.contains("    metal::float4 leaf = {};\n"));
        kept
    } else {
        assert!(!msl[from..to].contains("discard"));
        ""
    };
    let reads = reads.replace("V.", &format!("{input}."));
    [
        &msl[..from],
        kept,
        &format!("    // DIAGNOSTIC243 flat\n    float live = metal::saturate(metal::abs(metal::dot({reads}, metal::float4(1.0)))) * 0.0009765625;\n    return {entry}Output {{ metal::float4(metal::float3({colour}) + live, 1.0) }};\n"),
        &msl[to..],
    ]
    .concat()
}
fn text(part: Part, dusk: bool) -> String {
    part.entries().iter().fold(TEXTS[usize::from(dusk)].to_string(), |s, &e| flatten(&s, e))
}

/// Both sets are A, compiled again. Only the main pass draws `main`. A failure ends the test.
pub(super) fn build(d: &DeviceRef, asked: Pick) -> Rival {
    let part = Part::of(asked);
    let load = |s: &str| objc::rc::autoreleasepool(|| Programs::compile(d, true, s)).unwrap();
    let set = Rival {
        pick: asked,
        sets: TEXTS.map(load),
        main: Some([false, true].map(|dusk| load(&text(part, dusk)))),
    };
    eprintln!("DIAGNOSTIC243 {} takes the place of {}, NOT an optimisation, main view only", part.name(), asked.name());
    set
}
impl Rival {
    /// Asked once, just before the main pass. The original A of the scene passes through.
    pub(in crate::apple) fn main243<'a>(&'a self, pipes: &'a Programs) -> &'a Programs {
        let Some(main) = &self.main else { return pipes };
        let Some(i) = self.sets.iter().position(|p| std::ptr::eq(p, pipes)) else { return pipes };
        DREW.set(Some(Part::of(self.pick)));
        &main[i]
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn arms_are_closed() {
        for (arm, pick) in [("S", Pick::A), ("SF", Pick::F), ("SD", Pick::D), ("SFD", Pick::Fd)] {
            assert_eq!(named(arm), Some(Part::of(pick)));
        }
        for arm in ["", "A", "M", "SM", "SR", "sf", "SDF"] {
            assert_eq!(named(arm), None, "{arm}");
        }
    }

    #[test]
    fn only_the_named_bodies_change() {
        for dusk in [false, true] {
            let a = TEXTS[usize::from(dusk)];
            assert_eq!(text(Part::Null, dusk), a);
            for part in [Part::Facade, Part::Terrain, Part::Trees] {
                let mut old = a.to_string();
                let mut new = text(part, dusk);
                assert_eq!(new.matches("DIAGNOSTIC243").count(), part.entries().len());
                for word in ["fragment ", "vertex ", "discard_fragment()", "tracer.intersect(", "opaque.intersect(", "[[user(loc"] {
                    assert_eq!(new.matches(word).count(), a.matches(word).count(), "{part:?} {word}");
                }
                for &(entry, ..) in part.entries() {
                    for s in [&mut old, &mut new] {
                        let (from, to, _) = body(s, entry);
                        s.replace_range(from..to, "");
                    }
                }
                assert_eq!(old, new, "{part:?}");
            }
        }
    }
}
