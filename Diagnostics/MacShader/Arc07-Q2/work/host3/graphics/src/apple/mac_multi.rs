//! Mac offline test host only. Up to three exclusive facade libraries per frame,
//! chosen from the material mask of the bytes that were uploaded. Std only, no
//! Metal, so `rustc --test mac_multi.rs` runs every case here without a GPU.
//! There is no page, place, camera, time or frame input.

pub const MAX: usize = 3;
pub const ENTRY: &str = "facade_fs";
/// Settings of the single-alternative path. Mixing both would be ambiguous.
pub const SINGLE: [&str; 7] = ["MAC_SOURCE", "MAC_DIGEST", "MAC_ENTRY", "MAC_FUNC",
    "MAC_RULE", "MAC_ALLOW", "MAC_ANY"];

#[derive(Clone, Debug, PartialEq)]
pub struct Rule {
    pub name: &'static str,
    pub allow: u128,
    pub any: u128,
    pub sha: &'static str,
    pub path: String,
    /// Index into `Plan::libraries`. Rows with one digest share one library.
    pub library: usize,
}
impl Rule {
    pub fn fits(&self, mask: u128) -> bool {
        mask != 0 && mask & !self.allow == 0 && (self.any == 0 || mask & self.any != 0)
    }
}

/// Slot 0 is F. `uniform` is false for a mixed or unreadable triangle.
pub fn pick(rules: &[Rule], mask: u128, uniform: bool) -> (u8, &'static str) {
    if mask == 0 { return (0, "invalid"); }
    if !uniform { return (0, "mixed"); }
    let mut hits = (1u8..).zip(rules).filter(|(_, r)| r.fits(mask)).map(|(i, _)| i);
    match (hits.next(), hits.next()) {
        (None, _) => (0, "uncovered"),
        (Some(slot), None) => (slot, "slot"),
        _ => (0, "overlap"),
    }
}

/// Exact: if any mask fits both rows, the common allowed set fits both too.
pub fn overlaps(rules: &[Rule]) -> Vec<(&'static str, &'static str)> {
    let mut out = vec![];
    for (i, a) in rules.iter().enumerate() {
        for b in &rules[i + 1..] {
            let common = a.allow & b.allow;
            if a.fits(common) && b.fits(common) { out.push((a.name, b.name)); }
        }
    }
    out
}

fn hex(s: &str) -> Result<u128, String> {
    // from_str_radix alone would also accept a leading plus sign.
    if s.is_empty() || s.len() > 32 || !s.bytes().all(|b| b.is_ascii_hexdigit()) {
        return Err(format!("bad mask {s:?}"));
    }
    u128::from_str_radix(s, 16).map_err(|e| e.to_string())
}

pub fn parse(text: &str) -> Result<Vec<Rule>, String> {
    let body = text.strip_suffix('\n').unwrap_or(text);
    let mut out: Vec<Rule> = vec![];
    for (n, line) in body.split('\n').enumerate() {
        let fail = |why: &str| Err(format!("line {}: {why}", n + 1));
        if n == MAX { return fail("more than 3 rows"); }
        let c: Vec<&str> = line.split('\t').collect();
        let [name, allow, any, sha, entry, path] = c[..] else { return fail("expected 6 tab-separated columns") };
        if name.is_empty() || name.len() > 32 || matches!(name, "f" | "single")
            || !name.bytes().all(|b| matches!(b, b'a'..=b'z' | b'0'..=b'9' | b'_' | b'-')) {
            return fail("bad name");
        }
        let (allow, any) = (hex(allow)?, hex(any)?);
        if allow == 0 { return fail("empty allow mask"); }
        if any & !allow != 0 { return fail("any is not a subset of allow"); }
        if sha.len() != 64 || !sha.bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f')) {
            return fail("bad sha256");
        }
        if entry != ENTRY { return fail("entry must be facade_fs"); }
        if !path.starts_with('/') || path.trim() != path || path.contains('\r') { return fail("bad path"); }
        if out.iter().any(|r| r.name == name) { return fail("duplicate name"); }
        if out.iter().any(|r| (r.allow, r.any) == (allow, any)) { return fail("duplicate masks"); }
        out.push(Rule { name: Box::leak(name.into()), allow, any, sha: Box::leak(sha.into()),
            path: path.into(), library: 0 });
    }
    Ok(out)
}

