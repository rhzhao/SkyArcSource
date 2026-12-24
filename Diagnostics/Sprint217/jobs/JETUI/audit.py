"""JETUI source audit. No build, shader processing, screenshots, or GPU."""
from pathlib import Path
from hashlib import sha256
import difflib, re, subprocess

out = Path(__file__).resolve().parent
frozen = out.parents[1] / 'frozen'
storage = Path('/Volumes/SkyArcStorage')
project = storage / 'Workspace/SkyArcEngine'
rf = storage / 'Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustfmt'
print(subprocess.check_output([rf, '--version'], text=True).strip())
pairs = {}
patch, sums = [], []
for row in (out / 'before.sha256').read_text().splitlines():
    digest, rel = row.split()
    old, new = (base / rel for base in (frozen, project))
    assert sha256(old.read_bytes()).hexdigest() == digest, rel
    code = new.read_text()
    pairs[new.stem] = (old.read_text(), code)
    patch.extend(difflib.unified_diff(old.read_text().splitlines(True), code.splitlines(True),
                                       fromfile='a/'+rel, tofile='b/'+rel))
    sums.append(sha256(new.read_bytes()).hexdigest()+'  '+rel+'\n')
    with (out / (new.stem+'.format.preview')).open('w') as target:
        subprocess.run([rf, '--edition', '2021', '--config', 'skip_children=true',
                        '--emit', 'stdout', str(new)], stdout=target, check=True)
    print('SHA matched before, syntax parsed after:', rel)
(out / 'JETUI.patch').write_text(''.join(patch))
(out / 'after.sha256').write_text(''.join(sums))

orig, main = pairs['main']
oldtests = orig[orig.index('    #[test]\n    fn quad_keys_do_not_select'):]
assert main.endswith(oldtests)
print('Original Dev binary tests unmodified:', oldtests.count('#[test]'))
print('Additional tests present, NOT executed:', main.count('#[test]')-orig.count('#[test]'))
assert 'Build 217' in main and 'Build 165' not in main and 'Dev 214' not in main
assert 'version = "0.10.30"' in (project / 'graphics/Cargo.toml').read_text()
assert 'F1 | Backquote' in main and 'KeyJ => Event::ToggleBoost' in main
assert 'd.destination = None;' in main[main.index('fn reload('):main.index('fn replay(')]
assert 'flags("--drone")' in main and 'flags("--arc49")' in main
assert 'self.s.reload(next);' in main
print('Dev 0.10.30 Build 217, selectors, previous boost key, destination invalidation present')

before, capture = pairs['capture']
def rows(src):
    src = src.replace('(if cfg!(feature="arc49") {"299-arc49"} else {"299-arc07"},', '(airframe,')
    src = src.replace('(airframe,', '("299-$jet",')
    return re.findall(r'^\s*(\("\d{3}-[^"]+",[^\n]+\),)$', src, re.M)
assert rows(before) == rows(capture)
ids = [row[2:5] for row in rows(capture)]
assert '299' in ids and len(ids) == len(set(ids))
assert 'if arc49 { "299-arc49" } else { "299-arc07" }' in capture
print('All numbered shot tuples identical (299 selected at runtime), IDs:', len(ids))
print('Ordered IDs:', ','.join(ids))
for src in [main, capture]:
    assert 'Session::new(' not in src and 'Session::with_profile(' not in src
    assert 'Session::for_jet(' in src
session = (project / 'graphics/src/session.rs').read_text()
assert 'pub fn for_jet(demo: usize, live: bool, mode: Profile, arc49: bool)' in session
assert 'pub fn is_arc49(&self)' in session and 'pub arc49: bool' in session
print('All jet constructors in main and capture use for_jet. Session surface present')

hud = pairs['hud'][1]
labels = re.findall('"([^"\n]+F1 OR '+chr(96)+'[^"\n]+)"', hud)
assert len(labels) == 4
font = (project / 'graphics/assets/flight.a8').read_bytes()
assert len(font) == 512*288
for char in set(''.join(labels).replace(' ', '')):
    row, col = divmod(ord(char)-32,16)
    start = row*48*512+col*32
    assert any(max(font[start+512*i:start+512*i+32]) for i in range(48)), char
def edge(label, x, size):
    return x + ((len(label)-1)*.61 + .91 - .14) * size
for label in labels:
    if label.startswith('WASD'):
        assert edge(label,36,14) < 22+650
        print('Q4 maximum text right edge', round(edge(label,36,14),1), '< 672')
    else:
        assert edge(label,33,14) < 22+295
        assert edge('SKYARC  /  '+label,48,18) < 720-170-13-14*.14
        print('Jet cockpit / exterior right edges', round(edge(label,33,14),1), '/',
              round(edge('SKYARC  /  '+label,48,18),1), '< 317 / 535')
print('PASS static checks only. Compilation, Rust tests, graphics and performance unverified.')
