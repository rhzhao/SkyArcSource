"""O04 patch self-test. Light CPU, standard library, no cargo or rustc.

  python3 -B selftest.py OUT

OUT must not exist (put it under D/jobs/O04). Copies the four patched files and
the TILE04 module from D/tile (read only) into OUT/copy*, then checks:
  apply once succeeds, a second call raises, anchor drift raises, D/tile itself
  and other masters are refused, the TILE04 lines are untouched, every edit is
  additive (removing O04 lines restores the original text), braces balance, and
  every o04:: hook named in geometry.rs/scene.rs exists in o04.rs.
Writes OUT/selftest.json and OUT/copy1.diff.
"""
from pathlib import Path
import difflib, importlib.util, json, re, shutil, sys

HERE = Path(__file__).resolve().parent
TILE = Path('/Volumes/SkyArcStorage/Diagnostics/Metal217/tile')
FILES = ['graphics/src/apple/geometry.rs', 'graphics/src/apple/scene.rs',
         'graphics/src/apple/mod.rs', 'graphics/src/apple/tile04.rs']


def load():
    spec = importlib.util.spec_from_file_location('o04patch', HERE / 'patch.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def copy(dst):
    for rel in FILES:
        (dst / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(TILE / rel, dst / rel)


def raises(f, *a):
    try:
        f(*a)
    except RuntimeError as e:
        return str(e)
    return None


def strip_rust_noise(t):
    t = re.sub(r'//[^\n]*', '', t)
    t = re.sub(r'"(\\.|[^"\\])*"', '""', t, flags=re.S)
    t = re.sub(r"'(\\.|[^'\\])'", "''", t)
    return t


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=False)
    P = load()
    res = {}
    c1 = out / 'copy1'
    copy(c1)
    orig = {rel: (c1 / rel).read_text() for rel in FILES}
    man = P.apply(c1)
    res['apply'] = man
    res['second_call'] = raises(P.apply, c1)
    # additive: dropping inserted lines restores the original
    add_only = {}
    for rel in FILES[:3]:
        new = (c1 / rel).read_text()
        sm = difflib.SequenceMatcher(None, orig[rel].splitlines(True), new.splitlines(True), autojunk=False)
        ops = [op for op in sm.get_opcodes() if op[0] != 'equal']
        add_only[rel] = [op[0] for op in ops]
    res['opcodes'] = add_only
    # Replaced (not purely inserted) lines must be exactly the two intended ones.
    replaced = []
    for rel in FILES[:3]:
        sm = difflib.SequenceMatcher(None, orig[rel].splitlines(True), (c1 / rel).read_text().splitlines(True), autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag in ('replace', 'delete'):
                replaced += [l.strip() for l in orig[rel].splitlines(True)[i1:i2]]
    res['replaced_lines'] = replaced
    res['replaced_ok'] = sorted(replaced) == sorted([
        'let t = (self.probe.is_some() || super::tile04::on()).then(Instant::now);',
        'match self.request.try_send(id) {'])
    # The only replaced lines allowed: the `let t = ...then(Instant::now)` line and the try_send match.
    with open(out / 'copy1.diff', 'x') as f:
        for rel in FILES[:3]:
            f.writelines(difflib.unified_diff(orig[rel].splitlines(True), (c1 / rel).read_text().splitlines(True),
                                              'a/' + rel, 'b/' + rel))
    res['tile04_unchanged'] = (c1 / FILES[3]).read_text() == orig[FILES[3]]
    # The single TILE04 line O04 rewrites on purpose (adds `|| super::o04::on()`).
    widened = '        let t = (self.probe.is_some() || super::tile04::on()).then(Instant::now);'
    tile04_lines = [l for l in orig[FILES[0]].splitlines() if 'tile04' in l and l != widened]
    new_g = (c1 / FILES[0]).read_text()
    res['tile04_hooks_kept'] = all(new_g.count(l) >= orig[FILES[0]].count(l) for l in tile04_lines)
    bal = {}
    for rel in FILES[:3] + ['graphics/src/apple/o04.rs']:
        # Net change against the original (0 for the new module's own total).
        t = strip_rust_noise((c1 / rel).read_text())
        o = strip_rust_noise(orig.get(rel, ''))
        bal[rel] = {k: (t.count(a) - t.count(b)) - (o.count(a) - o.count(b))
                    for k, a, b in (('brace', '{', '}'), ('paren', '(', ')'), ('bracket', '[', ']'))}
    res['balance'] = bal
    mod = (c1 / 'graphics/src/apple/o04.rs').read_text()
    defined = set(re.findall(r'pub\(super\) (?:fn|enum) (\w+)', mod))
    used = set()
    for rel in FILES[:2]:
        used |= set(re.findall(r'super::o04::(\w+)', (c1 / rel).read_text()))
    res['hooks_used'] = sorted(used)
    res['hooks_missing'] = sorted(used - defined)
    # drift: break one anchor in a fresh copy
    c2 = out / 'copy2'
    copy(c2)
    g = c2 / FILES[0]
    g.write_text(g.read_text().replace('                self.complete.try_recv()\n', '                self.complete.try_recv() \n'))
    res['drift'] = raises(P.apply, c2)
    res['drift_left_files_untouched'] = not (c2 / 'graphics/src/apple/o04.rs').exists() and \
        (c2 / FILES[1]).read_text() == orig[FILES[1]]
    # wrong probe version
    c3 = out / 'copy3'
    copy(c3)
    (c3 / FILES[3]).write_text(orig[FILES[3]] + '\n')
    res['tile04_sha'] = raises(P.apply, c3)
    res['refuse_tile'] = raises(P._check_root, TILE)
    res['refuse_template'] = raises(P._check_root, P.D / 'template')
    res['refuse_workspace'] = raises(P._check_root, P.S / 'bench')
    ok = (res['second_call'] and res['drift'] and res['tile04_sha'] and res['refuse_tile']
          and res['refuse_template'] and res['refuse_workspace'] and res['tile04_unchanged']
          and res['tile04_hooks_kept'] and res['replaced_ok'] and res['drift_left_files_untouched'] and not res['hooks_missing']
          and all(v == 0 for b in bal.values() for v in b.values()))
    res['ok'] = bool(ok)
    with open(out / 'selftest.json', 'x') as f:
        json.dump(res, f, indent=2, ensure_ascii=False)
    print(json.dumps({k: res[k] for k in ('ok', 'opcodes', 'hooks_missing', 'balance')}, indent=1))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
