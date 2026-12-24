"""Render independent generators and source controls, or recheck them read-only."""
import csv
import difflib
import hashlib
import io
from pathlib import Path
import re
import sys

import patch

ROOT = Path(__file__).resolve().parent
D = ROOT.parents[3]
A = D / 'baseline/A1'
P = D / 'reviews/R2/F1/input/F1'
R3 = D / 'jobs/F1/R3/F1'
ME = D / 'reviews/measure'
LIBS = ('hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night')
PARENT = 'd5eb7ebd2b49170f8c9e80f64e75ec150ebcf6fa472c2d98ebddde6e3f8ab669'
THIRD = '55934fde4850846b1569bd1b2adddc5be49b4306e13a7ca004c67f8a84adaf65'
B221 = '844f4640fe1f8c8aa91bfbfe6081225b98e3ccc662a2c36fd8e116057e1cd4b7'
MODES = {'off': 'A', 'split': 'FS', 'on': 'F'}  # R2 only
DIR = {key: {'A': 'off', 'FS': 'split', 'CL': 'on'}.get(key, 'arms/' + key)
       for key in patch.KEYS}
# split and on of each pair differ by one source-level intervention.
PAIRS = (
    ('extract', 'FS', 'CL', 'remove helper boundary, keep local finish'),
    ('unused', 'UC', 'CO', 'redirect facade_fs to an identical clone'),
    ('scope', 'CO', 'CL', 'move finish into the 3.5 block'),
    ('declare', 'CL', 'UF', 'add uncalled FS helper only'),
    ('route', 'UF', 'FS', 'call declared helper and unpack result'),
    ('raw', 'FS', 'GR', 'wrap literal predicates only'),
    ('rounded', 'FS', 'GM', 'wrap rint-family predicates only'),
    ('both_raw', 'GM', 'GB', 'add raw guard after rounded-guard control'),
    ('both_rounded', 'GR', 'GB', 'add rounded guard after raw-guard control'),
    ('order', 'FS', 'OR', 'reorder four disjoint arms only'),
    ('order_guarded', 'GB', 'F', 'same reorder with both guards already present'),
)


def sha(x):
    return hashlib.sha256(x if isinstance(x, bytes) else x.encode()).hexdigest()


def hashes(path):
    return {name: h for h, name in (line.split('  ', 1) for line in path.read_text().splitlines())}


def rows(path):
    return list(csv.DictReader(io.StringIO(path.read_text())))


def table(header, records):
    text = io.StringIO()
    out = csv.writer(text, lineterminator='\n')
    out.writerow(header.split())
    out.writerows(records)
    return text.getvalue()


def save(name, text, emit):
    path = ROOT/name
    if ROOT not in path.resolve().parents:
        raise ValueError(name)
    if emit:
        path.parent.mkdir(exist_ok=True, parents=True)
        if not path.exists():
            path.write_text(text)
    assert path.read_bytes() == text.encode(), name


def replay(old, diff):
    before = old.splitlines(True)
    out, pos = [], 0
    for line in diff.splitlines(True)[2:]:
        if line.startswith('@@ '):
            a, b = map(int, re.match(r'@@ -(\d+)(?:,\d+)? \+(\d+)', line).groups())
            assert pos <= a-1
            out.extend(before[pos:a-1])
            assert len(out) == b-1
            pos = a-1
        else:
            assert line[0] in '+- '
            if line[0] in ' -':
                assert before[pos] == line[1:]
                pos += 1
            if line[0] in ' +':
                out.append(line[1:])
    return ''.join(out + before[pos:])


def delta(old, new, left, right):
    d = ''.join(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                     'a/' + left, 'b/' + right, n=3))
    assert d and replay(old, d) == new
    return d


