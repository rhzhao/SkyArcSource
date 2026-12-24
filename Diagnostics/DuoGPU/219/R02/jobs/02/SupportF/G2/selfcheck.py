"""Standalone provenance, single-edit replay and rejection checks. No device SDK."""
from difflib import unified_diff
import json
from patch import A1, ROOT, digest, registry, require, apply, transform, source
from controls import edit
from cases import cases
from reuse import examine


def rejects(fn,*args):
    try:
        fn(*args)
    except ValueError:
        return
    raise ValueError('unchecked drift: '+fn.__name__)


def check():
    require(apply(None)==[],'host write')
    libs=registry()['libraries']
    files=sorted(A1.glob('*.metal'))
    require(len(files)==7,'seven sources')
    for p in files:
        a=p.read_bytes().decode()
        for mode in ('off','split','on'):
            require(a==transform(a,mode),'production change')
            rejects(transform,a+' ',mode)
        rejects(transform,a,'unknown')
        if p.stem not in libs:
            rejects(source,a,'F')
            continue
        for arm in ('FS','F'):
            s=source(a,arm)
            rejects(source,s,arm)
            rejects(source,a+' ',arm)
            rejects(source,a,'JF1')
    evidence=json.loads((ROOT/'evidence.json').read_text())
    cases_by_id={(r['library'],r['arm'],r['case']):r for r in evidence['results']}
    require(len(cases_by_id)==len(evidence['results']),'duplicate reports')
    delta=[]
    for lib in libs:
        a=(A1/(lib+'.metal')).read_text()
        for arm in ('FS','F'):
            s=source(a,arm)
            for c in cases(arm,lib):
                r=cases_by_id.pop((lib,arm,c.code))
                mutated,line=edit(s,c)
                require(digest(mutated)==r['mutant_sha'] and line==r['line'] and digest(s)==r['source_sha'],
                        'source replay failed')
                if lib=='clear_dusk' and c.code=='M1':
                    delta.extend(unified_diff(s.splitlines(True),mutated.splitlines(True),
                        '221/'+arm+'/'+lib+'.metal','NEVER_INSTALL/'+arm+'/'+lib+'.metal',n=1))
    require(not cases_by_id,'unreplayed records')
    require((ROOT/'minimal.diff').read_text()==''.join(delta),'negative example diff drift')
    a=(A1/'clear_dusk.metal').read_text()
    for arm in ('FS','F'):
        s=source(a,arm)
        def verdict(t):
            return examine('clear_dusk',arm,digest(s),t)['verdict']
        rejects(examine,'clear_dusk',arm,'0'*64,s)
        require(verdict(s)=='NO_COUNTEREXAMPLE_IN_SCOPE','parent self-comparison')
        require(verdict(s+' ')=='REVIEW_REQUIRED','unrecognized draft accepted')
        require(verdict(s.replace('float material_1 = metal::rint','float material_1 = metal::floor'))=='REVIEW_REQUIRED',
                'unsupported rint reinterpretation')
        for code,expected in [('M1','CPU_WITNESS'),('D2','STATIC_REJECT'),('L5','CPU_WITNESS')]:
            c=next(x for x in cases(arm,'clear_dusk') if x.code==code)
            require(verdict(edit(s,c)[0])==expected,'wrong single-edit decision')
    print('PASS 7x3 unchanged / drift and variant identity / every negative edit and minimal diff replayed')
    print('PASS parent mismatch, unknown syntax, sampled-only outcome, actual M1 D2 L5 edits')


if __name__=='__main__':
    check()
