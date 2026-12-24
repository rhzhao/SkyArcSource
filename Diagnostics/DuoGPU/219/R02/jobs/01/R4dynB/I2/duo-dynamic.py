#!/usr/bin/env python3
"""Read-only intake for archived build 222 dynamic photos. No launch or device APIs."""
import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import re
import struct
import sys
import zlib

ARCHIVE = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
PIN221 = 'b2b642ee55cb8e516457ce1dc959b483e4850dceddef0aa1ca7afbf85f1079c6'
PARENT = '0bd916d503e48ef5eb2ad9d4164f5606e6b528a26c8319cd251f1edb428a5ca2'
ATTEST221 = '844f4640fe1f8c8aa91bfbfe6081225b98e3ccc662a2c36fd8e116057e1cd4b7'
# Exact R4dynB C03 patch against dev221c, including frozen C01/C05 R4dyn sources.
ENGINE = {
    'graphics/src/apple/dyn219.rs': '6c20cf128bfbad1837980b6997b469a72f216695f9e84b421284f5e3b766e0f5',
    'graphics/src/apple/dyn219_evidence.rs': 'c0e1cf78632bb39e1e2cb2b9c8af74a3ea91327e65d9010b930dd31ef6b9db52',
    'graphics/src/apple/mod.rs': '630a7453e61215eb524aa4b740b67b91506c20c16e0670824a1b69252bab9cdf',
    'graphics/src/apple/scene.rs': 'bde0e14fa4834a42d7c51d6134882e7e71bfd096cdccde91eab7ca3323b40e7c',
    'graphics/src/apple/trace.rs': 'dbaadc6cb412401a04c779f7ed1a20c2afca88c774af7ff3dbf18b4addd8c9d9',
    'graphics/src/apple/trial.rs': '24eb4951085f3810380537acb9d9370796f9da0d4553cf24ecd69447e4b55ff5',
    'graphics/src/world.rs': '62077600bafce5a8a1b62d2e28dd6e2cebf1c63580c7318f78db85d571cb2478',
    'graphics/src/world/dyn219.rs': '8daa8e52fdceebf617df5447696fa720546f4a1cd3300212367ce0e680512f4a',
    'graphics/src/world/kovik.rs': '98a5202d839892332cb540dc01e7847c4486dd952fbdfc5ae864a682f5883ba7',
}

VERSIONS = {
    'graphics/src/apple/host.rs': ('SkyArc 221 · Metal check'.encode(), 'SkyArc 222 · Metal check'.encode()),
    'platform/Apple/build-native.sh': (b'CFBundleVersion="221"', b'CFBundleVersion="222"'),
}
BUNDLE = 'org.skyarc.flightlab'
APP = dict(bundleIdentifier=BUNDLE, bundleVersion='222', version='0.10.32')
GPU = 'Apple A20 Pro GPU'
MODES = ('base', 'remove', 'move', 'rebuild', 'paint', 'undo', 'redo', 'reject')
LIBS = ('apple', 'hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night')
SIZE = (2853, 2007)
IDS = tuple(f'DYN-{i:02}' for i in range(1, 7))
LABELS = ('old_front', 'old_back', 'move_front', 'move_back', 'rebuild_front', 'rebuild_back')
FILES = tuple(i + '.png' for i in IDS)
SEED, MASK = 0xcbf29ce484222325, (1 << 64) - 1
FLIGHT = 'id,period,scene,city,t,x,y,z,speed,mach,bank,yaw,pitch,cpu_ms,hud_ms,encode_ms,drawable_ms,thermal,low_power,allocated_bytes,streaming,skips,quality,rt,fx,w,h,out_w,out_h,present_s,gpu_start_s,gpu_end_s,status,interrupted,mist_test,full_mirror,weather'
ROUTE = 'serial,arm,library,uploads,charged,planar,hidden_sea,batches,candidates,tris,candidate_tris,requested,actual,library_sha256,resources,library_origin'


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def matches(record, **fields):
    for key, expected in fields.items():
        require(key in record, 'missing ' + key)
        require(type(record[key]) is type(expected) and record[key] == expected, 'wrong ' + key)


def hexd(s, n=64):
    return isinstance(s, str) and len(s) == n and re.fullmatch('[0-9a-f]+', s) and s != '0' * n


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path, limit=4 << 20):
    p = Path(path).absolute()
    require(p.resolve(strict=True) == p and p.is_file() and p.stat().st_size <= limit,
            'unsafe, non-file or large input: ' + p.name)
    with p.open('rb') as stream:
        data = stream.read(limit + 1)
    require(len(data) <= limit, 'input grew: ' + p.name)
    return data


def obj(data):
    def pairs(items):
        d = dict(items)
        require(len(d) == len(items), 'duplicate JSON field')
        return d

    def number(s):
        f = float(s)
        require(math.isfinite(f), 'non-finite JSON value')
        return f

    record = json.loads(data, object_pairs_hook=pairs, parse_constant=number, parse_float=number,
                        parse_int=lambda x: -0.0 if x == '-0' else int(x))
    require(isinstance(record, dict), 'expected object')
    return record


