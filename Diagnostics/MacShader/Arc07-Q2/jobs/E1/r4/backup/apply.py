"""Backup only. Nothing here is needed for the running queue, see ../report.md.

python3 -B apply.py <M/work/host6> [--check]   a fresh copy of the r3 host (host5): stricter period text, cleanfb sealed
python3 -B apply.py <M/work/x5> [--check]      a fresh copy of x4: a sequence may contain frames without planar reflection
Inputs and every replacement are checked before the first write. --check writes nothing and takes any folder.
"""
from pathlib import Path
import difflib, hashlib, json, os, sys

HERE = Path(__file__).resolve().parent
M = HERE.parents[3]
SUB = 'graphics/src/apple/'
sha = lambda b: hashlib.sha256(b).hexdigest()

OLD_SUN = '''        // Catches renamed lines too. Zero is too common for the same rule.
        let sun = |l: &&str| l.match_indices(LIVE[0].1).any(|(i, _)| !l[..i].ends_with(|c: char| c.is_ascii_digit()));
        if !day.iter().any(sun) {
            if let Some(l) = mine.iter().find(|l| sun(*l)) { return Err(format!("not daylight: clear dusk sun in {l}")); }
        }
'''
NEW_SUN = '''        // Any name, any spacing. F spells its own numbers 0.24 and 0.0, only freezing adds the f.
        for (_, fixed) in LIVE {
            if day.iter().any(|l| literal(l, fixed)) { continue; }
            if let Some(l) = mine.iter().find(|l| literal(l, fixed)) {
                return Err(format!("not daylight: clear dusk {fixed} in {l}"));
            }
        }
'''
HOST = {
    'mac_period.rs': ('445025f45093427b5f2b9c6f14d6e051c77ec334ffb5b3ce539938b5578df79a', [
        ('#[derive(Debug, PartialEq)]\npub struct Evidence {', '''/// `number` as a whole literal, so not inside 10.24f.
fn literal(line: &str, number: &str) -> bool {
    let part = |c: char| c.is_ascii_alphanumeric() || c == '_' || c == '.';
    line.match_indices(number).any(|(i, _)| !line[..i].ends_with(part) && !line[i + number.len()..].starts_with(part))
}
#[derive(Debug, PartialEq)]
pub struct Evidence {'''),
        (OLD_SUN, NEW_SUN),
        ('"return a * 0.0f + 0.25f; // was g.sun.w, 0.24f"', '"return a * 0.0 + 0.25f; // was g.sun.w, 0.24f, 0.0f"'),
        ('''        // Renamed: the sun is still recognised, a plain zero is not.
        assert!(content(&format!("{DAY}float q = 0.24f;\\n"), 0, DAY, &dusk).unwrap_err().contains("clear dusk sun"));
        assert!(content(&format!("{DAY}float q = 0.0f;\\nfloat r = 10.24f;\\n"), 0, DAY, &dusk).is_ok());
''', '''        // Renamed, respaced or inline: the literal itself is recognised.
        for line in ["float q = 0.24f;", "float a  = 0.24f;", "float q = 0.0f;", "float b  =  0.0f;", "return f(0.0f, x);"] {
            let e = content(&format!("{DAY}{line}\\n"), 0, DAY, &dusk).unwrap_err();
            assert!(e.contains("not daylight: clear dusk 0."), "{e}");
        }
        assert!(content(&format!("{DAY}float q = 0.0;\\nfloat r = 10.24f + 10.0f + 0.24;\\n"), 0, DAY, &dusk).is_ok());
'''),
    ]),
    'review.rs': ('09c30c846cc7831a42f352c400d65858b8936edf00e34a5c38c9b86d39f5b937', [
        ('    let safe=super::pipeline::safe231();\n', '''    let safe=super::pipeline::safe231();
    // This host was built with the withdrawn B/r1 selector. Wc needs a reviewed host, see jobs/B/r3.
    assert!(!env::var("MAC_RULE").is_ok_and(|r|r=="cleanfb"),"MAC_RULE=cleanfb is sealed in this host");
'''),
    ]),
}
X5 = {
    'review.rs': ('c05a6a94e1cc11303853d8f5920a5e36e04057bcec76198007efefc11df2ada2', [
        ('assert!(s.planar_encoded && !s.streaming());', 'assert!(!s.streaming());'),
        ('                    assert!(s.planar_encoded);\n', '''                    // A route may show no sea. The tap of the planar texture would then be an old frame.
                    assert!(s.planar_encoded || sequence && !taps);
'''),
    ]),
}
TARGET = {'host6': (HOST, 'host6.patch'), 'x5': (X5, 'x5.patch')}


def build(root, spec):
    out, diff = {}, ''
    for name, (want, pairs) in spec.items():
        p = root / SUB / name
        raw = p.read_bytes()
        if p.resolve() != p or p.stat().st_nlink != 1: raise SystemExit(f'{p}: not a private regular file')
        if sha(raw) != want: raise SystemExit(f'{p}: sha256 {sha(raw)}, expected {want}')
        old = new = raw.decode()
        for a, b in pairs:
            if new.count(a) != 1: raise SystemExit(f'{name}: anchor found {new.count(a)} times:\n{a}')
            new = new.replace(a, b)
        out[name] = new
        diff += ''.join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), f'a/{SUB}{name}', f'b/{SUB}{name}'))
    return out, diff


def main():
    a = sys.argv[1:]
    check = a[1:] == ['--check']
    if not a or len(a) > 1 and not check: raise SystemExit(__doc__)
    root = Path(a[0]).resolve(strict=True)
    kind = 'x5' if (root / SUB / 'pilot231.metal').exists() else 'host6'
    if not check and root != (M / 'work').resolve() / kind: raise SystemExit(f'refusing {root}: only a fresh work/{kind}')
    out, diff = build(root, TARGET[kind][0])
    if (HERE / TARGET[kind][1]).read_text() != diff: raise SystemExit('result differs from the delivered patch')
    if not check:
        for name, text in out.items():
            p = root / SUB / name
            tmp = p.with_name(name + '.e1r4')
            with open(tmp, 'xb') as f: f.write(text.encode())
            os.chmod(tmp, p.stat().st_mode & 0o777)
            os.replace(tmp, p)
    print(json.dumps({'root': str(root), 'kind': kind, 'written': not check, 'output': {n: sha(t.encode()) for n, t in out.items()}}, indent=1))


if __name__ == '__main__': main()
