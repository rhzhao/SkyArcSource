//! SKY261_A6R11: what to draw, and when to stand back. Text in, plan out; no
//! engine types, so the table below can be tested alone.

use super::a6r11::Form;

/// What stands in for the 2500 m ranges beyond their limit.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) enum Shape {
    /// Nothing: these ranges end as they do today.
    Nothing,
    /// The original vertices, no simplification. The controls.
    Source,
    Cells([f32; 2]),
}
/// Every part can be tested without the others.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Plan {
    pub shape: Shape,
    /// Parts of the 2500 m twin: its panes, and everything that is not a pane.
    pub glass: bool,
    pub finish: bool,
    /// No end: 2500 m twin, 5000 m faces from 2 m2, whole 10 km ranges.
    pub far: bool,
    /// Source and twin change places over 2500..2900 m, sample by sample.
    pub soft: bool,
    /// The planar water reflection shows what the main view does. Today it
    /// drops the same ranges at 0.18 of their distance.
    pub mirror: bool,
    /// Off (`nomain`): the reflection alone, the main view stays original.
    pub main: bool,
    /// Roofs and small walls from 2 m2 that grouping leaves out, and 99 %
    /// instead of 95 % of the walls that stay verbatim. Past 5 km also every
    /// small face in front of something, not of a window alone.
    pub full: bool,
    /// What a wall that qualifies for grouping is drawn with. `unjoined`: the
    /// rectangles of its cells. `unmerged`: all its visible source faces.
    pub form: Form,
    /// `fabric`, with `unmerged` only: just the materials that `skin` takes.
    pub fabric: bool,
    /// Also the faces of the 2500 m ranges that are left out in front of glass
    /// that stays: rails, kerbs, small walls.
    pub guard: bool,
    /// `deep`, with `guard` only: also those in front of glass of the 5000 m
    /// ranges, which goes on without them today from 2500 m.
    pub deep: bool,
    pub cross: bool,
    /// Also the glass of those ranges that is left out as too small, or for
    /// not being upright.
    pub panes: bool,
}
/// `group+far+soft+mirror+full`; the first word is required, the rest free.
pub(crate) fn parse(text: &str) -> Result<(Plan, bool), String> {
    let mut words = text.split('+');
    let first = words.next().unwrap_or("");
    let (shape, glass, finish) = match first {
        "none" => (Shape::Nothing, false, false),
        "glass" => (Shape::Source, true, false),
        "finish" => (Shape::Source, false, true),
        "skin" => (Shape::Source, true, true),
        "pane" => (Shape::Cells([1.6, 2.4]), true, true),
        "group" => (Shape::Cells([5.4, 2.4]), true, true),
        "wide" => (Shape::Cells([10.8, 2.4]), true, true),
        _ => return Err(format!("unknown first word {first:?}")),
    };
    let words: Vec<&str> = words.collect();
    const KNOWN: [&str; 15] = [
        "far", "soft", "mirror", "full", "noglass", "nofinish", "nomain", "join", "unjoined",
        "unmerged", "fabric", "guard", "panes", "deep", "cross",
    ];
    for (i, w) in words.iter().enumerate() {
        if !KNOWN.contains(w) {
            return Err(format!("unknown word {w:?}"));
        }
        if words[..i].contains(w) {
            return Err(format!("{w} is there twice"));
        }
    }
    let has = |w: &str| words.contains(&w);
    let plan = Plan {
        shape,
        glass: glass && !has("noglass"),
        finish: finish && !has("nofinish"),
        far: has("far"),
        soft: has("soft"),
        mirror: has("mirror"),
        main: !has("nomain"),
        full: has("full"),
        form: match (has("unjoined"), has("unmerged")) {
            (true, true) => return Err("unjoined or unmerged, not both".into()),
            (true, _) => Form::Cells,
            (_, true) => Form::Source,
            _ => Form::Joined,
        },
        fabric: has("fabric"),
        guard: has("guard"),
        deep: has("deep"),
        cross: has("cross"),
        panes: has("panes"),
    };
    // Words that would do nothing are refused: a test must not look switched
    // on when it is not.
    let cells = matches!(shape, Shape::Cells(_));
    if (has("noglass") || has("nofinish") || plan.full) && !cells {
        return Err("noglass, nofinish and full need pane, group or wide".into());
    }
    if cells && !plan.glass && !plan.finish {
        return Err("noglass+nofinish leaves nothing, use none".into());
    }
    if plan.form != Form::Joined && !cells {
        return Err("unjoined and unmerged need pane, group or wide".into());
    }
    if plan.fabric && plan.form != Form::Source {
        return Err("fabric needs unmerged: rectangles mix their materials".into());
    }
    if plan.panes && !(cells && plan.glass) {
        return Err("panes needs pane, group or wide, and their glass".into());
    }
    if plan.guard && !(plan.glass && plan.finish) {
        return Err("guard is for windows and what stands before them, it needs both".into());
    }
    if plan.cross && (!plan.guard || !plan.panes || !plan.far || plan.deep) {
        return Err("cross needs guard+panes+far without deep".into());
    }
    if plan.deep && !plan.guard {
        return Err("deep is guard for the next ranges, it needs guard".into());
    }
    if !plan.main && (plan.soft || !plan.mirror) {
        return Err("nomain is for the reflection: it needs mirror and excludes soft".into());
    }
    if shape == Shape::Nothing && !(plan.far || plan.soft || plan.mirror) {
        return Err("none needs far, soft or mirror".into());
    }
    Ok((plan, has("join")))
}