def manifest(data, want):
    require(sha(data) == want, 'source manifest hash')
    result = {}
    for line in data.decode().splitlines():
        digest, name = line.split('  ', 1)
        require(hexd(digest) and name and name not in result and not Path(name).is_absolute()
                and '..' not in Path(name).parts and str(Path(name)) == name, 'manifest entry')
        result[name] = digest
    return result


def version_bytes(name, original, actual):
    old, new = VERSIONS[name]
    require(original.count(old) == 1 and new not in original and actual.count(new) == 1
            and old not in actual and actual == original.replace(old, new, 1),
            'expected one exact 221 to 222 substitution only: ' + name)


def release(archive, source_manifest=None):
    """Use only local records. Never follow the installation path in a receipt."""
    d = Path(archive)
    cert = obj(read(d / 'device/build-222/receipt.json'))
    matches(cert, verified=True, bundle=BUNDLE, version=APP['version'], new=222, build=222)
    tag = cert['tag']
    require(re.fullmatch('[A-Za-z0-9_-]{1,56}', tag) and tag != 'dev221c', 'package tag')
    root = d / 'packages' / tag / 'proof'
    raw = read(root / 'valid.json')
    lock = sha(raw)
    proof = obj(raw)
    matches(proof, tag=tag, build=222)
    matches(cert, attest=lock, source=proof['source'], input_exe=proof['ios']['exe'])
    require(hexd(cert['signed_exe']) and hexd(cert['input_exe']) and hexd(cert['source']),
            'unbound installation receipt')
    prior = read(d / 'packages/dev221c/proof/valid.json')
    require(sha(prior) == ATTEST221, 'wrong 221c parent')
    parent = obj(prior)
    matches(parent, tag='dev221c', build=221, source=PARENT)
    pin = sha(read(d / 'device/at-start.json'))
    require(sha(pin.encode()) == PIN221, 'not the pinned 221c unit')
    require(proof['ios']['plist'] == [BUNDLE + '.apple', APP['version'], '222', 'SkyArcApple', ['iPhoneOS']]
            and cert['input_exe'] != parent['ios']['exe'], 'wrong application proof')
    old = manifest(read(d / 'work/mix-dev221c/src.sha256'), PARENT)
    path = source_manifest or d / 'work' / ('mix-' + tag) / 'src.sha256'
    new = manifest(read(path), proof['source'])
    changed = {k for k in old.keys() | new.keys() if old.get(k) != new.get(k)}
    required = set(ENGINE) | set(VERSIONS)
    host_tool = 'platform/Apple/duo-dynamic.py'
    allowed = required | {host_tool}
    # C05 may include its two byte-identical rollback copies in the source manifest.
    for name in ('graphics/src/world.rs', 'graphics/src/world/kovik.rs'):
        backup = name + '.c05r4.orig'
        if new.get(backup) == old[name]:
            allowed.add(backup)
    require(old.keys() <= new.keys(), 'deleted parent files: ' + str(sorted(old.keys() - new.keys())))
    require(required <= changed <= allowed,
            'unexpected changes from dev221c: ' + str(sorted((required - changed) | (changed - allowed))))
    for k in sorted(changed):
        actual = read(root / 'src' / k)
        require(sha(actual) == new[k], 'diagnostic source mismatch: ' + k)
        if k in VERSIONS:
            original = read(d / 'packages/dev221c/proof/src' / k)
            require(sha(original) == old[k], 'changed parent bytes: ' + k)
            version_bytes(k, original, actual)
        elif k in ENGINE:
            require(new[k] == ENGINE[k], 'unapproved R4dynB implementation: ' + k)
        elif k == host_tool:
            require(actual == read(Path(__file__)), 'host intake differs from package')
    libs = proof['libs']
    matches(libs, ok=True, errors=[])
    require(libs['A1'] == parent['libs']['A1'], '221c A/post changed')
    return dict(pin=pin, lock=lock, source=cert['source'],
                exe=cert['input_exe'], signed=cert['signed_exe'], tag=tag, libs=libs,
                parent=parent['libs'], versions={k:new[k] for k in VERSIONS})