def parents(emit):
    frozen = P.parents[1]/'input.sha256'
    assert sha(frozen.read_bytes()) == PARENT
    h2, h3 = hashes(frozen), hashes(R3/'manifest.sha256')
    assert sha((R3/'manifest.sha256').read_bytes()) == THIRD
    for name, h in hashes(ROOT/'evidence/inputs.sha256').items():
        assert sha(Path(name).read_bytes()) == h, name
    for name, h in h2.items():
        assert sha((P.parent/name).read_bytes()) == h, name
    for name, h in hashes(A.parent/'A1.sha256').items():
        assert sha((A/name).read_bytes()) == h, name
    signed = {}
    for item in rows(ME/'assist-221.csv'):
        mode, arm, lib = (item[k] for k in ('mode', 'arm', 'library'))
        assert MODES[mode] == arm and lib in LIBS
        assert (item['build'],item['version'],item['package'],item['owner'],item['edition']) == (
            '221','0.10.32',B221,'F1','R2')
        name = mode+'/'+lib+'.metal'
        assert item['source'] == str(P/name)
        assert item['sha256'] == h2['F1/'+name] == h3['control/'+name]
        assert (P/name).read_bytes() == (R3/'control'/name).read_bytes()
        assert (arm,lib) not in signed
        signed[arm,lib] = item['sha256']
    assert len(signed) == 15 and (P/'patch.py').read_bytes() == (R3/'control/patch.py').read_bytes()
    for name in ('selection.csv', 'sources.sha256','guard.py','control/patch.py',
                 'evidence/m1-release/tools/apply219.py','evidence/m1-release/tools/msl219.py'):
        assert sha((R3/name).read_bytes()) == h3[name]
    for name in ('apply219.py','msl219.py'):
        assert sha((ROOT/'evidence/tools'/name).read_bytes()) == h3['evidence/m1-release/tools/'+name]
    assert sha((ROOT/'guard.py').read_bytes()) == h3['guard.py']
    archive = hashes(R3/'sources.sha256')
    r3, seen = [], set()
    for item in rows(R3/'selection.csv'):
        family, selector, mode, lib = (item[k] for k in ('family','selector','mode','library'))
        assert family in ('F','page','bed','wall','paving','contact','corner')
        assert (family,mode,lib) not in seen and mode in MODES and lib in LIBS
        seen.add((family,mode,lib))
        path = ('page' if family == 'page' else Path(selector).parent)
        rel = str(Path(path)/mode/(lib+'.metal'))
        assert sha((R3/selector).read_bytes()) == h3[selector] == item['selector_sha']
        data = (R3/rel).read_bytes()
        assert len(data) == int(item['bytes']) and sha(data) == archive[rel] == h3[rel] == item['source_sha']
        arm = MODES[mode]
        same = archive[rel] == signed[arm,lib]
        assert same == (mode == 'off')
        r3.append((family, mode, lib, rel, archive[rel], arm, signed[arm,lib], int(same),
                   'A' if same else 'archive_only', item['selector_sha']))
    assert len(seen) == len(archive) == 105
    save('evidence/r3-keys.csv', table('r3_family mode library r3_source r3_sha256 actual_key actual_sha256 equal disposition r3_selector_sha256', r3), emit)
    print('Pinned R2',len(h2),'files, control 15/15 equal, R3',len(seen),'rows, equal',sum(x[7] for x in r3))
    return signed


def main(emit):
    assert __debug__ and ROOT == D/'jobs/F1/SupportF/F1'
    signed = parents(emit)
    script = (ROOT/'patch.py').read_text()
    save('minimal.patch',delta((P/'patch.py').read_text(),script,'patch.py','patch.py'),emit)
    base = {lib: (A/(lib+'.metal')).read_text() for lib in LIBS}
    sources = {(k,lib): patch.select(src,k) for k in patch.KEYS for lib,src in base.items()}
    records, manifest = [], []
    for key in patch.KEYS:
        pins = {}
        for lib in LIBS:
            out = sources[key,lib]
            name = DIR[key]+'/'+lib+'.metal'
            if (key,lib) in signed:
                assert sha(out) == signed[key,lib]
            save(name,out,emit)
            pins[lib] = sha(out)
            records.append((key, lib, name, sha(out), len(out.encode()), sha(script), PARENT, B221,
                            signed['A',lib],signed['FS',lib],signed['F',lib],
                            key if (key,lib) in signed else 'next_batch_only', 'A'))
            manifest.append(sha(out)+'  '+name+'\n')
        save('pins/'+key+'.sha256',''.join(h+'  '+lib+'.metal\n' for lib,h in pins.items()),emit)
    assert len(set(sha(text) for text in sources.values())) == len(sources)
    save('selection.csv',table('key library source sha256 bytes generator_sha256 parent_manifest_sha256 reference_package_sha256 A_sha256 FS_sha256 F_sha256 identical_221_key default',records),emit)
    save('sources.sha256',''.join(manifest),emit)
    mapping = []
    for pair, split, on, why in PAIRS:
        own = '' if pair == 'extract' else 'pairs/'+pair+'/'
        built = script.replace('PAIR = ("FS", "CL")', 'PAIR = ("'+split+'", "'+on+'")')
        save(own+'patch.py',built,emit)
        if own:
            save(own+'minimal.patch',delta(script,built,'patch.py','patch.py'),emit)
        changes = []
        for lib in LIBS:
            filename = lib+'.metal'
            changes.append(delta(sources[split,lib], sources[on,lib], DIR[split]+'/'+filename, DIR[on]+'/'+filename))
        save(own+'delta.diff',''.join(changes),emit)
        for mode,key in zip(('off','split','on'),('A',split,on)):
            mapping.append((pair,why,own+'patch.py',sha(built),mode,key,DIR[key],'pins/'+key+'.sha256','disabled'))
    save('pairs.csv',table('pair variable selector selector_sha256 mode actual_key source_dir source_manifest default',mapping),emit)
    print('Full keys',len(records),'standalone pairs',len(PAIRS),'replayed source diffs',len(PAIRS)*5)
    print('Frozen reference only',B221,'no selector connected')


if __name__ == '__main__':
    if not __debug__ or sys.argv[1:] not in ([], ['--emit']):
        raise SystemExit('python3 -B assemble.py [--emit]')
    main('--emit' in sys.argv)