/// How another switch relates to this layer.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) enum With {
    /// Draws, hides, repaints or renumbers the same ranges: never together.
    Never,
    /// Only together with `join`: other pages, or a difference in look.
    Join,
    Free,
}
use With::*;
/// Every SKY261 switch known on 25 December. What each one touches is in
/// READY.md. One that is not listed stops this layer: a renamed switch went
/// unnoticed in the second round (HOUSE for A1) and both drew the same walls.
const TABLE: [(&str, With); 72] = [
    ("A", Never),
    ("A1", Never),
    ("A2", Never),
    ("A5", Never),
    ("A6", Never),
    ("A6R2", Never),
    ("A6R3", Never),
    ("A6R4", Never),
    ("A6R5", Never),
    ("A6R6", Never),
    ("A6R7", Never),
    ("A6R8", Never),
    ("A6R9", Never),
    ("A6R10", Never),
    ("HOUSE", Never),
    ("WINDOW", Never),
    ("C5", Never),
    ("D2", Never),
    // Page 00 itself, but only if B is on; see `blocks`.
    ("B_BASE", Never),
    // Rewrites the paint of page 00 after the twin has copied it (AN11).
    ("F", Never),
    // Redraws the windows of page 00 within B_BASE.
    ("B_WINDOW", Never),
    ("C4_IO", Join),
    ("C6", Join),
    ("C6_B6", Join),
    ("C6_PAGE", Join),
    ("C6_KEY", Join),
    // District pages only, page 00 keeps its buffers.
    ("A3T", Join),
    ("C1_IO", Join),
    // A4 records, the rest set up a switch that is itself in this table.
    ("A4", Free),
    ("B_RESOURCES", Free),
    ("D2_SCOPE", Free),
    ("F_ANGLE", Free),
    ("F_READONLY", Free),
    ("B_FACADE", Free),
    ("B_STAGE", Free),
    ("A3", Free),
    ("B", Free),
    ("B5", Free),
    ("B6", Free),
    ("B_BATCH", Free),
    ("B_COPY", Free),
    ("B_CPU", Free),
    ("B_DIRECT", Free),
    ("B_GUARD", Free),
    ("B_MEM", Free),
    ("B_MEMORY", Free),
    ("B_MEND", Free),
    ("B_PACK", Free),
    ("B_SLIM", Free),
    ("B_START", Free),
    ("C", Free),
    ("C2", Free),
    ("C2_PREPARE", Free),
    ("C4", Free),
    ("C_SURVEY", Free),
    ("D", Free),
    ("D2_PACK", Free),
    ("D3", Free),
    ("D_ALLOW_BROKEN", Free),
    ("D_FAULT_CONTROL", Free),
    // Counts leaves of the wild trees, draws nothing.
    ("D_LEAF", Free),
    ("E", Free),
    ("E2", Free),
    ("E3", Free),
    ("F2", Free),
    // Another vapour shader behind the aircraft; the pace and the log of a test flight.
    ("D7", Free),
    ("P2", Free),
    ("P2_END", Free),
    ("PRESENT_CSV", Free),
    ("HOUSE_MIN", Free),
    ("HOUSE_PACK", Free),
    ("A6R11", Free),
];
/// Reports and file locations change no picture.
const QUIET: [&str; 6] = ["_LOG", "_TRACE", "_DATA", "_DIR", "_COUNTS", "_AUDIT"];
pub(crate) fn relation(name: &str) -> Option<With> {
    if QUIET.iter().any(|q| name.ends_with(q)) {
        return Some(Free);
    }
    TABLE.iter().find(|e| e.0 == name).map(|e| e.1)
}
/// "base" counts as on: some paths then still draw the page, their own way.
pub(crate) fn on(value: &str) -> bool {
    let v = value.trim();
    !(v.is_empty() || v == "0" || v.eq_ignore_ascii_case("off"))
}

