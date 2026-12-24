//! Mac offline test host only. Strict run options, and proof that a facade
//! library belongs to the period under test. Std only, no Metal.
//!
//! Clear dusk is F with three globals frozen, see `LIVE`. A library is admitted
//! only if its registered row and its code both agree with SKYARC_PERIOD.
//! The row is a declaration that lineage.py made from the file name.
use std::{collections::HashSet, ffi::OsString};

/// Live global in daylight, and the literal that replaces it in clear dusk.
pub const LIVE: [(&str, &str); 3] =
    [("g.sun.w", "0.24f"), ("g.climate.x", "0.0f"), ("g.atmosphere.x", "0.0f")];
pub const HEADER: &str = "period\tbase_sha256\tsha256\tdusk_sha256\tpath";

pub fn period(v: Option<OsString>) -> Result<u8, String> {
    match v.as_deref().and_then(|s| s.to_str()) {
        Some("0") => Ok(0),
        Some("1") => Ok(1),
        _ => Err(format!("SKYARC_PERIOD must be 0 (daylight) or 1 (clear dusk), not {v:?}")),
    }
}
/// Unset and 0 are off, 1 is on. Anything else is a mistake.
pub fn flag(name: &str, v: Option<OsString>) -> Result<bool, String> {
    match v.as_deref().map(|s| s.to_str()) {
        None | Some(Some("0")) => Ok(false),
        Some(Some("1")) => Ok(true),
        _ => Err(format!("{name} must be 0 or 1, not {v:?}")),
    }
}

/// MAC_MATH: unset keeps every compile as it was, "safe" is for images only.
pub fn math(v: Option<OsString>, read: Option<OsString>) -> Result<bool, String> {
    match v.as_deref().map(|s| s.to_str()) {
        None => Ok(false),
        Some(Some("safe")) if read.as_deref().and_then(|s| s.to_str()) == Some("1") => Ok(true),
        Some(Some("safe")) => Err(format!("MAC_MATH=safe needs SKYARC_READ=1, not {read:?}")),
        _ => Err(format!("MAC_MATH must be unset or safe, not {v:?}")),
    }
}

/// The clear dusk form of a source. A clear dusk source maps to itself.
pub fn dusk_of(text: &str) -> String {
    let mut out = text.to_owned();
    for (live, fixed) in LIVE { out = out.replace(live, fixed); }
    out
}

/// Comments may mention either period.
fn code(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    let mut rest = text;
    while let Some(at) = rest.find('/') {
        let (head, tail) = rest.split_at(at);
        out.push_str(head);
        rest = if tail.starts_with("//") {
            tail.find('\n').map_or("", |n| &tail[n..])
        } else if tail.starts_with("/*") {
            out.push(' ');
            tail[2..].find("*/").map_or("", |n| &tail[n + 4..])
        } else {
            out.push('/');
            &tail[1..]
        };
    }
    out.push_str(rest);
    out
}
fn lines(code: &str) -> HashSet<&str> {
    code.lines().map(str::trim).filter(|l| !l.is_empty()).collect()
}

#[derive(Debug, PartialEq)]
pub struct Evidence {
    /// Uses of each `LIVE` global in code.
    pub live: [usize; 3],
    /// Distinct F lines that differ between the periods, and how many survive.
    pub sites: usize,
    pub kept: usize,
}
/// `day` and `dusk` are the two frozen F sources.
pub fn content(text: &str, period: u8, day: &str, dusk: &str) -> Result<Evidence, String> {
    let (text, day, dusk) = (code(text), code(day), code(dusk));
    let (mine, day, dusk) = (lines(&text), lines(&day), lines(&dusk));
    let (own, other) = if period == 0 { (&day, &dusk) } else { (&dusk, &day) };
    let live = LIVE.map(|(name, _)| text.matches(name).count());
    if period == 0 && live.contains(&0) {
        return Err(format!("not daylight: live globals {live:?}"));
    }
    if period != 0 && live != [0; 3] {
        return Err(format!("not clear dusk: live globals {live:?}"));
    }
    // Daylight with single lines frozen, anywhere in the file. A candidate may keep
    // all of F as dead code beside a private copy, so a surviving live original
    // proves nothing. No frozen form of an F line is an ordinary line of day F.
    if period == 0 {
        for line in day.difference(&dusk).filter(|l| !mine.contains(**l)) {
            let frozen = dusk_of(line);
            if !day.contains(frozen.as_str()) && mine.contains(frozen.as_str()) {
                return Err(format!("not daylight: frozen line {frozen}"));
            }
        }
        // Catches renamed lines too. Zero is too common for the same rule.
        let sun = |l: &&str| l.match_indices(LIVE[0].1).any(|(i, _)| !l[..i].ends_with(|c: char| c.is_ascii_digit()));
        if !day.iter().any(sun) {
            if let Some(l) = mine.iter().find(|l| sun(*l)) { return Err(format!("not daylight: clear dusk sun in {l}")); }
        }
    }
    let sites = own.difference(other).count();
    let kept = own.difference(other).filter(|l| mine.contains(**l)).count();
    if kept == 0 { return Err("no period line of F is left, origin unknown".into()); }
    Ok(Evidence { live, sites, kept })
}

