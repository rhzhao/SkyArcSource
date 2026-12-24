"""X1 R4 offline specification. No Metal calls, file I/O, timing or RT emulation."""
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

def run(dirs, mode, cap=32, helper=0, active=(1 << W)-1, width=32, same=True,
        origins=None, limits=None, reserve=None, library='daylight', night=False):
    # Inputs represent predicate and predicate-guarded ray records, not AS reads.
    if not same:
        return 'reject', [], None
    if mode=='off':
        return 'A', [], None  # encoder selects A without inspecting a ray
    if len(dirs) != W or mode not in ('identity','U','C'):
        return 'invalid_input', [], None
    ids = [i for i, d in enumerate(dirs) if d is not None]
    upper = len(ids) if reserve is None else reserve
    bypass = (night or library not in ('hardware','daylight','clear_dusk')
              or width != W or active != (1 << W)-1 or helper != 0
              or not 0 <= cap <= W or upper > cap)
    if not 0 <= upper <= W:
        return 'invalid_input', [], None
    origins = [(0.,0.,0.)]*W if origins is None else origins
    limits = [1100.]*W if limits is None else limits
    if len(origins) != W or len(limits) != W:
        return 'invalid_input', [], None
    if any(len(dirs[i]) != 3 or len(origins[i]) != 3 or
           not all(map(isfinite, (*dirs[i], *origins[i], limits[i]))) for i in ids):
        return 'invalid_ray', [], None
    if len(ids) > upper or (not bypass and len(ids) > cap):
        return 'invalid_bound', [], None
    token = [(0x80000000+i, 0xffffffff if i%3 == 0 else 31-i) for i in range(W)]
    ref = [token[i] if i in ids else None for i in range(W)]
    if bypass:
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
    assert run(None,'off')==('A',[],None)
    direct=run(fixture,'C',cap=0)
    assert direct[0]=='direct' and direct[1:]==run(fixture,'identity')[1:]
    for kwargs in (dict(cap=1),dict(cap=0),dict(helper=1<<31),dict(active=0x7fffffff),
                   dict(width=16),dict(width=64),dict(cap=33)):
        assert run(fixture,'C',**kwargs) == direct
    for opt in (dict(night=True),dict(library='nocturnal'),dict(library='night'),
                dict(cap=1,helper=1),dict(mode='off')):
        assert run(None,same=False,**dict({'mode':'C'}, **opt)) == ('reject',[],None)
        assert run(fixture,**dict({'mode':'C'}, **opt)) == (('A',[],None) if opt.get('mode')=='off' else direct)
    assert run(fixture,'C',cap=4,reserve=4)[0]=='invalid_bound'
    assert run(fixture,'C',cap=5,reserve=4)[0]=='invalid_bound'
    assert run(fixture,'C',cap=5,reserve=6)[0]=='direct'
    for x in [float('nan'),float('inf'),-float('inf')]:
        bad = fixture[:]
        bad[1] = (1.,1.,x)
        args = [dict(dirs=bad),dict(origins=[(0.,x,0.)]*32),dict(limits=[x]*32)]
        for arg in args:
            assert run(**dict({'dirs':fixture,'mode':'off'},**arg))==('A',[],None)
            for extra in ({},dict(helper=1),dict(cap=1),dict(night=True),dict(width=16)):
                assert run(**dict({'dirs':fixture,'mode':'C'},**arg,**extra)) == ('invalid_ray',[],None)
    assert run(fixture,'C',reserve=4,helper=1)[0]=='invalid_bound'
    print('PASS off selects A without payload, stale, bypass underbound, 45 invalid-ray cases')
    for n in range(33):
        for trial in range(32):
            d = [None]*32
            for i in rng.sample(range(32), n):
                d[i] = (1.,1.,1.) if not trial else tuple(rng.choice((-1.,1.)) for _ in range(3))
            ref = run(d,'identity')
            for mode in ('identity','U','C'):
                actual = run(d,mode,cap=n)
                assert actual[2] == ref[2]
                if mode != 'C':
                    assert actual[1] == ref[1]
                if n:
                    assert run(d,mode,cap=n-1) == ('direct', *ref[1:])
    print('PASS 1056 masks/key sets x 3 modes, inverse, exact/under capacity, fallback, stale rejection')
    print('No GPU, shader, image or timing evidence.')

# Storage and logical bytes. Traffic examples use full coverage of scan tiles,
# a fractional mean number of rays for the odd native extent, and 45 frames/s.
def ledger(w,h):
    P,Q = w*h,2853*2007
    L = max(w,h,3072)
    mw,mh = [(v*1536+L-1)//L for v in (w,h)]
    M = mw*mh
    tiles = ((w+15)//16)*((h+15)//16)
    table = 4*tiles+12
    R = P/4
    F,A = P,tiles  # pixels in active tiles, number of active tiles
    control = 24+16*A  # args init/read, count RMW and coordinate store/load
    owner = 8*P
    pool = 49*P+owner+table
    hist = 12*P        # depth and stableID, shared across adjacent frames
    fx = 34*P+12*Q+4*M # non-history guides, packed masks, outputs, mirror delta
    common = 11*P+F+2*owner+64*R+control
    print('INPUT',w,h,'M',mw,mh,'tiles',tiles,'metadata B',table,'control B/frame',control)
    sizes = dict(dense=100*P,raw_pull=53*P+table,tagged_pull=pool+4*P,
                 scratch=pool,ring4=4*hist,nonhist=fx,fx_one=fx+2*hist+2,
                 pull_fx_one=pool+fx+2*hist+2,
                 masks_extra=2*P,albedo_extra=8*P,motion_extra=4*P)
    sizes.update({'M'+str(n): n*pool+3*fx+4*hist+2 for n in (3,2,1)})
    # old and new allocations comparable only for the same slot count.
    old_color=4*P+(4*Q if P!=Q else 0)
    for n in (3,2,1):
        total=sizes['M'+str(n)]
        sizes['overlap'+str(n)]=2*total
        sizes['color_adjusted'+str(n)]=total-old_color
    sizes['baseline_color_credit']=old_color
    rates = dict(sky_motion_load_store=8*P,extra_depth_id_taps=36*P,
                 fx_4tap=132*P+24*Q+8*M+4,
                 combined_mrt=common+32*P+(132+8-4)*P+24*Q+8*M+4,
                 dense=80*P+192*R,raw_mrt=43*P+64*R,
                 mrt=common+32*P,rog1=common+32*R,rog15=common+48*R,
                 fx=96*P+24*Q+8*M+4,mask_extra=4*P,
                 scatter2_extra=16*R,scatter4_extra=48*R)
    assert sizes['M3']-sizes['M2']==sizes['M2']-sizes['M1']==pool
    assert sizes['pull_fx_one']==(57+34+24)*P+12*Q+4*M+table+2
    assert rates['mrt']-rates['rog1']==32*(P-R)
    assert rates['combined_mrt']==rates['mrt']+rates['fx_4tap']+4*P
    for k,v in sizes.items():
        print(f'  {k}: {v} B = {v/2**20:.2f} MiB')
    for k,v in rates.items():
        print(f'  {k}: {v:.0f} B/frame = {v*45/1e9:.3f} GB/s')

if __name__ == '__main__':
    cases()
    ledger(1536,1081)
    ledger(2853,2007)
