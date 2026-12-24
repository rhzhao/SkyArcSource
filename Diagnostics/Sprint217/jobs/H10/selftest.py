from pathlib import Path
from collections import Counter
from patch import B, digest, apply
root = Path(__file__).resolve().parents[2]/"proof/M03stable"
for lib, h in B.items():
    path = root/(lib+".metal")
    s = path.read_bytes().decode()
    t = apply(s)
    assert t != s and h == digest(s) and t == apply(s)
    assert Counter(t.splitlines(True)) == Counter(s.splitlines(True))
    x, y = s.splitlines(True), t.splitlines(True)
    for fn, start, size in [('Crag crag_core(',5,22),('metal::float4 terra_ridge(',14,8)]:
        a = x.index(fn+'\n') + start
        assert Counter(x[a:a+size]) == Counter(y[a:a+size])
        y[a:a+size] = x[a:a+size]
    assert ''.join(y)==s
    for invalid in [t, s+' ', s+s]:
        try: apply(invalid)
        except ValueError: pass
        else: raise AssertionError('accepted invalid input')
    print(path, h, digest(t), "PASS")