def host(meta, before, after, cert):
    matches(meta, build=222, mode='photos', weather=0, lock=cert['lock'])
    label, p, q, arm = (meta[k] for k in ('run', 'period', 'quality', 'arm'))
    require(re.fullmatch('[a-zA-Z0-9-]{1,48}', label) and not label.startswith('--')
            and type(p) is int and p in (0, 1) and type(q) is int and q in (1, 2)
            and arm in ('A', 'F'), 'run identity')
    args = meta['args']
    require(isinstance(args, list) and len(args) % 2 == 0 and all(type(k) is str for k in args),
            'launch arguments')
    flags = dict(zip(args[::2], args[1::2]))
    require(len(flags) * 2 == len(args), 'duplicate argument')
    mode = flags.pop('--dynamic219')
    require(mode in MODES and flags.pop('--duo') == 'photos' and flags.pop('--run') == label
            and flags.pop('--quality', '1') == str(q) and flags.pop('--only-period', '1') == str(p)
            and flags.pop('--photo-weather', '0') == '0' and flags.pop('--experiment219', 'A') == arm
            and not flags, 'mode or selectors')
    require(meta.get('dynamic219', mode) in (mode, dict(mode=mode, shots=6))
            and meta.get('model', 'Arc07') == 'Arc07'
            and meta.get('ids', list(IDS)) in (list(IDS), [k[-2:] for k in IDS]), 'host labels')
    for field in ('version', 'bundle_build'):
        if field in meta:
            matches(meta, **{field: APP['version'] if field == 'version' else '222'})
    if 'q' in meta:
        matches(meta, q=q)
    for rec in (before, after):
        matches(rec, matched=True, transport='wired', devicePin=cert['pin'],
                product='iPhone19,4', app=APP, os=before['os'], osBuild=before['osBuild'])
    require(all(type(before[k]) is str and before[k] for k in ('os', 'osBuild')), 'missing OS')
    return label, mode, p, q, arm


def fnv(data, h=SEED):
    for b in data:
        h = ((h ^ b) * 0x100000001b3) & MASK
    return h


def digest(parts):
    """Exactly C01 Digest::push, over original bytes (including the PUB219 prefix)."""
    n = order = total = 0
    for n, part in enumerate(parts, 1):
        own = fnv(part)
        order = fnv(struct.pack('<Q', own), SEED if n == 1 else order)
        x = own ^ 0x9e3779b97f4a7c15
        x = ((x ^ (x >> 30)) * 0xbf58476d1ce4e5b9) & MASK
        x = ((x ^ (x >> 27)) * 0x94d049bb133111eb) & MASK
        total = (total + (x ^ (x >> 31))) & MASK
    return dict(n=n, h=f'{order:016x}', m=f'{total:016x}')


def generation(lab):
    fields = [lab['requested'], lab['actual']]
    for name in LIBS:
        fields.extend(lab['libs'][name][k] for k in ('origin', 'sha256', 'note'))
    fields.extend([lab['resources'], lab['content']])
    return f'{fnv(b"".join(k.encode() + bytes([255]) for k in fields)):016x}'


def libraries(lab, cert, arm, library):
    matches(lab, schema=1, seal_version=2, requested=arm, actual=arm, table='on', partial='',
            post=cert['libs']['A1']['post'])
    require(all(hexd(lab[k], 16) for k in ('content', 'resources', 'seal'))
            and set(lab['libs']) == set(LIBS) and lab['seal'] == generation(lab), 'generation seal')
    require(re.fullmatch(r'name="Apple A20 Pro GPU" chip=\S+ apple9=true rt=true rt_render=true '
                         r'requested=true active=true reason="ok"', lab['rt']), 'hardware RT')
    for i, name in enumerate(LIBS):
        item = lab['libs'][name]
        matches(item, id=i, note='', error='')
        if item['loaded'] is False:
            require(i not in (0, 1, library), 'required library unloaded')
            matches(item, origin='-', sha256='')
            continue
        origin = 'A' if not i else arm
        if origin == 'A':
            expected = cert['libs']['A1'][name]
        else:
            key = 'F/' + name
            record = cert['libs']['bench219'][key]
            matches(record, state='accept', same_as_A=False, why='')
            require(record == cert['parent']['bench219'][key], 'F differs from 221c')
            expected = record['sha256']
        require(hexd(expected), 'missing shader hash')
        matches(item, loaded=True, origin=origin, sha256=expected)
    return lab['libs'][LIBS[library]]['sha256']


# C05 frozen world eye, yaw, pitch, target, in binary32 word order.
VIEWS = (
    '44e42dea 424711c0 c528d2e5 c0461748 be860a92 44e3c982 41fd3334 c5249a39',  # DYN-01 old front
    '44e3651a 424711c0 c520618d 3d3e24c0 be860a92 44e3c982 41fd3334 c5249a39',  # DYN-02 old back
    '44ebadea 424711c0 c52742e5 c0461748 be860a92 44eb4982 41fd3334 c5230a39',  # DYN-03 near front
    '44eae51a 424711c0 c51ed18d 3d3e24c0 be860a92 44eb4982 41fd3334 c5230a39',  # DYN-04 near back
    '450b16f5 424711c0 c53b92e5 c0461748 be860a92 450ae4c1 41fd3334 c5375a39',  # DYN-05 far front
    '450ab28d 424711c0 c533218d 3d3e24c0 be860a92 450ae4c1 41fd3334 c5375a39',  # DYN-06 far back
)


def crc(data):
    return f'{zlib.crc32(data):08x}'


