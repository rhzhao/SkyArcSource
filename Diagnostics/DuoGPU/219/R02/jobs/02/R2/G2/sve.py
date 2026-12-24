"""Explicit J02-02 assembly. No host, shared arm, code imports or startup hooks."""
from hashlib import sha256
import json
from pathlib import Path

MANIFEST = '718051342594568d161511f7adcec22e26746465458429fba546115b6264037c'


def metadata():
    blob = Path(__file__).with_name('inputs.json').read_bytes()
    if sha256(blob).hexdigest() != MANIFEST:
        raise ValueError('input delta digest mismatch')
    return json.loads(blob)


def source(base: str, arm: str) -> str:
    """Reconstruct from the exact same frozen source. Verify before and after."""
    db = metadata()
    record = db['lib'].get(sha256(base.encode()).hexdigest())
    if not record or arm not in ('G', 'M3', 'A-E', 'A-C', 'G-E', 'G-C'):
        raise ValueError('unregistered library or independent arm')
    lines = base.splitlines(keepends=True)
    for i, j, key in reversed(record[arm]['edits']):
        lines[i:j] = [db['chunks'][key]]
    out = ''.join(lines)
    if sha256(out.encode()).hexdigest() != record[arm]['sha']:
        raise ValueError('reconstruction failed')
    return out


def diagnostic(src: str, target_arm: str, payload='M5-ID') -> str:
    """G3's exact GP-only adapter, pinned for G1/M5 without external imports."""
    if target_arm not in ('A', 'G') or payload not in ('M5-ID','G3-MAT'):
        raise ValueError('require explicit A or G and E or C payload')
    return source(src, target_arm + ('-E' if payload == 'M5-ID' else '-C'))


def transform(base: str, target: str, arm: str) -> str:
    if arm not in ('G','M3') or target != source(base, arm):
        raise ValueError('SVE requires the pinned G or M3 with no additional experiments')
    if arm == 'G':
        start = 'Bounce g3_glass_ray('
        p = 'city'
        old = '''            float tag = material(city.y, surfaceColors, _buffer_sizes).w;
            if (!(tag < 0.5) && (city.x < limit_6)) {'''
    else:
        start = 'M3SceneHit m3_scene_hit('
        p = '_e39'
        old = '''            metal::float4 _e44 = material(_e39.y, surfaceColors, _buffer_sizes);
            if (!(_e44.w < 0.5) && (_e39.x < limit_6)) {'''
    if target.count(start) != 1:
        raise ValueError('SVE entry drift')
    i = target.index(start)
    j = target.index('\n}', i)
    body = target[i:j]
    if body.count(old) != 1:
        raise ValueError('SVE material gate drift')
    # The exact original comparator also handles unknown/nonfinite tags.
    new = f'''            if ((g2KnownValid(static_cast<uint>({p}.y), surfaceColors, _buffer_sizes.size15) ||
                 !(material({p}.y, surfaceColors, _buffer_sizes).w < 0.5)) &&
                ({p}.x < limit_6)) {{'''
    helper = Path(__file__).with_name('sve219.metal').read_text()
    return target[:i] + helper + '\n' + body.replace(old,new) + target[j:]
