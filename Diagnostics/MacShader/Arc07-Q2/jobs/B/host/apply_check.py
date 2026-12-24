"""Negative checks of apply.py on small trees under tmp/. For the main thread.
Text files only: no compiler, no device, and M/work is only read."""
from pathlib import Path
import os, shutil, subprocess, sys
sys.dont_write_bytecode = True
import apply as A
T = A.HERE / 'tmp/apply'


def host3():
    """The eleven pinned files, from host3 itself or from host2 and E1's own edits."""
    real = A.M / 'work/host3'
    if real.is_dir(): return {n: (real / A.SUB / n).read_bytes() for n in A.INPUT}
    import runpy
    e = runpy.run_path(str(A.M / 'jobs/E1/r2/apply.py'))
    h2 = {n: (A.M / 'work/host2' / A.SUB / n).read_bytes() for n in e['INPUT']}
    h2 |= {n: e['edit'](n, h2[n].decode(), p).encode() for n, p in e['EDITS'].items()}
    return h2 | {n: (A.M / 'jobs/E1/r2/src' / n).read_bytes() for n in e['NEW']}


FILES = host3()


def tree(name):
    r = T / name; shutil.rmtree(r, ignore_errors=True)
    for n, b in FILES.items():
        p = r / A.SUB / n; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b)
    (r / 'Cargo.toml').write_text('[workspace]\n')
    return r


def refused(what, f, r=None):
    before = {p: p.read_bytes() for p in r.rglob('*') if p.is_file()} if r else {}
    try: f()
    except SystemExit as e: print(f'refused {what}: {str(e).splitlines()[0][:110]}')
    else: sys.exit(f'NOT REFUSED: {what}')
    assert all(p.read_bytes() == b for p, b in before.items()), f'{what}: wrote before refusing'


T.mkdir(parents=True, exist_ok=True)
base, good = tree('base'), tree('good')
assert not A.install(good, base, True)['written'] and all((good / A.SUB / n).read_bytes() == FILES[n] for n in FILES)
rep = A.install(good, base)
for n in FILES:
    want = (A.HERE / 'src' / n).read_bytes() if n in A.OUTPUT else FILES[n]
    assert (good / A.SUB / n).read_bytes() == want, n
assert (good / A.SUB / 'mac_b_route.rs').read_bytes() == (A.M / 'jobs/B/r2/route.rs').read_bytes()
assert rep['patch_sha256'] == A.sha((A.HERE / 'host4.patch').read_bytes())
refused('a second apply', lambda: A.install(good, base), good)
refused('host3 as its own copy', lambda: A.install(base, base), base)
for n in A.INPUT:
    r = tree('bad'); p = r / A.SUB / n; p.write_bytes(p.read_bytes() + b'\n')
    refused(f'edited {n}', lambda: A.install(r, base), r)
r = tree('bad'); (r / 'Cargo.toml').write_text('[workspace] \n'); refused('an unpinned edit', lambda: A.install(r, base), r)
r = tree('bad'); (r / 'extra.rs').write_text('\n'); refused('an extra file', lambda: A.install(r, base), r)
r = tree('bad'); (r / 'Cargo.toml').unlink(); refused('a missing file', lambda: A.install(r, base), r)
r = tree('bad'); p = r / A.SUB / 'mac_clean.rs'; p.unlink(); os.link(base / A.SUB / 'mac_clean.rs', p); refused('a hard link', lambda: A.install(r, base), r)
r = tree('bad'); p = r / A.SUB / 'mac_clean.rs'; p.unlink(); p.symlink_to(base / A.SUB / 'mac_clean.rs'); refused('a symbolic link', lambda: A.install(r, base), r)
link = T / 'link'; link.unlink(missing_ok=True); link.symlink_to(tree('bad')); refused('a linked directory', lambda: A.install(link, base))
for n in ('host', 'host2', 'host3', 'host5'):  # refused by path, before anything is opened
    q = subprocess.run([sys.executable, '-B', str(A.HERE / 'apply.py'), str(A.M / 'work' / n), '--check'], capture_output=True, text=True)
    assert q.returncode and 'refusing' in q.stderr, n
print('apply PASS')