#[derive(Debug)]
pub struct Plan {
    pub text: &'static str,
    /// SHA-256 of the exact plan bytes. It covers every library digest.
    pub digest: &'static str,
    pub rules: Vec<Rule>,
    pub libraries: Vec<String>,
}
/// Reads every file once, so the bytes that are hashed are the bytes compiled.
pub fn open(path: &str, sha256: fn(&[u8]) -> String) -> Result<Plan, String> {
    let read = |p: &str| -> Result<Vec<u8>, String> {
        if !p.starts_with('/') { return Err(format!("{p}: not absolute")); }
        if !std::fs::metadata(p).map_err(|e| format!("{p}: {e}"))?.is_file() {
            return Err(format!("{p}: not a file"));
        }
        std::fs::read(p).map_err(|e| format!("{p}: {e}"))
    };
    let raw = read(path)?;
    let digest = sha256(&raw);
    let text = String::from_utf8(raw).map_err(|e| e.to_string())?;
    let mut rules = parse(&text)?;
    let mut seen: Vec<&'static str> = vec![];
    let mut libraries = vec![];
    for r in &mut rules {
        // Checked for every row, even if another row already loaded the digest.
        let raw = read(&r.path)?;
        let actual = sha256(&raw);
        if actual != r.sha { return Err(format!("{}: sha256 is {actual}, not {}", r.name, r.sha)); }
        let source = String::from_utf8(raw).map_err(|e| e.to_string())?;
        if !source.contains("facade_fs(") { return Err(format!("{}: no facade_fs", r.name)); }
        if source.contains("function_constant") { return Err(format!("{}: function constants are not allowed", r.name)); }
        r.library = seen.iter().position(|s| *s == r.sha).unwrap_or_else(|| {
            seen.push(r.sha);
            libraries.push(source);
            seen.len() - 1
        });
    }
    Ok(Plan { text: Box::leak(text.into()), digest: Box::leak(digest.into()), rules, libraries })
}

/// One facade page of one measured frame, in draw order.
#[derive(Clone, Copy, Debug)]
pub struct Row {
    pub page: usize,
    pub slot: u8,
    pub name: &'static str,
    /// Empty for F. The caller knows the digest of its frozen F library.
    pub digest: &'static str,
    pub reason: &'static str,
    pub mask: u128,
    pub uniform: bool,
    pub draws: usize,
    pub indices: u64,
    pub bind_switch: bool,
    pub draw_switch: bool,
    pub clean: &'static str,
    pub clean_ns: u64,
    /// False only for a page without draws under MAC_DEFER=1.
    pub bound: bool,
}

#[cfg(test)]
mod tests {
    use super::*;
    const SHA: &str = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
    /// Masks of the 22 uploaded pages in runs/prep01, 2026-12-22. Test data only.
    const PAGES: [u128; 22] = [0x1fdc300000001, 0x1001c02306000001, 0xc00200000001, 0x24005e84304000001,
        0x1001002300000001, 0x9001c82303000001, 0x1402300000001, 0x1402300000001, 0x1402300000001,
        0xc0005fea307000001, 0x1c02303000001, 0x1992300000001, 0x1092300000001, 0x1092300000001,
        0x1092300000001, 0x1092300000001, 0x1092300000001, 0x82001c92302000001, 0x11011ffebc1814041,
        0x1001fb2300000001, 0x1000402304000001, 0xa05c00306000001];
    const TOWN: u128 = 0x1092300000001;
    fn row(name: &str, allow: u128, any: u128) -> String { format!("{name}\t{allow:x}\t{any:x}\t{SHA}\tfacade_fs\t/x/{name}.metal") }
    fn rules(rows: &[(&str, u128, u128)]) -> Vec<Rule> {
        parse(&rows.iter().map(|r| row(r.0, r.1, r.2)).collect::<Vec<_>>().join("\n")).unwrap()
    }

