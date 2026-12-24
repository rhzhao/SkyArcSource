"""Read-only cross-check of the supplied unified diffs and C03 CPU fixture."""
from hashlib import sha256
from pathlib import Path
import re
import runpy
import struct

here = Path(__file__).resolve().parent
v = runpy.run_path(str(here / 'duo-dynamic.py'))
src = v['ARCHIVE'] / 'packages/dev221c/proof/src'
c03 = here.parent / 'C03'
previous = here.parents[1] / 'R4dyn/I2'

def replay(raw, before):
    lines = before.splitlines(keepends=True)
    pos = 0
    out = []
    chunks = re.split(br'(?m)^@@ ', raw)[1:]
    assert chunks
    for chunk in chunks:
        head, body = chunk.split(b'\n', 1)
        a, n, b, m = re.fullmatch(br'-(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@.*',head).groups()
        n, m = int(n or 1), int(m or 1)
        start = int(a) - bool(n)
        assert pos <= start <= len(lines)
        out.extend(lines[pos:start])
        assert len(out) == int(b)-bool(m)
        pos = start
        modified = []
        for line in body.splitlines(keepends=True):
            assert line[:1] in [b' ',b'-',b'+']
            if line[:1] != b'+':
                assert lines[pos] == line[1:]
                pos += 1
            if line[:1] != b'-':
                modified.append(line[1:])
        assert pos == start+n and len(modified) == m
        out.extend(modified)
    return b''.join(out + lines[pos:])

assert __debug__
target = (here/'duo-dynamic.py').read_bytes()
assert target == (here/'full/platform/Apple/duo-dynamic.py').read_bytes()
for file, base in [('changes.patch',b''),('r4dyn-to-r4dynB.patch',(previous/'duo-dynamic.py').read_bytes())]:
    assert replay((here/file).read_bytes(),base) == target
    print(file, 'replayed',sha256(target).hexdigest())
expected = dict((k,h) for h,k in (s.split('  ') for s in (here/'expected222.sha256').read_text().splitlines()))
actual = {}
for block in re.split(br'(?m)^diff -ruN ', (c03/'dyn219-vs-221c.diff').read_bytes())[1:]:
    name = re.search(br'(?m)^\+\+\+ ([^\t]+)\t',block).group(1).decode()
    assert name in v['ENGINE'] and name not in actual
    path = src/name
    data = replay(block, path.read_bytes() if path.is_file() else b'')
    actual[name] = sha256(data).hexdigest()
    print('C03 diff replay',name,actual[name])
assert actual == v['ENGINE']
for name,(old,new) in v['VERSIONS'].items():
    raw = (src/name).read_bytes()
    changed = raw.replace(old,new,1)
    v['version_bytes'](name,raw,changed)
    actual[name] = sha256(changed).hexdigest()
    print('version only',name,'line',raw[:raw.index(old)].count(b'\n')+1,'old',sha256(raw).hexdigest(),'new',actual[name])
assert actual == expected
print('All 11 exact expected source files verified in memory')
h = c03/'tmp/h'
records = [v['obj'](x[7:]) for x in (h/'base.log').read_bytes().splitlines() if x.startswith(b'PUB219 ')]
shots = [x for x in records if x['kind']=='shot']
sites = [x for x in records if x['kind']=='view' and x['name'].startswith('site/')]
content = [x for x in records if x['kind']=='content']
assert len(shots)==len(sites)==6
v['frustum'](content,shots)
body = (h/'runB/dynamic219.json').read_bytes()
app = v['obj'](body)
seals = [v['obj'](x.split(b' ',1)[1]) for x in (h/'base.log').read_bytes().splitlines() if x.startswith(b'DYNPHOTO219 ')]
assert len(seals)==1
# tests/mk_harness.py explicitly substitutes a rotation for flate2::Crc.
# This is a format cross-check only. Never accept this checksum in production.
def stub_sum(data):
    n = 0
    for byte in data:
        n = (((n << 5) | (n >> 27)) & 0xffffffff) ^ byte
    return f'{n:08x}'
assert 'rotate_left(5)' in (c03/'tests/mk_harness.py').read_text()
v['matches'](seals[0],run=app['run'],mode='base',rows=6,crc32=stub_sum(body))
assert v['crc'](body) != seals[0]['crc32']
print('C03 stub checksum differs from required CRC32:',stub_sum(body), 'vs',v['crc'](body))
assert len(app['frames']) == 6
for i,(site,shot,frame) in enumerate(zip(sites,shots,app['frames'])):
    camera = v['frozen'](i)
    v['matches'](site, name='site/'+v['LABELS'][i], all=v['digest'](struct.pack('<f', z) for z in camera[:3] + camera[5:]))
    v['matches'](shot, image=i+1, serial=i, view=v['LABELS'][i])
    v['matches'](frame, image=v['IDS'][i], file=v['FILES'][i], serial=i+1, row=i, name=v['LABELS'][i])
    payload = (h/'runB'/frame['file']).read_bytes()
    v['matches'](shot,crc32=stub_sum(payload))
    assert v['crc'](payload) != shot['crc32']
    assert shot['crc32']==frame['crc32'] and len(shot['obs'])==16
print('C03 CPU format only: six site digests, frustum totals, labels, serials, images, JSON and PNG stub checksums, and observation key counts')
try:
    v['matches'](app,version='0.10.32',bundle_build='222')
except ValueError as error:
    print('C03 CPU fixture rejected as required:', error, 'actual',app['version'],app['bundle_build'])
else:
    raise AssertionError('unavailable app versions passed')
