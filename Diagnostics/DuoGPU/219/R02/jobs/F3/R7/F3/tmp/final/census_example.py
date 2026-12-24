"""Small synthetic census only. No observations from the game."""
from dataclasses import replace
import json
import mirror
from test_payload import fixture,twins,digest,load_words


def example():
    gp,c,t = fixture()
    tab = twins()
    rows = tab.rows(t).copy()
    f = rows.view("<f4")
    # 1 is rejected by w. 4 has the same w but another RGB. 2 is close to
    # 37/63, 3 is exactly at the excluded relative threshold.
    f[:,0] = .125
    f[[37,63],0] = .25
    f[2,0] = .25*(1-2**-11)
    f[3,0] = .25*(1-2**-10)
    f[4,3] = 0
    f[4,0] = .5
    for i in range(5,63):
        if i!=37:
            f[i,3] = 360703+i
    tab = replace(tab,table=rows.tobytes())
    t = replace(t,table=digest(tab.table))
    results = []
    for arm in ("late_control","late_rgb","simd_coalesce"):
        planes = gp,c,*load_words(arm)
        results.append(mirror.twin_census(t,tab,planes,arm,
                       groups=((1,),(5,6)) if arm=="simd_coalesce" else ()))
    return dict(synthetic=True,real_frames=0,snapshot=t.snapshot,table=t.table,results=results)


if __name__=="__main__":
    print(json.dumps(example(),indent=2))
