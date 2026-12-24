"""Static adverse-case probe. In-memory copies only, no writes or compilation."""
import bridge as b
import runpy

cases = {
    'RA': ('tint_3.x) * _e279;', 'tint_3.x) * _e276;'),
    'RB': ('h = _e52 + _e73;', 'h = _e52 + _e52;')
}
def must_reject(fn,*args):
    try:
        fn(*args)
    except ValueError as exc:
        return str(exc)
    raise RuntimeError(f'guard failed {fn.__name__}')

for profile in ('B','T'):
    src=b.load(profile)
    print(profile,'as B3',must_reject(b.load,'B3',b.BASES[profile][0],b.BASES[profile][1]))
    print(profile,'invalid pin',must_reject(b.load,'B3',b.BASES[profile][0],'0'*64))
    for arm,(before,after) in cases.items():
        patch=b.K/arm/'patch.py'
        b.check(b.sha(patch.read_bytes())==b.PATCHES[arm],'patch drift')
        apply=runpy.run_path(str(patch))['apply']
        for name in b.ACTIVE:
            old=src[name].decode()
            b.check(old.count(before)==1, 'negative fixture drift')
            bad=old.replace(before,after)
            b.check(apply(bad)==apply(old), 'upstream patch guard changed')
            print(profile,arm,name,'mutation masked by bare apply; guarded:',must_reject(b.windows,bad,name,profile))
    s=src['clear_dusk.metal'].decode()
    bad=s.replace('float _e276 = 0.24f;', 'float _e276 = 0.22f;')
    b.check(bad!=s,'clear fixture drift')
    print(profile,'clear',must_reject(b.verify,{**src,'clear_dusk.metal':bad.encode()},profile))
    bad=s.replace('return v_13 * v_13;', 'return v_13;')
    b.check(bad!=s,'sq fixture drift')
    print(profile,'sq',must_reject(b.windows,bad,'clear_dusk.metal',profile))
print('PASS')
