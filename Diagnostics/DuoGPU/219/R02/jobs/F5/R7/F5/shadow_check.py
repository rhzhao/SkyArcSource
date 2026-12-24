"""Recheck every released variant, and M3 in isolation. No stored probe libraries."""
import sys
from pinned import load
from verify import check, fn
import patch


def omit_shadow(src):
    body = patch._body(fn(src,'city_query'),'if (shadow) {')
    check(body.count('nativeAny(')==body.count('nativeHit(')==1,'shadow calls')
    return patch._replace(src,body,'\n    ')


def main(base,m1path,m3path):
    inputs=patch.frozen(base)
    m1=load('M1',m1path)
    m3=load('M3',m3path)
    for lib in patch.LIBS:
        a=inputs[lib]
        check('limit_3, false, g,' in fn(a,'city_ray'),'city_ray shadow flag')
        check(a.count(' = water_radiance(')==2,'lake and river call sites')
        for arm,render in [*patch.ARMS.items(),('M3-alone',m3.transform)]:
            for mode in ('split','on'):
                b=render(a,mode)
                check(fn(a,'city_query')==fn(b,'city_query'),'unchanged city query')
                def analyze(x,y):
                    rows=m1.check(x,y,mode,lib)
                    check(not any(r['level']=='FAIL' for r in rows),str(rows[:2]))
                    return [r for r in rows if r['level']=='WARN' and r['cat']=='求交']
                raw=analyze(a,b)
                stripped=analyze(omit_shadow(a),omit_shadow(b))
                print(lib,arm,mode,'RT warnings raw',len(raw),'without shadow-only calls',len(stripped),flush=True)
                check(not stripped and (not raw or (arm=='M3-alone' and mode=='on')),'RT path drift')


if __name__=='__main__':
    main(*sys.argv[1:])