def png(data):
    """The 221c encoder writes only non-interlaced RGBA8. Bound inflate output."""
    require(data[:8] == b'\x89PNG\r\n\x1a\n', 'PNG signature')
    pos = 8
    blocks = bytearray()
    while True:
        length, tag = struct.unpack_from('>I4s', data, pos)
        end = pos + 8 + length
        require(end + 4 <= len(data) and zlib.crc32(data[pos + 4:end])
                == struct.unpack_from('>I', data, end)[0], 'PNG chunk length or CRC')
        body = data[pos + 8:end]
        if pos == 8:
            require(tag == b'IHDR' and body == struct.pack('>IIBBBBB', *SIZE, 8, 6, 0, 0, 0),
                    'PNG dimensions or color type')
        elif tag == b'IEND':
            require(not body and blocks and end + 4 == len(data), 'PNG termination')
            break
        else:
            require(tag == b'IDAT', 'unexpected PNG chunk')
            blocks.extend(body)
        pos = end + 4
    stride = SIZE[0] * 4 + 1
    expected = stride * SIZE[1]
    decoder = zlib.decompressobj()
    raw = decoder.decompress(blocks, expected + 1)
    require(len(raw) == expected and decoder.eof and not decoder.unused_data
            and not decoder.unconsumed_tail and max(raw[::stride]) <= 4, 'PNG scanlines')
    return crc(data)


def f32(x):
    return struct.unpack('<f', struct.pack('<f', x))[0]


def vec(v, n=3):
    require(type(v) is list and len(v) == n and all(type(x) in (float, int) and math.isfinite(x)
            for x in v), 'invalid numeric vector')
    return [f32(x) for x in v]


def frozen(i):
    return struct.unpack('>8f', bytes.fromhex(VIEWS[i]))


def close(a, b, eps):
    return len(a) == len(b) and all(abs(x-y) <= eps for x, y in zip(a, b))


def projection(eye, target):
    # Reconstruct from relative binary32 inputs, not E and T at infinite precision.
    def unit(v):
        length = math.hypot(*v)
        return [x / length for x in v]

    def cross(a, b):
        x, y, z = a
        u, v, w = b
        return (y*w-z*v, z*u-x*w, x*v-y*u)

    forward = unit([t-e for t, e in zip(target, eye)])
    right = unit(cross(forward, (0, 1, 0)))
    up = cross(right, forward)
    y_scale = 1 / math.tan(math.radians(43) / 2)
    x_scale = y_scale * 2007 / 2853

    def row(axis, scale):
        return [x*scale for x in axis] + [-scale * sum(x*y for x, y in zip(axis, eye))]

    # Right-handed view z is -forward. Reverse-Z projection sets clip.w = -view.z.
    rows = [row(right, x_scale), row(up, y_scale), [0., 0., 0., 0.55], row(forward, 1)]
    return [f32(x) for column in zip(*rows) for x in column]


