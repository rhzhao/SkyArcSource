"""Account for static RT path-count warnings in memory, never emit probe libraries."""
from pathlib import Path
import sys
from verify import module,check,fn
import patch


def omit_shadow(text):
    # The water-only and glass reflection calls pass shadow=false. Removing the
    # two shadow-only calls here is for attribution, never production.
    body=patch._body(fn(text,'city_query'),'if (shadow) {')
    check(body.count('nativeAny(')==1 and body.count('nativeHit(')==1,'shadow calls')
    return patch._replace(text,body,'\n    ')


def main(base,tool):
    sources=patch.frozen(base)
    m1=module(tool)
    for lib in patch.LIBS:
        a=sources[lib]
        b=patch.transform_deferred(a)
        check('limit_3, false, g,' in fn(a,'city_ray'),'city_ray shadow flag')
        check(a.count(' = water_radiance(')==2,'lake and river call sites')
        check(fn(a,'city_query')==fn(b,'city_query'),'unchanged city query')
        raw=[r for r in m1.check(a,b,'on',lib) if r['level']!='INFO']
        stripped=[r for r in m1.check(omit_shadow(a),omit_shadow(b),'on',lib) if r['level']!='INFO']
        print(lib,len(raw),'findings in original comparison;',len(stripped),'after omitting shadow-only subgraph from both inputs')
        check(not stripped,'unexplained call graph changes')
        check(all(r['level']=='WARN' and r['cat']=='求交' for r in raw),'unexpected M1 finding')


if __name__=='__main__':
    main(*sys.argv[1:])