/// Every row is checked, so a damaged list never admits anything.
fn row<'a>(list: &'a str, sha: &str) -> Result<[&'a str; 5], String> {
    let body = list.strip_suffix('\n').unwrap_or(list);
    let mut all = body.split('\n');
    if all.next() != Some(HEADER) { return Err("lineage: bad header".into()); }
    let hex = |s: &str| s.len() == 64 && s.bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f'));
    let mut seen = HashSet::new();
    let mut found = None;
    for (n, line) in all.enumerate() {
        let c: Vec<&str> = line.split('\t').collect();
        let [p, base, own, dusk, path] = c[..] else { return Err(format!("lineage row {}: need 5 columns", n + 1)) };
        if !matches!(p, "0" | "1") || !hex(base) || !hex(own) || !hex(dusk) || !path.starts_with('/') {
            return Err(format!("lineage row {}: bad value", n + 1));
        }
        if !seen.insert(own) { return Err(format!("lineage row {}: repeated sha256", n + 1)); }
        if own == sha { found = Some([p, base, own, dusk, path]); }
    }
    found.ok_or_else(|| format!("lineage: {sha} is not registered"))
}

/// `sha` must already be the digest of `text`.
pub fn admit(text: &str, sha: &str, period: u8, day: &str, dusk: &str, list: &str,
    sha256: fn(&[u8]) -> String) -> Result<Evidence, String> {
    let [p, base, _, frozen, _] = row(list, sha)?;
    if p != period.to_string() { return Err(format!("lineage: registered for period {p}, run is {period}")); }
    let own = if period == 0 { day } else { dusk };
    if base != sha256(own.as_bytes()) {
        return Err("lineage: registered for another F".into());
    }
    if frozen != sha256(dusk_of(text).as_bytes()) { return Err("lineage: wrong clear dusk digest".into()); }
    content(text, period, day, dusk)
}

#[cfg(test)]
mod tests {
    use super::*;
    const DAY: &str = "// F\nfloat a = g.sun.w;\nfloat b = g.climate.x;\nfloat c = g.atmosphere.x;\nreturn a / b;\n";
    /// A stand-in digest. The host passes its real SHA-256.
    fn sum(b: &[u8]) -> String {
        format!("{:064x}", b.iter().fold(7u128, |h, &x| (h ^ u128::from(x)).wrapping_mul(0x100000001b3)))
    }
    fn line(p: u8, text: &str) -> String {
        let base = if p == 0 { DAY.to_owned() } else { dusk_of(DAY) };
        format!("{p}\t{}\t{}\t{}\t/x.metal", sum(base.as_bytes()), sum(text.as_bytes()), sum(dusk_of(text).as_bytes()))
    }
    fn go(text: &str, p: u8, list: &str) -> Result<Evidence, String> {
        admit(text, &sum(text.as_bytes()), p, DAY, &dusk_of(DAY), list, sum)
    }

