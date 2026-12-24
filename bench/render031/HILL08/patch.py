"""HILL08 · switchable relief proxy for the mobile-budget hardware relief AS.

apply(root) edits an independent copy of D/template (or D/lab: trace.rs is
identical) in place:

  graphics/src/apple/hill08.rs   new module (copied from this directory)
  graphics/src/apple/mod.rs      `mod hill08;`
  graphics/src/apple/trace.rs    env-gated call in add_terrain, building
                                 budget kept identical (shed), offline test

Runtime: SKYARC_HILL08=1 enables the proxy, absent/0 runs the original
mobile_relief unchanged. Tunables SKYARC_HILL08_TOL/_SLOPE/_CREST/_SHORE/
_BLOCK. SKYARC_HILL08_BLOCK=64 must reproduce mobile_relief bit for bit.
No MSL change (transform() is not provided on purpose).

Raises on anchor drift, on a second application, or if hill08.rs exists.
Nothing is written unless every check passes.
"""
from pathlib import Path
import hashlib
import sys

HERE = Path(__file__).resolve().parent
MARK = 'HILL08'

# (path, [(old, new, expected_count)])
EDITS = {
    'graphics/src/apple/mod.rs': [
        ('mod geometry;\nmod host;\n', 'mod geometry;\nmod hill08;\nmod host;\n', 1),
    ],
    'graphics/src/apple/trace.rs': [
        # 1. builder field
        ('    /// Number of building classes still accepted (finest dropped first).\n'
         '    open: usize,\n'
         '    cap: usize,\n'
         '}\n',
         '    /// Number of building classes still accepted (finest dropped first).\n'
         '    open: usize,\n'
         '    cap: usize,\n'
         '    /// HILL08: relief triangles the optional proxy removed. Counted in\n'
         '    /// every budget so building classes match the original relief.\n'
         '    shed: usize,\n'
         '}\n', 1),
        # 2. constructor
        ('            open: CLASSES,\n'
         '            cap: device_cap(d),\n'
         '        }\n',
         '            open: CLASSES,\n'
         '            cap: device_cap(d),\n'
         '            shed: 0,\n'
         '        }\n', 1),
        # 3. existing test literals
        ('        open: CLASSES,\n'
         '        cap: MOBILE_CAP,\n'
         '    };\n',
         '        open: CLASSES,\n'
         '        cap: MOBILE_CAP,\n'
         '        shed: 0,\n'
         '    };\n', 2),
        # 4. the actual mobile relief path (Nora sets SKYARC_MOBILE_BUDGET)
        ('            // Retain the actual surveyed heights, full detail on islands,\n'
         '            // and the western extension (indices after m.cut).\n'
         '            self.mobile_relief(crate::world::lighting::heights());\n'
         '            m.cut as usize\n',
         '            // Retain the actual surveyed heights, full detail on islands,\n'
         '            // and the western extension (indices after m.cut).\n'
         '            // HILL08: SKYARC_HILL08=1 swaps in the ridge-preserving proxy\n'
         '            // from the same heights; any failure keeps mobile_relief.\n'
         '            let heights = crate::world::lighting::heights();\n'
         '            match super::hill08::relief(heights) {\n'
         '                Some(proxy) => {\n'
         '                    self.shed += proxy.baseline - proxy.soup.len() / 3;\n'
         '                    self.terrain.extend(proxy.soup);\n'
         '                }\n'
         '                None => self.mobile_relief(heights),\n'
         '            }\n'
         '            m.cut as usize\n', 1),
        # 5. budget reserve
        ('            (self.terrain.len() + self.indices.len()) / 3\n'
         '        } else {\n',
         '            (self.terrain.len() + self.indices.len()) / 3 + self.shed\n'
         '        } else {\n', 1),
        # 6. mandatory budget check
        ('        if count + total > self.cap {\n',
         '        if count + self.shed + total > self.cap {\n', 1),
    ],
}

TEST = '''
/// HILL08 offline interface: CPU only, no Metal device or GPU. Proves the
/// BLOCK=64 identity against mobile_relief, builds the proxy configured by
/// SKYARC_HILL08_* (switch implied) and writes review data into the new
/// directory SKYARC_HILL08_OUT. Fails on any crack or T-junction.
#[cfg(all(test, target_os = "macos"))]
#[test]
#[ignore = "HILL08 offline CPU report; needs SKYARC_HILL08_OUT"]
fn hill08_offline() {
    use super::hill08::{build, report, Config};
    let out = std::path::PathBuf::from(std::env::var_os("SKYARC_HILL08_OUT").expect("SKYARC_HILL08_OUT"));
    std::fs::create_dir(&out).expect("SKYARC_HILL08_OUT must be a new directory");
    let h = crate::world::lighting::heights();
    let mut b = TraceBuilder {
        classes: Default::default(),
        terrain: vec![],
        indices: vec![],
        open: CLASSES,
        cap: MOBILE_CAP,
        shed: 0,
    };
    b.mobile_relief(h);
    let same = build(h, &Config { top: 0, ..Config::DEFAULT }).unwrap();
    assert_eq!(same.baseline * 3, b.terrain.len());
    assert!(
        same.soup.iter().flatten().map(|v| v.to_bits()).eq(b.terrain.iter().flatten().map(|v| v.to_bits())),
        "SKYARC_HILL08_BLOCK=64 must reproduce mobile_relief bit for bit"
    );
    let cfg = Config::tunables().unwrap();
    let proxy = build(h, &cfg).unwrap();
    assert_eq!(proxy.baseline * 3, b.terrain.len());
    assert!(proxy.max_dev <= cfg.tol);
    let (original, open) = report(&out, h, &cfg, &proxy, &b.terrain).unwrap();
    assert!((original - open).abs() <= 1e-3 * original.max(1.), "open edges {original} m -> {open} m");
}
'''


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def apply(root):
    root = Path(root)
    module = (HERE / 'hill08.rs').read_text()
    target = root / 'graphics/src/apple/hill08.rs'
    if target.exists():
        raise RuntimeError(f'{target} exists: HILL08 already applied or name taken')
    out = {}
    for rel, edits in EDITS.items():
        path = root / rel
        text = path.read_text()
        if MARK.lower() + ';' in text or MARK in text:
            raise RuntimeError(f'{rel} already mentions {MARK}: refusing to apply twice')
        before = sha(text)
        for old, new, count in edits:
            found = text.count(old)
            if found != count:
                raise RuntimeError(f'{rel}: anchor drift ({found} != {count}) at {old.splitlines()[0]!r}')
            text = text.replace(old, new)
        if rel.endswith('trace.rs'):
            if text.count('fn mobile_relief(') != 1 or text.count('super::hill08::relief(') != 1:
                raise RuntimeError('trace.rs: unexpected mobile_relief layout')
            text = text.rstrip('\n') + '\n' + TEST
        out[path] = (text, before)
    for path, (text, _) in out.items():
        path.write_text(text)
    target.write_text(module)
    return {str(p.relative_to(root)): b for p, (_, b) in out.items()}


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('usage: python3 -B patch.py <independent copy of D/template>')
    for rel, before in apply(sys.argv[1]).items():
        print(rel, 'sha256 before', before)
    print('HILL08 applied')