def pose(i, view, frame, shot):
    words = VIEWS[i].split()
    e0, e1, e2, yaw, pitch, *target = frozen(i)
    world = [e0, e1, e2]
    matches(view, id=IDS[i], view=LABELS[i], site=('old', 'near', 'far')[i//2], side=('front', 'back')[i % 2])
    matches(view['bits'], eye=words[:3], yaw=words[3], pitch=words[4])
    require(close(view['eye'], world, .00051) and close(view['target'], target, .00051)
            and close([view['yaw'], view['pitch']], [yaw, pitch], .00000051), 'C05 view drift')
    origin, eye, vp = vec(frame['origin']), vec(frame['eye']), vec(frame['vp'], 16)
    require(origin == [-7780., 816., 4410.] and vec(frame['target']) == target
            and eye == [f32(x-p) for x, p in zip(world, origin)], 'wrong route origin or relative eye')
    relative = [f32(x-p) for x, p in zip(target, origin)]
    expected = projection(eye, relative)
    clip = [sum(vp[4*j+k]*x for j, x in enumerate(relative + [1.])) for k in range(4)]
    require(0 < clip[2] < clip[3] and abs(clip[3]-70) < .02 and
            max(abs(clip[0]), abs(clip[1])) < .00025 * clip[3], 'off-axis or behind camera')
    # Normalized basis and large camera translation have different f32 error budgets.
    require(close(vp[:12], expected[:12], 2e-6) and close(vp[12:], expected[12:], .012)
            and vp[14] == f32(.55), 'wrong camera projection')
    matches(shot, pose_floats=19, pose=digest(struct.pack('<f', v) for v in vp + eye))
    return sha(struct.pack('<22f', *(origin + vp + eye)))


def rows(raw, header):
    reader = csv.reader(io.StringIO(raw.decode(), newline=''), strict=True)
    values = list(reader)
    keys = header.split(',')
    require(len(values) == 7 and values[0] == keys and all(len(r) == len(keys) and all(r)
            for r in values[1:]), 'CSV layout or row count')
    return [dict(zip(keys, r)) for r in values[1:]]


def telemetry(i, f, r, p, q, arm, library, shader, resources, mirror):
    for key in f.keys() - {'scene'}:
        require(math.isfinite(float(f[key])), 'nonfinite ' + key)
    # 221c derives the legacy scene label from id, not the actual camera.
    scene = ('掠海进场', '南部半岛', '城区拉升', '湖畔滚转', '北城回航', '低密度住宅')[i]
    matches(f, id=IDS[i][-2:], scene=scene, period=str(p), quality=str(q), rt='1',
            fx=str(int(q == 1)), status='4', interrupted='0', weather='0', mist_test='0',
            full_mirror='0', streaming='0')
    require([int(f[k]) for k in ('w', 'h', 'out_w', 'out_h')] ==
            [*((1536, 1081) if q == 1 else SIZE), *SIZE], 'resolution')
    require([float(f[k]) for k in ('t', 'x', 'y', 'z')] == [2., -7780., 816., 4410.]
            and 0 < float(f['gpu_start_s']) < float(f['gpu_end_s']), 'route or GPU completion')
    matches(r, serial=str(i+1), arm=arm, requested=arm, actual=arm, library=str(library),
            library_origin=arm, library_sha256=shader, resources=resources, hidden_sea='0',
            planar=str(int(mirror)))
    for k in ('uploads', 'charged', 'batches', 'candidates', 'tris', 'candidate_tris'):
        require(re.fullmatch('[0-9]+', r[k]), 'invalid route counter: ' + k)


def summary(lab):
    result = 'Duo219 requested={requested} actual={actual}'.format(**lab)
    for k in LIBS[1:]:
        x = lab['libs'][k]
        result += f" {k}={x['origin']}:{x['sha256'] or '-'}"
    result += ' apple=' + lab['libs']['apple']['sha256']
    return result + ' post={post} res={resources} table={table} rt=[{rt}]'.format(**lab)


def light_tables(content):
    # C03::city hashes the same two arrays passed to render::buffer. Empty means None.
    counts = {}
    for key, name, stride in (('light/avenues', 'city/street_trees', 44),
                              ('light/beacons', 'city/lights', 16)):
        tables = [x for x in content if x['ch'] == 'light' and x['name'] == name]
        require(len(tables) == 1, 'missing or duplicate ' + name)
        table = tables[0]
        matches(table, what='table', row=stride)
        n = table['all']['n']
        require(type(n) is int and n >= 0 and table['bytes'] == n*stride, 'bad count: ' + name)
        counts[key] = n
    return counts


def states(i, obs, triangles, lights, frame):
    """No silent promotion of missing data to an observed 'no'."""
    def need(key, expected, count=0):
        value = obs.get(key)
        where = IDS[i] + ' ' + key
        require(isinstance(value, dict) and value.get('s') in ('yes', 'no'),
                'missing or unknown observation: ' + where)
        yes = value['s'] == 'yes'
        require(expected is None or yes == expected, 'contradictory observation: ' + where)
        require((yes and set(value) == {'s', 'n'} and type(value['n']) is int and value['n'] == count)
                or (not yes and set(value) == {'s'}), 'wrong count: ' + where)

    # Only Day and Dusk are accepted. Both have direct sun. The main RT path
    # suppresses district depth rendering; foliage may reuse a valid key.
    need('rt', True, triangles)
    need('shadow/rt', True, triangles)
    need('light/sun', True)
    need('shadow/district', False)
    need('shadow/district_drawn', False)
    need('shadow/foliage', True)
    need('shadow/foliage_drawn', None)
    need('shadow/aircraft', True)
    need('mirror/planar', frame['mirror'])
    need('light/cars', False)  # 221c headlights are gated by Night.
    for key, n in lights.items():
        need(key, n > 0, n)
    need('library', True, frame['library'])
    need('fx', frame['fx'])
    for key in ('light/flame', 'light/lightning'):
        require(obs.get(key) == {'s':'unknown'}, IDS[i] + ' invalid unobserved marker: ' + key)


def frustum(content, shots):
    # C01::triangles stores a centre for each counted triangle in the first
    # matching region. The frustum denominator is the sum over those same streams.
    for ch in ('main', 'shadow', 'blas'):
        geometry = [x for x in content if x['ch'] == ch and x['what'] == 'triangles']
        require(geometry, 'no geometry for ' + ch)
        for region in ('old', 'near', 'far'):
            total = sum(x['regions'][region]['n'] for x in geometry)
            for i, shot in enumerate(shots):
                counts = shot['in_frustum'][ch][region]
                require(isinstance(counts, list) and len(counts) == 2
                        and all(type(x) is int for x in counts) and 0 <= counts[0] <= counts[1] == total,
                        f'{IDS[i]} inconsistent frustum {ch}/{region}')


def publication(lines, mode, frames):
    parsed = [obj(line[len('PUB219 '):]) for line in lines]
    require(len(parsed) > 8, 'missing publication')
    for n, event in enumerate(parsed):
        matches(event, edit=mode, build=222, seq=n)
    matches(parsed[0], kind='start', schema=2)
    require([x['name'] for x in parsed[0]['regions']] == ['old', 'near', 'far'], 'wrong regions')
    inner = parsed[1:-1]
    require(not any(x['kind'] in ('start', 'end') for x in inner), 'multiple publications')
    content = [x for x in inner if x['kind'] == 'content']
    require({'main', 'mirror', 'shadow', 'blas', 'material', 'light'} <= {x['ch'] for x in content},
            'incomplete publication channels')
    require(all(x.get('bad_index', 0) == 0 for x in content), 'invalid published index')
    # Ignore launch-specific sequence and edit tags only for cross-run generation checks.
    normalized = [{k:z for k,z in x.items() if k not in ('seq','edit')} for x in content]
    signature = sha(json.dumps(normalized, sort_keys=True, separators=(',', ':')).encode())
    gpu = [x for x in inner if x['kind'] == 'gpu' and x['ch'] == 'blas' and x['name'] == 'city+terrain']
    require(len(gpu) == 1 and gpu[0]['what'] == 'triangles' and type(gpu[0]['bytes']) is int
            and gpu[0]['bytes'] > 0, 'missing RT build count')
    sites = [x for x in inner if x['kind'] == 'view' and x['name'].startswith('site/')]
    require(tuple(x['name'][5:] for x in sites) == LABELS, 'missing frozen views')
    for i, site in enumerate(sites):
        v = frozen(i)
        matches(site, all=digest(struct.pack('<f', z) for z in v[:3] + v[5:]))
    lights = light_tables(content)
    stamp = digest(lines[x['seq']].encode() for x in content)
    matches(parsed[-1], kind='end', lines=len(parsed)-1, content=len(content), shots=6,
            pub=stamp, all=digest(x.encode() for x in lines[:-1]))
    shots = [x for x in inner if x['kind'] == 'shot']
    require(len(shots) == 6 and content[-1]['seq'] < shots[0]['seq'], 'late content or missing shot')
    require(tuple(x['view'] for x in shots) == LABELS, 'wrong PUB219 view sequence')
    for i, shot in enumerate(shots):
        matches(shot, pub=stamp, serial=i, image=i+1, view=LABELS[i])
        # frame.rs::Uniforms (768 bytes). The C03 CPU harness uses an eight-float stub.
        require(shot['uniform_floats'] == 192 and shot['uniforms']['n'] == shot['uniform_floats']
                and all(hexd(shot['uniforms'][k], 16) for k in ('h', 'm')), 'missing uniform digest')
        states(i, shot['obs'], gpu[0]['bytes'], lights, frames[i])
    frustum(content, shots)
    return shots, signature


def revision(events, mode):
    require([x['event'] for x in events] ==
            ['plan', 'k06', 'sites', 'stream', 'shells', 'views', 'verdict'], 'C05 event order')
    plan, k06, sites, stream, shells, views, verdict = events
    matches(plan, mode=mode, applied=mode != 'reject')
    matches(k06, id='K06-340', packet='atlas152/06', records=1626, tris=3245,
            detail0=843, prescan_fnv='12290b54ac5ee058')
    matches(verdict, mode=mode, ok=True, errors=[])
    checks = verdict['checks']
    if mode in ('undo', 'redo'):
        matches(checks, undo_from_zero_refused=True,
                **{'restored_bitexact' if mode == 'undo' else 'redo_bitexact':True})
    if mode == 'reject':
        matches(checks, refused=True, stream_equal=True)
    else:
        matches(checks, applied=True)
    require({'prescan', 'shell_seen', 'k06_seen', 'no_errors'} <= checks.keys()
            and all(v is True for v in checks.values()) and len(views['views']) == 6,
            'incomplete C05 checks or views')
    moving = mode in ('move', 'redo', 'rebuild')
    removed = mode == 'remove'
    if moving:
        offset = [400, 0, -300] if mode == 'rebuild' else [60, 0, 25]
        require(plan['offset'] == offset, 'wrong destination')
        matches(sites['new_before'], faces=0, tris=0)
        matches(sites['new_after'], faces=1626, tris=3245)
    matches(sites['old_before'], faces=1626, tris=3245)
    matches(sites['old_after'], faces=0 if moving or removed else 1626,
            tris=0 if moving or removed else 3245)
    matches(shells, removed=int(removed or mode == 'rebuild'), moved=int(mode in ('move', 'redo')),
            added=int(mode == 'rebuild'))
    if mode == 'paint':
        require(shells['painted_k06_faces'] > 0 and plan['paint']['from'] != plan['paint']['to'],
                'no paint evidence')
    for counter, loss in [('faces', 1626), ('tris', 3245), ('rt0', 843)]:
        count = stream[counter + '_in']
        require(type(count) is int and count >= loss and
                stream[counter + '_out'] == count - (loss if removed else 0), 'stream ' + counter)
    require(hexd(stream['digest_in'], 16) and hexd(stream['digest_out'], 16)
            and (stream['digest_in'] == stream['digest_out']) == (mode in ('base', 'undo', 'reject')),
            'edit did not produce expected stream')
    return views['views'], stream


def console(raw, app, json_crc):
    lines = raw.decode().splitlines()
    lab, mode = app['lab'], app['mode']
    def tagged(s):
        return [x for x in lines if x.startswith(s)]

    start = f"Duo start mode=photos run={app['run']} legs=6"
    done = 'Duo done rows=6 interrupted=false'
    require(tagged('Duo start ') == [start] and tagged('Duo done ') == [done]
            and not tagged('Duo save error') and not tagged('Duo219 stale ')
            and tagged('Duo219 requested=') == [summary(lab)],
            'wrong, failed or duplicate launch')
    arm = lab['actual']
    require(tagged('Duo219 arm=') == [f'Duo219 arm={arm} requested={arm} libraries={arm} table=on'],
            'wrong launch arm')
    require(tagged('SkyArc219 device ') == ['SkyArc219 device ' + lab['rt']],
            'RT capability log missing or different')
    first, last = lines.index(start), lines.index(done)
    for n, line in enumerate(lines):
        if line.startswith(('DYN219', 'DYNPHOTO219', 'PUB219')):
            require(first < n < last and line.startswith(('DYN219 {', 'DYNPHOTO219 {', 'PUB219 {')),
                    'detached or malformed evidence')
    seals = tagged('DYNPHOTO219 ')
    require(len(seals) == 1 and lines.index(start) < lines.index(seals[0]) < lines.index(done),
            'missing or duplicated photo seal')
    matches(obj(seals[0].split(' ', 1)[1]), run=app['run'], mode=mode, period=app['period'],
            q=app['q'], seal=lab['seal'], rows=6, crc32=json_crc)
    dyn = [obj(x.split(' ', 1)[1]) for x in tagged('DYN219 ')]
    views, stream = revision([e for e in dyn if 'src' not in e], mode)
    events = [e for e in dyn if 'src' in e]
    require([x['event'] for x in events] ==
            ['armed', 'build_start', 'revision', 'built'] + ['shot']*6 + ['sealed'], 'C03 event order')
    for n, event in enumerate(events):
        matches(event, seq=n, src='C03', case=mode)
    matches(events[0], shots=6, saves='untouched')
    matches(events[2], ok=True)
    require(tuple(events[2]['views']) == IDS and type(events[2]['pages']) is int
            and events[2]['pages'] > 0, 'revision views or pages')
    matches(events[-1], why='six DYN photos written')
    for event, frame in zip(events[4:10], app['frames']):
        require({k:v for k, v in event.items() if k not in ('event', 'seq', 'src', 'case')} == frame,
                'shot log differs from metadata')
    shots, signature = publication(tagged('PUB219 '), mode, app['frames'])
    triangles = shots[0]['obs']['rt']['n']
    require(tagged('SkyArc A1 Metal hardware RT') ==
            [f'SkyArc A1 Metal hardware RT • {triangles} triangles'] and not tagged('SkyArc A1 RT OFF'),
            'different or missing RT build')
    return views, stream, shots, signature


def intake(path, cert):
    path = Path(path).absolute()
    data = path / 'data'
    expected = {*FILES, 'dynamic219.json', 'flight.csv', 'route218.csv'}
    require(data.resolve(strict=True) == data and {p.name for p in data.iterdir()} == expected,
            'expected only six DYN PNGs, two CSVs and dynamic219.json')
    fingerprints = {}

    def take(name, limit=4 << 20):
        raw = read(path / name, limit)
        fingerprints[name] = sha(raw)
        return raw

    meta = obj(take('run.json'))
    before, after = (obj(take(f'{x}.json')) for x in ('before', 'after'))
    label, mode, p, q, arm = host(meta, before, after, cert)
    raw = take('data/dynamic219.json')
    app = obj(raw)
    matches(app, schema=1, run=label, build=222, mode=mode, q=q, period=p,
            version=APP['version'], bundle_build=APP['bundleVersion'])
    for key, value in [('model', before['product']), ('os', before['os']), ('gpu', GPU)]:
        require(app[key] in (value, 'unavailable'), 'identity mismatch: ' + key)
    lab, frames = app['lab'], app['frames']
    require(isinstance(frames, list) and len(frames) == 6, 'expected six frames')
    library = 2+p if q == 1 else 1
    shader = libraries(lab, cert, arm, library)
    if 'library_sha256' in meta:
        matches(meta, library_sha256=shader)
    if 'resources' in meta:
        matches(meta, resources=lab['resources'])
    # Baseline and restored scenes must match the 221c source mesh, including paint.
    restored = mode in ('base', 'undo', 'reject')
    require((lab['content'] == '9000037dfb342b05') == restored, 'unexpected 221c mesh generation')
    if restored:
        matches(lab, resources='b7223c8befd5f07a')
    views, stream, shots, signature = console(take('launch.log', 32 << 20), app, crc(raw))
    flight = rows(take('data/flight.csv'), FLIGHT)
    route = rows(take('data/route218.csv'), ROUTE)
    require(tuple(f['name'] for f in frames) == LABELS, 'dynamic frame order')
    pictures = []
    for i, name in enumerate(FILES):
        frame, shot = frames[i], shots[i]
        image = take('data/' + name, 32 << 20)
        check = png(image)
        del image
        matches(frame, serial=i+1, row=i, image=IDS[i], name=LABELS[i], file=name, camera=8,
                period=p, q=q, rt=True, fx=q == 1, library=library, crc32=check,
                resources=lab['resources'], content=lab['content'], seal=lab['seal'])
        matches(shot, crc32=check)
        require(type(frame['mirror']) is bool, 'missing mirror state')
        pose_hash = pose(i, views[i], frame, shot)
        telemetry(i, flight[i], route[i], p, q, arm, library, shader, lab['resources'], frame['mirror'])
        pictures.append(dict(**frame, label=LABELS[i], sha256=fingerprints['data/' + name],
                             pose_sha256=pose_hash, input_size=[int(flight[i][k]) for k in ('w', 'h')],
                             output_size=list(SIZE), gpu_status=int(flight[i]['status']), post_sha256=lab['post'],
                             publication=shot['pub'], uniform_digest=shot['uniforms'],
                             states=shot['obs'], in_frustum=shot['in_frustum'], library_sha256=shader,
                             uploads=int(route[i]['uploads']),
                             uploaded_bytes=int(route[i]['charged'])))
    require(len({x['sha256'] for x in pictures}) == 6, 'same PNG reused at different viewpoints')
    complete = path / 'complete.json'
    has_receipt = complete.exists() or complete.is_symlink()
    if has_receipt:
        record = obj(read(complete))
        matches(record, run=label)
        hashes = record['hashes']
        require(fingerprints.keys() <= hashes.keys(), 'archive missing required files')
        for k, h in hashes.items():
            require(re.fullmatch(r'(?:data/)?[a-zA-Z0-9_.-]+', k) and hexd(h), 'unsafe archive entry')
            require((fingerprints[k] if k in fingerprints else sha(read(path/k))) == h,
                    'archive mismatch: ' + k)
    return dict(run=label, mode=mode, period=p, q=q, arm=arm, build=222, parent=PARENT,
                c01_notes=['light/flame and light/lightning remain unobserved'], c01_missing={},
                c01_view_keys=[s['view'] for s in shots], publication_sha256=signature,
                version=app['version'], bundle_build=app['bundle_build'], version_files=cert['versions'],
                package=cert['tag'], source=cert['source'], exe=cert['exe'], signed_exe=cert['signed'],
                lock=cert['lock'], devicePin=sha(cert['pin'].encode()), product=before['product'], os=before['os'],
                osBuild=before['osBuild'], gpu=GPU, identity_source='before+after+lab.rt',
                lab=lab, stream=stream, frames=pictures, hashes=fingerprints, complete_checked=has_receipt)


def validate(path, archive=ARCHIVE, manifest=None):
    """Validate one local RUN directory. Raises on any missing or inconsistent evidence."""
    return intake(path, release(archive, manifest))


def cohort(reports):
    require(reports and (len(reports) == 1 or reports[0]['mode'] == 'base'), 'first run must be base')
    for key in ('run', 'mode'):
        require(len({r[key].casefold() for r in reports}) == len(reports), 'duplicate ' + key)
    base = reports[0]
    groups = {}
    for report in reports:
        for key in ('devicePin', 'product', 'os', 'osBuild', 'gpu', 'lock', 'source', 'exe',
                    'signed_exe', 'arm', 'period', 'q'):
            require(report[key] == base[key], 'mixed cohort: ' + key)
        for key in ('libs', 'post', 'rt'):
            require(report['lab'][key] == base['lab'][key], 'library set differs: ' + key)
        require([f['pose_sha256'] for f in report['frames']] ==
                [f['pose_sha256'] for f in base['frames']], 'camera drift')
        stream = report['stream']
        require(stream['digest_in'] == base['stream']['digest_in'], 'different source stream')
        mode = report['mode']
        group = {'undo':'base', 'reject':'base', 'redo':'move'}.get(mode, mode)
        generation_key = tuple(report['lab'][k] for k in ('resources', 'content', 'seal'))
        pair = generation_key + (stream['digest_out'], report['publication_sha256'])
        require(groups.setdefault(group, pair) == pair, 'inconsistent generation: ' + mode)
    require(len({x[1] for x in groups.values()}) == len(groups), 'stale generation across revisions')
    require(len({x[3] for x in groups.values()}) == len(groups), 'reused stream across revisions')
    require(len({x[4] for x in groups.values()}) == len(groups), 'unchanged published data across edits')
    return dict(schema=1, intake='accepted', scope='archive integrity only',
                comparison='not assessed', runs=reports)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--offline', type=Path, required=True, nargs='+', metavar='RUN')
    parser.add_argument('--archive', type=Path, default=ARCHIVE)
    parser.add_argument('--manifest', type=Path, help='local 222 src.sha256 from assembly')
    args = parser.parse_args()
    try:
        cert = release(args.archive, args.manifest)
        result = cohort([intake(directory, cert) for directory in args.offline])
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError,
            RecursionError, OSError, struct.error, csv.Error, zlib.error) as e:
        print(json.dumps(dict(intake='rejected', reason=str(e)), ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
