"""B/host: the r2 page selector for one fresh copy of work/host3, as work/host4.

python3 -B apply.py <M/work/host4>          patch it, print digests as JSON
python3 -B apply.py <M/work/host4> --check  same checks, write nothing
Two files change: mac_clean.rs and mac_b_route.rs. Every other file must equal
host3 byte for byte. All checks run before the first write. No compiler.
"""
from pathlib import Path
import difflib, filecmp, hashlib, json, os, sys

HERE = Path(__file__).resolve().parent
M = HERE.parents[2]
SUB = Path('graphics/src/apple')
# host3 = host2 + E1/r2. Values are E1/r2 output.json, or its INPUT where E1 edits nothing.
INPUT = {
    'mac_clean.rs': '26cc122cbf6072f392a77fae5118d1655019af7e9113f3b1dfaa8132df4e959e',
    'mac_b_route.rs': 'e23f2a431f2c0e522d3386d0127e67491d80d3c4139aac4245a3a65c8de47a00',
    'geometry.rs': '4be4b384c241d2b8ae5306db03f1659a90a87cbca81a35f59e5ef1c535b75bb4',
    'pipeline.rs': 'd78a06ec5f0b586b646587964ec2a086e7d13aa05d4db522cd076dfcfd7c4f45',
    'scene.rs': '02769b170ecac22440d231ac666ab0c37fb485cbbc3f7a878ba78470c8db9793',
    'mac_multi.rs': '4f1f82f8248ad8a1b75ce64a076a5aac14a8cb8dc57da17c31e72e56704aa482',
    'review.rs': '0eab3d3afc032e4b0dbd28695393c7cfb63a3ca2464ca03669bf358f52de4056',
    'mac_period.rs': '8b8c4cf17f990942f8a07176fec6af006fab4283181da2006e452e7a3e4cf283',
    'mac_label_draws.csv': '60c3436779302c0284a273067e85c73d9b45dcff4381861f559827a8f97d522e',
    'bench219/F/daylight.metal': 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
    'bench219/F/clear_dusk.metal': '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc',
}
OUTPUT = {
    'mac_clean.rs': 'bdd07bba8c5fc04c69f7bd5cfa5c898fa483eac07ef08dccbce9f7d2aab53c6e',
    'mac_b_route.rs': '95dcbb330282d99a22b4ebd5bd7fdfd39414ba5518388ef1796ad502019cc36b',  # B/r2/route.rs
}
sha = lambda b: hashlib.sha256(b).hexdigest()


def stop(why): raise SystemExit(why)


def sources():
    new = {n: (HERE / 'src' / n).read_bytes() for n in OUTPUT}
    for n, b in new.items():
        if sha(b) != OUTPUT[n]: stop(f'src/{n} changed')
    return new


def patch(old, new):
    return ''.join(''.join(difflib.unified_diff(old[n].decode().splitlines(True), new[n].decode().splitlines(True),
                   f'a/{SUB / n}', f'b/{SUB / n}')) for n in sorted(new))


def files(root):
    out = set()
    for d, dirs, names in os.walk(root):
        for n in dirs + names:
            p = Path(d) / n
            if p.is_symlink(): stop(f'{p}: symbolic link')
        out |= {(Path(d) / n).relative_to(root) for n in names if n != '.DS_Store'}
    return out


def admit(root, base):
    """root is an untouched private copy of base, and base is the pinned host3."""
    for r in (root, base):
        if r.resolve() != r or not r.is_dir(): stop(f'{r}: not a real directory')
    if root == base: stop('the copy and host3 are the same directory')
    for n, want in INPUT.items():
        for r in (base, root):
            p = r / SUB / n
            if not p.is_file(): stop(f'{p}: missing')
            if sha(p.read_bytes()) != want: stop(f'{p}: sha256 differs, expected {want}. Use a fresh copy of host3')
    a, b = files(base), files(root)
    if a != b: stop(f'file lists differ: {sorted(map(str, a ^ b))[:5]}')
    for f in sorted(a):
        if (root / f).stat().st_nlink != 1: stop(f'{root / f}: shared hard link')
        if not filecmp.cmp(base / f, root / f, shallow=False): stop(f'{f}: differs from host3')
    return len(a)


def install(root, base, check=False):
    new, count = sources(), admit(root, base)
    old = {n: (root / SUB / n).read_bytes() for n in new}
    if not check:
        for n, b in new.items():
            (root / SUB / n).write_bytes(b)
            if sha((root / SUB / n).read_bytes()) != OUTPUT[n]: stop(f'{n}: write failed, delete this copy')
    return dict(root=str(root), base=str(base), written=not check, files_compared=count, input=INPUT, output=OUTPUT,
                patch_sha256=sha(patch(old, new).encode()))


def main():
    args = sys.argv[1:]
    if len(args) not in (1, 2) or args[1:] not in ([], ['--check']): stop(__doc__)
    root = Path(args[0]).absolute()
    if root != M / 'work/host4': stop(f'refusing {root}: only {M / "work/host4"}')
    print(json.dumps(install(root, M / 'work/host3', args[1:] == ['--check']), indent=1))


if __name__ == '__main__': main()
