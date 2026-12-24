"""Run via python3 -B check.py from the task folder. No GPU or work-tree writes."""
from pathlib import Path
from hashlib import sha256
import re
import patch
import audit


def reject(call, *args):
    try:
        call(*args)
    except ValueError:
        return
    raise AssertionError('invalid input accepted')


def check_sources():
    baseline = patch.BASE / 'baseline'
    original = (baseline / 'src218/graphics/src/apple/trace.rs').read_text()
    host = patch.trace_source(original)
    assert host.index('gb219::build(soup, total)') < host.index('Rays::build_buffer(d, q, gate, points, total)')
    assert host.count('gb219::build') == 1 and host.count('concatenate(') == 2
    assert 'self.surfaces.length() as u32' in host
    reject(patch.trace_source, host)
    reject(patch.apply, baseline / 'src218')
    Path('tmp/trace.rs').write_text(host)
    Path('tmp/gb219.rs').write_text(Path('gb219.rs').read_text())
    build = host[host.index('        let points = concatenate('):host.index('        drop(marks);') + len('        drop(marks);')]
    concat = host[host.index('fn concatenate<T:'):host.index('/// Triangle budget from')]
    stub = Path('host_fixture.rs').read_text()
    Path('tmp/host.rs').write_text(stub.replace('        // INSERT_BUILD',build).replace('// INSERT_CONCAT',concat))
    print('host SHA256', sha256(host.encode()).hexdigest())
    assert sha256(original.encode()).hexdigest() == patch.TRACE
    programs = set()
    for file in sorted((baseline / 'A1').glob('*.metal')):
        src = file.read_text()
        assert patch.transform(src, 'off') == src
        if file.stem in ('apple', 'post'):
            reject(patch.transform, src)
            continue
        guard = '    if (distance < closest || (distance == closest && candidate < index)) {'
        end = 'CityHit city_ray('
        start = '__attribute__((noinline)) metal::float2 reflectedHit('
        orig = src[src.index(start):src.index('metal::float4 material(')]
        for mode in ('split', 'on'):
            out = patch.transform(src, mode)
            assert out == patch.transform(src, mode)
            assert out.startswith(src[:src.index(start)]) and out.endswith(src[src.index(end):])
            assert re.findall(r'\[\[.*?\]\]', src) == re.findall(r'\[\[.*?\]\]', out)
            assert ('gb219Proposal(' in out) == (mode == 'on')
            f = out[out.index(start):out.index('metal::float4 material(')]
            assert guard in f and 'query.commit' not in f and f.count('return ') == 2
            # The full opaque hit, bounded query, winner order and return must
            # remain an exact subsequence after removing new diagnostics.
            body = orig[orig.index('    using namespace'):].splitlines()
            curr = iter(f.splitlines())
            assert all(any(candidate == line for candidate in curr) for line in body)
            assert f.count('query.reset(') == 1 and f.count('query.next()') == 1
            reject(patch.transform, out)
            print(file.stem, mode, sha256(out.encode()).hexdigest())
        reject(patch.transform, src + ' ')
        reject(patch.transform, src, 'skip')
        on = patch.replay_source(src)
        off = patch.replay_source(src, 'off')
        assert orig in off and 'gb219Proposal' not in off
        assert 'gb219Proposal' in on and 'gb219Replay' in on
        assert '[[buffer(20)]]' in on and 'lane >= sizes.count' in on
        programs.add((off,on))
    assert len(programs) == 1 and len(patch.SOURCES) == 5
    a,b = programs.pop()
    Path('tmp/replay-A.metal').write_text(a)
    Path('tmp/replay-GB.metal').write_text(b)
    print('PASS 5 libraries / binding list / full original traversal in order / reject drift, repeats and invalid target')


def check_audit():
    m = audit.MISS
    def pair(*rows):
        return (b''.join(audit.ROW.pack(*r) for r in rows),
                b''.join(audit.ROW.pack(0,0,0,0,*r[4:]) for r in rows))
    six = 0x40c00000
    rows = [(m,0,m,0,m,six,0,0),
            (2,six,m,5,2,six,356,1),
            (3,six,0,12,0,six,457,2),
            (4,six,m,6,4,six,456,3)]
    print('synthetic decoder', audit.audit(*pair(*rows),5))
    for row in [(3,six,0,13,0,six,457,0), # same-distance foreign winner
                (1,six,2,6,1,six,356,0),  # foreign loser
                (1,six,m,21,1,six-1,356,0), # same-ID distance changed
                (1,six,m,0,1,six,356,0), # no mask
                (1,six,m,7,1,six,356,0), # reserved
                (1,six,m,4,1,six,356,1)]: # incomplete ordering
        reject(audit.audit,*pair(row),5)
    raw,ref = pair(*rows)
    reject(audit.audit,raw,raw,5)
    reject(audit.audit,raw,ref[:-1],5)
    reject(audit.audit,raw,ref[:-8]+bytes(8),5)
    print('PASS diagnostic decoder / foreign winner and loser / same-ID t bits / table / paired reference')


if __name__ == '__main__':
    check_sources()
    check_audit()
