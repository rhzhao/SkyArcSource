"""X1 R2 offline specification. No Metal calls, file I/O, timing or RT emulation."""
from math import isfinite
from random import Random

W = 32
STAGES = [(k, 1 << j) for k in (2, 4, 8, 16, 32)
          for j in reversed(range(k.bit_length() - 1))]
assert len(STAGES) == 15

def bucket(d):
    if not all(map(isfinite, d)):
        return 8
    return sum((x < 0) << i for i, x in enumerate(d))

def permute(keys):
    """(key, original lane) including distinct inactive suffix. Save pair swaps."""
    a = [(key, i) for i, key in enumerate(keys)]
    masks = []
    for k, j in STAGES:
        b = a[:]
        mask = 0
        for i in range(W):
            peer = i ^ j
            low = ((i & k) == 0) == ((i & j) == 0)
            if (a[peer] < a[i]) == low:
                b[i] = a[peer]
                mask |= 1 << i
        assert all(((mask >> i) ^ (mask >> (i ^ j))) & 1 == 0 for i in range(W))
        a = b
        masks.append((j, mask))
    return [i for _, i in a], masks

def restore(values, masks):
    for j, mask in reversed(masks):
        values = [values[i ^ j] if (mask >> i) & 1 else values[i] for i in range(W)]
    return values

def run(dirs, mode, cap=32, helper=0, active=(1 << W)-1, width=32, same=True):
    # None is a participating lane without a ray. Stub result is an opaque bit tuple.
    ids = [i for i, d in enumerate(dirs) if d is not None]
    token = [(0x80000000+i, 0xffffffff if i%3 == 0 else 31-i) for i in range(W)]
    ref = [token[i] if i in ids else None for i in range(W)]
    if not same:
        return 'reject', [], None
    if (mode == 'off' or width != W or active != (1 << W)-1 or helper
            or not 0 <= cap <= W or len(ids) > cap
            or any(bucket(dirs[i]) == 8 for i in ids)):
        return 'direct', ids, ref
    assert mode in ('identity', 'U', 'C')
    keys = [0 if mode == 'identity' else 9 if d is None else
            0 if mode == 'U' else bucket(d) for d in dirs]
    src, masks = permute(keys)
    assert src == sorted(range(W), key=keys.__getitem__)
    assert sorted(src) == list(range(W))
    pos = restore(list(range(W)), masks)
    assert all(pos[src[k]] == k and src[pos[k]] == k for k in range(W))
    order = [i for i in src if i in ids]
    assert sorted(order) == ids
    returned = restore([ref[i] for i in src], masks)
    assert returned == ref
    return mode, order, returned

def cases():
    rng = Random(218)
    assert bucket((-0., 0., -0.)) == 0
    assert bucket((float('nan'), 1., 0.)) == 8
    assert bucket((float('inf'), 1., 0.)) == 8
    fixture = [None]*32
    for i, d in [(1, (-1.,0.,0.)), (4, (0.,0.,1.)), (8, (-1.,0.,0.)),
                 (17, (1.,-1.,0.)), (31, (-0.,0.,1.))]:
        fixture[i] = d
    assert run(fixture,'C')[1] == [4,31,1,8,17]
    assert run(fixture,'U')[1] == [1,4,8,17,31]
    print('fixture U, C:', run(fixture,'U')[1], run(fixture,'C')[1])
    for kwargs in (dict(cap=1),dict(cap=0),dict(helper=1<<31),dict(active=0x7fffffff),
                   dict(width=16),dict(width=64),dict(cap=33)):
        assert run(fixture,'C',**kwargs) == run(fixture,'off')
    for x in [float('nan'),float('inf'),-float('inf')]:
        bad = fixture[:]
        bad[1] = (1.,1.,x)
        assert run(bad,'C') == run(bad,'off')
    assert run(fixture,'C',same=False)[0] == 'reject'
    for n in range(33):
        for trial in range(32):
            d = [None]*32
            for i in rng.sample(range(32), n):
                d[i] = (1.,1.,1.) if not trial else tuple(rng.choice((-1.,1.)) for _ in range(3))
            ref = run(d,'off')
            for mode in ('identity','U','C'):
                actual = run(d,mode,cap=n)
                assert actual[2] == ref[2]
                if mode != 'C':
                    assert actual[1] == ref[1]
                if n:
                    assert run(d,mode,cap=n-1) == ref
    print('PASS 1056 masks/key sets x 3 modes, inverse, exact/under capacity, fallback, stale rejection')
    print('No GPU, shader, image or timing evidence.')

def budget(w,h):
    P, Q = w*h, 2853*2007
    L = max(w,h,3072)
    mw,mh = [(v*1536+L-1)//L for v in (w,h)]
    M = mw*mh
    R = P/4
    fx = 56*P+12*Q+4*M+2
    dense = 96*P+4*P
    print('I',w,h,'mirror',mw,mh,'scale',round(2853/w,7),round(2007/h,7))
    print('MiB mirror+, dense+Z, FX, sum, triple, dark+:',
          *(round(n/2**20,2) for n in (4*M,dense,fx,dense+fx,3*(dense+fx),8*P)))
    print('GB/s mirror+, dense, FX, dark+:',
          *(round(n*45/1e9,2) for n in (8*M,80*P+192*R,92*P+24*Q+8*M,16*P)))

if __name__ == '__main__':
    cases()
    budget(1536,1081)
    budget(2853,2007)