    #[test]
    fn options_are_explicit() {
        assert_eq!((period(Some("0".into())), period(Some("1".into()))), (Ok(0), Ok(1)));
        for bad in [None, Some(""), Some("2"), Some("00"), Some("01"), Some("+1"), Some(" 1"), Some("dusk")] {
            assert!(period(bad.map(OsString::from)).is_err(), "{bad:?}");
        }
        assert_eq!((flag("X", None), flag("X", Some("0".into())), flag("X", Some("1".into()))), (Ok(false), Ok(false), Ok(true)));
        for bad in ["", "2", "true", "on", " 1"] { assert!(flag("X", Some(bad.into())).is_err(), "{bad}"); }
    }
    #[test]
    fn safe_math_is_for_images() {
        let go = |v: Option<&str>, r: Option<&str>| math(v.map(OsString::from), r.map(OsString::from));
        for r in [None, Some("0"), Some("1")] { assert_eq!(go(None, r), Ok(false)); }
        assert_eq!(go(Some("safe"), Some("1")), Ok(true));
        for r in [None, Some("0"), Some(""), Some("yes")] { assert!(go(Some("safe"), r).unwrap_err().contains("SKYARC_READ=1")); }
        for v in ["", "0", "1", "fast", "relaxed", "SAFE", "safe "] {
            assert!(go(Some(v), Some("1")).unwrap_err().contains("unset or safe"), "{v:?}");
        }
    }
    #[test]
    fn both_periods_and_edited_candidates_pass() {
        let edited = DAY.replace("return a / b;", "return a * 0.0f + 0.25f; // was g.sun.w, 0.24f");
        for text in [DAY.to_owned(), edited] {
            let list = [HEADER.to_owned(), line(0, &text), line(1, &dusk_of(&text))].join("\n");
            for (p, t, live) in [(0, text.clone(), [1; 3]), (1, dusk_of(&text), [0; 3])] {
                assert_eq!(go(&t, p, &list), Ok(Evidence { live, sites: 3, kept: 3 }));
                assert_eq!(go(&t, p, &format!("{list}\n")), go(&t, p, &list));
                assert!(go(&t, 1 - p, &list).unwrap_err().contains("registered for period"));
            }
        }
    }
    #[test]
    fn content_overrules_a_wrong_label() {
        // Registered with matching digests, but under the other period.
        let dusk = dusk_of(DAY);
        for (p, text) in [(1, DAY), (0, dusk.as_str())] {
            let e = go(text, p, &[HEADER.to_owned(), line(p, text)].join("\n")).unwrap_err();
            assert!(e.contains("live globals"), "{e}");
        }
        // One frozen line among live ones, and one live line among frozen ones.
        let half = DAY.replace("float a = g.sun.w;", "float a = 0.24f;\nfloat d = g.sun.w;");
        assert!(content(&half, 0, DAY, &dusk).unwrap_err().contains("frozen line"));
        // A private copy frozen beside the live original, for each global.
        for line in ["float a = 0.24f;", "float b = 0.0f;", "float c = 0.0f;"] {
            let e = content(&format!("{DAY}float qh() {{\n    {line}\n}}\n"), 0, DAY, &dusk).unwrap_err();
            assert!(e.contains("frozen line"), "{e}");
        }
        // Renamed: the sun is still recognised, a plain zero is not.
        assert!(content(&format!("{DAY}float q = 0.24f;\n"), 0, DAY, &dusk).unwrap_err().contains("clear dusk sun"));
        assert!(content(&format!("{DAY}float q = 0.0f;\nfloat r = 10.24f;\n"), 0, DAY, &dusk).is_ok());
        assert!(content(&format!("{dusk}float d = g.climate.x;\n"), 1, DAY, &dusk).is_err());
        // Comments do not count as code, in either direction.
        assert!(content(&format!("{dusk}/* g.sun.w */ // g.climate.x\n"), 1, DAY, &dusk).is_ok());
        assert!(content("// g.sun.w g.climate.x g.atmosphere.x\n", 0, DAY, &dusk).is_err());
        assert!(content("x = 1.0;", 1, DAY, &dusk).unwrap_err().contains("origin unknown"));
    }
    #[test]
    fn damaged_lists_admit_nothing() {
        let good = line(0, DAY);
        for bad in [String::new(), good.clone(), HEADER.into(), format!("{HEADER}\n{good}\n{good}"),
            format!("{HEADER}\n{good}\n\n"), format!("{HEADER}\n{good}\tx"), format!("{HEADER}\r\n{good}"),
            format!("{HEADER}\n{}", good.replacen('0', "2", 1)), format!("{HEADER}\n{}", good.replace("/x", "x")),
            format!("{HEADER}\n{good}\nbroken"),
            format!("{HEADER}\n{}", good.replace(&sum(dusk_of(DAY).as_bytes()), &"0".repeat(64)))] {
            assert!(go(DAY, 0, &bad).is_err(), "{bad}");
        }
        let other = good.split('\t').enumerate().map(|(i, c)| if i == 1 { "f".repeat(64) } else { c.into() }).collect::<Vec<_>>().join("\t");
        assert!(go(DAY, 0, &format!("{HEADER}\n{other}")).unwrap_err().contains("another F"));
        assert!(go(DAY, 0, &format!("{HEADER}\n{good}")).is_ok());
    }
    #[test]
    fn comments_are_removed_exactly() {
        assert_eq!(code("a/b//c\nd/*e\nf*/g/"), "a/b\nd g/");
        assert_eq!((code("/*x"), code("//"), code("/**/")), (" ".into(), String::new(), " ".into()));
    }
}
