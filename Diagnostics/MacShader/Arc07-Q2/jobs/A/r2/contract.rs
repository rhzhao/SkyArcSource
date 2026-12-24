//! A r2 admission test. Runs the host's own mac_multi.rs and capability_mac (cut
//! out of geometry.rs by run.sh), not a copy, on the r2 slot tables.
//!   contract <materials.bin> <slots dir>
#[allow(dead_code)]
#[path = "/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2/work/host2/graphics/src/apple/mac_multi.rs"]
mod mac_multi;
include!("tmp/capability.rs");
use mac_multi::{overlaps, parse, pick, Rule};

fn bytes(keys: &[u8], wide: bool) -> (Vec<u8>, Vec<u8>) {
    let mut v = vec![0u8; keys.len() * 72];
    for (i, &k) in keys.iter().enumerate() { for c in 0..3 { v[(i * 3 + c) * 24 + 15] = k } }
    let n = keys.len() as u32 * 3;
    let i = if wide { (0..n).flat_map(u32::to_le_bytes).collect() } else { (0..n).flat_map(|x| (x as u16).to_le_bytes()).collect() };
    (v, i)
}
fn route(r: &[Rule], v: &[u8], i: &[u8], width: usize) -> &'static str {
    let (mask, same, _, _) = capability_mac(v, i, width);
    match pick(r, mask, same) { (0, _) => "f", (n, _) => r[n as usize - 1].name }
}
fn keys_of(m: u128) -> Vec<u8> { (0..128).filter(|k| m >> k & 1 == 1).collect() }

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let raw = std::fs::read(&a[1]).unwrap();
    let mut pages = vec![]; let mut at = 0;
    while at < raw.len() {
        let n = u32::from_le_bytes(raw[at..at + 4].try_into().unwrap()) as usize;
        pages.push(raw[at + 4..at + 4 + n].to_vec()); at += 4 + n;
    }
    assert_eq!(pages.len(), 22);
    let mut tables = 0; let mut refused = 0;
    let mut files: Vec<_> = std::fs::read_dir(&a[2]).unwrap().map(|e| e.unwrap().path()).filter(|p| p.extension().is_some_and(|x| x == "tsv")).collect();
    files.sort();
    for f in &files {
        let rules = parse(&std::fs::read_to_string(f).unwrap()).unwrap();
        assert!(overlaps(&rules).is_empty(), "{f:?}"); tables += 1;
        let tag = f.file_stem().unwrap().to_str().unwrap().split_once('-').unwrap().1;
        // page positions only check the result; the rule never sees them
        let got: Vec<&str> = pages.iter().map(|m| { let (v, i) = bytes(m, true); route(&rules, &v, &i, 4) }).collect();
        let count = |n: &str| got.iter().filter(|x| **x == n).count();
        match tag.split('-').next().unwrap() {
            "hog" => assert_eq!((count("h"), count("o"), count("g"), count("f")), (5, 1, 3, 13), "{f:?}"),
            "h" => assert_eq!((count("h"), count("f")), (5, 17)),
            "o" => assert_eq!((count("o"), count("f")), (1, 21)),
            "g" => assert_eq!((count("g"), count("f")), (3, 19)),
            "w" => assert_eq!((count("w"), count("f"), got[18]), (21, 1, "f")),
            "p" => assert_eq!(count("p"), 22),
            x => panic!("untested table {x}"),
        }
        for r in &rules {
            let set = keys_of(r.allow); let (v, i) = bytes(&set, true);
            assert_eq!(route(&rules, &v, &i, 4), r.name);                                   // whole set accepted, both index widths
            let (v2, i2) = bytes(&set, false); assert_eq!(route(&rules, &v2, &i2, 2), r.name);
            for bad in (0..=255u8).filter(|k| *k > 127 || r.allow >> k & 1 == 0) {           // one foreign key among good ones
                let mut m = set.clone(); m.push(bad); let (v, i) = bytes(&m, true);
                assert_eq!(route(&rules, &v, &i, 4), "f", "{} {bad}", r.name); refused += 1;
            }
            for k in keys_of(r.any) {                                                       // the marker key is really required
                let m: Vec<u8> = set.iter().copied().filter(|x| *x != k).collect(); let (v, i) = bytes(&m, true);
                assert_eq!(route(&rules, &v, &i, 4), "f"); refused += 1;
            }
            let mut mix = v.clone(); mix[15] = set[set.len() - 1];                          // allowed keys, unequal corners
            assert_eq!(route(&rules, &mix, &i, 4), "f"); refused += 1;
            let mut stray = v.clone(); stray.extend([0u8; 24]); let n = stray.len(); stray[n - 9] = 200; // foreign vertex no index uses
            assert_eq!(route(&rules, &stray, &i, 4), "f"); refused += 1;
            let mut far = i.clone(); far[..4].copy_from_slice(&u32::MAX.to_le_bytes());
            assert_eq!(route(&rules, &v, &far, 4), "f");
            for (v, i, w) in [(&v[..23], &i[..], 4), (&v[..], &i[..8], 4), (&v[..], &i[..], 3), (&[][..], &i[..], 4), (&v[..], &[][..], 4)] { assert_eq!(route(&rules, v, i, w), "f"); refused += 1; }
            refused += 1;
        }
        if tag == "hog" {                                                                  // two classes on one page
            for (x, y) in [(0, 1), (0, 2), (1, 2)] {
                let (v, i) = bytes(&keys_of(rules[x].allow | rules[y].allow), true); assert_eq!(route(&rules, &v, &i, 4), "f"); refused += 1;
            }
        }
        if tag == "w" {                                                                    // why no31 is not enough
            let m: Vec<u8> = pages[18].iter().copied().filter(|k| *k != 31).collect(); let (v, i) = bytes(&m, true);
            assert!(!m.contains(&31)); assert_eq!(route(&rules, &v, &i, 4), "f"); refused += 1;
        }
    }
    println!("{tables} slot tables, 22 pages: h 5, o 1, g 3, f 13; wide 21 and 1; {refused} illegal inputs all fall back to F");
}