/// Whether the renderer's own text holds B's paths for daily flight. Those have
/// no switch the table could know, and may have been installed after this layer.
pub(crate) fn fixed(host: &str) -> bool {
    const SCENE: &str = "b261::Scene::new(";
    host.split(SCENE).skip(1).any(|t| {
        let call = t.split(';').next().unwrap_or(t);
        call.contains("DevFlight(_)")
    })
}

/// `vars`: the whole environment. Ok(None): not asked for. Err: asked for,
/// but standing back, and why.
pub(crate) fn plan(vars: impl Iterator<Item = (String, String)>) -> Result<Option<Plan>, String> {
    let mut set: Vec<(String, String)> = vars
        .filter_map(|(n, v)| Some((n.strip_prefix("SKY261_")?.to_string(), v)))
        .filter(|(_, v)| on(v))
        .collect();
    set.sort();
    let Some(text) = set.iter().find(|e| e.0 == "A6R11").map(|e| e.1.trim()) else {
        return Ok(None);
    };
    let (plan, join) = parse(text)?;
    let b = set.iter().any(|e| e.0 == "B");
    let mut why = vec![];
    for (name, value) in &set {
        let reason = match relation(name) {
            Some(Free) => continue,
            // Without B its base page is not loaded and page 00 is untouched.
            Some(Never) if name == "B_BASE" && !b => continue,
            Some(Never) => "the same walls",
            Some(Join) if join => continue,
            Some(Join) => "add +join to allow it",
            None => "unknown, classify it in a6r11_switch.rs first",
        };
        why.push(format!("SKY261_{name}={value} ({reason})"));
    }
    if why.is_empty() {
        Ok(Some(plan))
    } else {
        Err(why.join(", "))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn ask(list: &[(&str, &str)]) -> Result<Option<Plan>, String> {
        plan(
            list.iter()
                .map(|e| (format!("SKY261_{}", e.0), e.1.to_string()))
                .chain([("PATH".into(), "/bin".into())]),
        )
    }
    #[test]
    fn ot2_an3_no_two_paths_for_the_same_walls() {
        // OT2's own pair, with the real switch of A1, and the later one.
        for rival in [
            "HOUSE", "WINDOW", "A", "A1", "A2", "A5", "A6", "A6R2", "A6R3", "A6R4", "A6R5", "A6R6",
            "A6R7", "A6R8", "A6R9", "A6R10", "B_WINDOW", "C5", "D2", "F",
        ] {
            for value in ["marked", "1", "base", "roof", "group+far", "nonsense"] {
                for mine in ["group", "group+far+join"] {
                    let e = ask(&[("A6R11", mine), (rival, value)]).unwrap_err();
                    assert!(
                        e.contains(&format!("SKY261_{rival}={value} (the same walls)")),
                        "{e}"
                    );
                }
            }
            for value in ["", "0", "off", "OFF", " off "] {
                assert!(
                    ask(&[("A6R11", "group"), (rival, value)])
                        .unwrap()
                        .is_some()
                );
            }
            assert_eq!(ask(&[(rival, "1")]), Ok(None));
        }
    }
    #[test]
    fn an11_fixed_daily_paths_are_found_whatever_came_first() {
        let host = |test: &str| {
            format!("let mut b261 = b261::Scene::new(d, atlas.is_none(){test});\nlet x = 1;")
        };
        assert!(fixed(&host(
            " &&\n  matches!(twilight_policy,TwilightPolicy::DevFlight(_))"
        )));
        for other in ["", " && !_drone"] {
            let s = host(other) + "matches!(p, TwilightPolicy::DevFlight(_))";
            assert!(!fixed(&s), "{other}");
        }
        assert!(!fixed("matches!(p, TwilightPolicy::DevFlight(_))"));
    }
    #[test]
    fn an3_b_is_free_until_it_takes_the_base_page() {
        assert!(
            ask(&[
                ("A6R11", "group"),
                ("B", "g2"),
                ("B_PACK", "1"),
                ("B_MEMORY", "share")
            ])
            .unwrap()
            .is_some()
        );
        assert!(
            ask(&[("A6R11", "group"), ("B", "g2"), ("B_BASE", "0")])
                .unwrap()
                .is_some()
        );
        assert!(
            ask(&[("A6R11", "group"), ("B_BASE", "1")])
                .unwrap()
                .is_some()
        );
        for base in ["1", "only"] {
            assert!(ask(&[("A6R11", "group+join"), ("B", "g2"), ("B_BASE", base)]).is_err());
        }
    }
    #[test]
    fn other_pages_need_a_word_and_new_names_stop() {
        for other in ["C4_IO", "C6", "C6_PAGE", "C6_KEY", "A3T", "C1_IO"] {
            assert!(
                ask(&[("A6R11", "group"), (other, "1")])
                    .unwrap_err()
                    .contains("+join")
            );
            assert!(
                ask(&[("A6R11", "group+join"), (other, "1")])
                    .unwrap()
                    .is_some()
            );
        }
        assert!(
            ask(&[("A6R11", "group+join"), ("A9", "1")])
                .unwrap_err()
                .contains("unknown")
        );
        assert!(
            ask(&[
                ("A6R11", "group"),
                ("A9_LOG", "1"),
                ("A9", "0"),
                ("B_DATA", "/x")
            ])
            .unwrap()
            .is_some()
        );
        // All reasons at once, not one per start.
        let e = ask(&[
            ("A6R11", "group"),
            ("HOUSE", "marked"),
            ("D2", "1"),
            ("C6_PAGE", "keep"),
        ])
        .unwrap_err();
        assert!(["HOUSE", "D2", "C6_PAGE"].iter().all(|n| e.contains(n)));
        for (i, e) in TABLE.iter().enumerate() {
            assert!(TABLE[..i].iter().all(|o| o.0 != e.0));
        }
    }
    #[test]
    fn words_that_do_nothing_are_refused() {
        for off in ["", "0", "off", "OFF"] {
            assert_eq!(ask(&[("A6R11", off)]), Ok(None));
        }
        for bad in [
            "far",
            "Group",
            "group+",
            "group+far+far",
            "group far",
            "group+x",
            "+far",
            "1",
            "none",
            "none+full+far",
            "group+noglass+nofinish",
            "glass+noglass",
            "skin+full",
            "group+nomain",
            "group+mirror+nomain+soft",
            "none+join",
            "skin+unmerged",
            "skin+unjoined",
            "group+unjoined+unmerged",
            "group+unjoined+fabric",
            "none+far+unmerged",
            "group+fabric",
            "skin+fabric",
            "none+far+guard",
            "none+far+panes",
            "skin+panes",
            "group+noglass+guard",
            "group+far+deep",
            "group+far+panes+deep",
            "none+far+deep",
            "group+nofinish+guard",
            "group+noglass+panes",
            "glass+guard",
            "finish+guard",
            "group+guard+guard",
        ] {
            assert!(ask(&[("A6R11", bad)]).is_err(), "{bad}");
        }
        for good in [
            "none+far",
            "none+soft",
            "none+mirror",
            "finish",
            "group+nofinish",
            "group+noglass+far",
            "group+mirror+nomain",
            "group+mirror+nomain+far",
            "wide+full+far+soft+mirror",
            "group+unjoined",
            "group+unmerged",
            "group+unmerged+fabric+far+soft",
            "group+guard",
            "group+guard+deep",
            "skin+far+guard+deep",
            "skin+far+guard",
            "wide+full+far+soft+mirror+guard+panes",
            "group+unmerged+fabric+guard+panes",
            "group+nofinish+panes",
        ] {
            assert!(ask(&[("A6R11", good)]).unwrap().is_some(), "{good}");
        }
    }
    /// The hand-over table: each pair must differ in exactly one property.
    #[test]
    fn every_attribution_pair_changes_one_thing() {
        // What a plan does, not how it is written: the source shapes group
        // nothing and take the materials of `fabric` too.
        let fields = |p: Plan| {
            [
                match (p.shape, p.form) {
                    (Shape::Cells(_), Form::Joined) => 0,
                    (Shape::Cells(_), Form::Cells) => 1,
                    _ => 2,
                } as u8,
                (p.fabric || p.shape == Shape::Source).into(),
                (p.shape == Shape::Nothing).into(),
                p.glass.into(),
                p.finish.into(),
                p.far.into(),
                p.soft.into(),
                p.mirror.into(),
                p.full.into(),
                p.guard.into(),
                p.deep.into(),
                p.panes.into(),
            ]
        };
        let text = include_str!("a6r11_pairs.md");
        let mut seen = 0;
        for line in text.lines().filter(|l| l.starts_with("| `")) {
            let cell: Vec<&str> = line
                .split('|')
                .map(|c| c.trim().trim_matches('`'))
                .collect();
            let (with, without) = (parse(cell[1]).unwrap().0, cell[2]);
            seen += 1;
            if without == "off" {
                continue;
            }
            let without = parse(without).unwrap().0;
            let (a, b) = (fields(with), fields(without));
            // Source faces are not faded, rectangles are: with `soft` these
            // two would also change the pipelines.
            let source = |p: Plan| p.form == Form::Source;
            assert!(source(with) == source(without) || !with.soft, "{line}");
            assert!(with != without && with.main == without.main, "{line}");
            assert_eq!(
                (0..12).filter(|&i| a[i] != b[i]).count()
                    + usize::from(with.shape != without.shape && a[2] == b[2]),
                1,
                "{line}"
            );
        }
        assert!(seen >= 29, "{seen}");
    }
}