    #[test]
    fn exact_masks_only() {
        let r = rules(&[("a", 0b0110, 0), ("b", 0b11000, 0b10000)]);
        assert_eq!(pick(&r, 0b0010, true), (1, "slot"));
        assert_eq!(pick(&r, 0b0110, true), (1, "slot"));
        assert_eq!(pick(&r, 0b10000, true), (2, "slot"));
        assert_eq!(pick(&r, 0b11000, true), (2, "slot"));
        assert_eq!(pick(&r, 0b01000, true), (0, "uncovered")); // misses `any`
        assert_eq!(pick(&r, 0b0111, true), (0, "uncovered"));  // one foreign bit
        assert_eq!(pick(&r, 0b10010, true), (0, "uncovered")); // needs both sets
        assert_eq!(pick(&r, 0b0010 | 1 << 127, true), (0, "uncovered"));
        assert_eq!(pick(&r, 0, true), (0, "invalid"));
        assert_eq!(pick(&r, 0, false), (0, "invalid"));
        assert_eq!(pick(&r, 0b0010, false), (0, "mixed"));
        assert_eq!(pick(&[], 1, true), (0, "uncovered"));
    }
    #[test]
    fn any_overlap_is_f() {
        let r = rules(&[("a", 7, 0), ("b", 3, 0), ("c", 1, 0)]);
        for m in 1..8 {
            assert_eq!(pick(&r, m, true), if m > 3 { (1, "slot") } else { (0, "overlap") });
        }
        assert_eq!(overlaps(&r), [("a", "b"), ("a", "c"), ("b", "c")]);
    }
    #[test]
    fn static_overlap_is_exact() {
        for (a, x) in (1u128..8).flat_map(|a| (0..8).map(move |x| (a, x))).filter(|(a, x)| x & !a == 0) {
            for (b, y) in (1u128..8).flat_map(|b| (0..8).map(move |y| (b, y))).filter(|(b, y)| y & !b == 0) {
                if (a, x) == (b, y) { continue; }
                let r = rules(&[("a", a, x), ("b", b, y)]);
                let brute = (1..8).any(|m| pick(&r, m, true).1 == "overlap");
                assert_eq!(!overlaps(&r).is_empty(), brute, "{a} {x} {b} {y}");
            }
        }
    }
    #[test]
    fn nested_ranges_on_uploaded_pages() {
        let all = PAGES.iter().enumerate().filter(|(i, _)| *i != 18).fold(0, |a, (_, m)| a | m);
        assert_eq!(all & (1 << 31), 0);
        let r = rules(&[("town", TOWN, 0), ("rest", all, all & !TOWN)]);
        assert!(overlaps(&r).is_empty());
        for (i, &m) in PAGES.iter().enumerate() {
            let want = match i + 1 { 13..=17 => 1, 19 => 0, _ => 2 };
            assert_eq!(pick(&r, m, true).0, want, "page {}", i + 1);
        }
        // Without `any` the narrow set also fits the wide row and must be F.
        let r = rules(&[("town", TOWN, 0), ("rest", all, 0)]);
        assert_eq!(pick(&r, TOWN, true), (0, "overlap"));
        // One edited vertex to an unlisted material drops the page to F.
        assert_eq!(pick(&r, TOWN | 1 << 31, true), (0, "uncovered"));
    }
    #[test]
    fn strict_text() {
        let good = row("a", 3, 1);
        assert_eq!(parse(&good).unwrap(), parse(&format!("{good}\n")).unwrap());
        let three = [row("a", 1, 0), row("b", 2, 0), row("c", 4, 0)].join("\n");
        assert_eq!(parse(&three).unwrap().len(), 3);
        for bad in [String::new(), "\n".into(), format!("{good}\n\n"), format!("\n{good}"), format!("# x\n{good}"),
            format!("{good}\r\n"), format!("{good}\t"), good.replace('\t', " "), format!("{three}\n{}", row("d", 8, 0)),
            format!("{good}\n{}", row("a", 4, 0)), format!("{good}\n{}", row("b", 3, 1)),
            row("", 3, 0), row("A", 3, 0), row("f", 3, 0), row("single", 3, 0), row("a,b", 3, 0), row(&"a".repeat(33), 3, 0),
            row("a", 0, 0), row("a", 3, 4),
            good.replace("\t3\t", "\t+3\t"), good.replace("\t3\t", "\t0x3\t"), good.replace("\t3\t", "\t\t"),
            good.replace("\t3\t", "\t 3\t"), good.replace("\t3\t", &format!("\t{}\t", "0".repeat(33))),
            good.replace("aaaa", "AAAA"), good.replacen('a', "", 2), good.replace("facade_fs", "n01_facade_fs"),
            good.replace("facade_fs", "facade_clip_fs"), good.replace("/x/", "x/"), format!("{good} ")] {
            assert!(parse(&bad).is_err(), "{bad:?}");
        }
        assert_eq!(parse(&row("a", u128::MAX, 0)).unwrap()[0].allow, u128::MAX);
    }
    #[test]
    fn files_are_verified_and_shared() {
        // A stand-in digest. The host passes its real SHA-256.
        fn sum(b: &[u8]) -> String {
            format!("{:064x}", b.iter().fold(7u128, |h, &x| (h ^ u128::from(x)).wrapping_mul(0x100000001b3)))
        }
        let dir = std::env::temp_dir().join(format!("mac_multi_{}", std::process::id()));
        std::fs::create_dir(&dir).unwrap();
        let put = |n: &str, s: &str| { let p = dir.join(n); std::fs::write(&p, s).unwrap(); p.to_str().unwrap().to_owned() };
        let line = |n: &str, allow: u32, body: &str, p: &str| format!("{n}\t{allow:x}\t0\t{}\tfacade_fs\t{p}\n", sum(body.as_bytes()));
        let (one, two) = ("fragment X facade_fs(1)", "fragment X facade_fs(2)");
        let (p1, p2) = (put("1.metal", one), put("2.metal", two));
        let text = line("a", 1, one, &p1) + &line("b", 2, two, &p2) + &line("c", 4, one, &p1);
        let plan = open(&put("ok.tsv", &text), sum).unwrap();
        assert_eq!((plan.libraries.len(), plan.text, plan.digest), (2, &*text, &*sum(text.as_bytes())));
        assert_eq!(plan.rules.iter().map(|r| r.library).collect::<Vec<_>>(), [0, 1, 0]);
        let refuse = |text: String, why: &str| {
            let e = open(&put("bad.tsv", &text), sum).unwrap_err();
            assert!(e.contains(why), "{e}");
        };
        refuse(line("a", 1, two, &p1), "sha256 is");
        // The same digest does not excuse a wrong second file.
        refuse(line("a", 1, one, &p1) + &line("b", 2, one, &p2), "b: sha256 is");
        refuse(line("a", 1, one, dir.to_str().unwrap()), "not a file");
        refuse(line("a", 1, one, "/no/such/file"), "/no/such/file");
        let fc = "bool k [[function_constant(231)]]; fragment X facade_fs(";
        refuse(line("a", 1, fc, &put("fc.metal", fc)), "function constants");
        refuse(line("a", 1, "x", &put("none.metal", "x")), "no facade_fs");
        assert!(open("relative.tsv", sum).unwrap_err().contains("not absolute"));
        std::fs::remove_dir_all(dir).unwrap();
    }
}
