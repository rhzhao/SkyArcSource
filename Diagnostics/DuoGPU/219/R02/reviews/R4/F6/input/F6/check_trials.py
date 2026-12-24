"""CPU-only checks for the two independent changes relative to pure A1 split."""
from pathlib import Path
import sys
import check
import patch

def run():
    sys.path.insert(0, str(check.D/'jobs/MSL/R3/M1'))
    import msl219,apply219
    print('M1',check.sha256(Path(msl219.__file__).read_bytes()).hexdigest())
    originals={n:(check.BASE/'A1'/(n+'.metal')).read_text() for n in check.LIBS+['apple','post']}
    for trial in ('zero','lifetime'):
        fn=apply219.load(check.HERE/trial/'patch.py')
        test={}
        for lib,a in originals.items():
            split=fn(a,'split')
            assert split==patch.transform(a,'split')
            b=test[lib]=fn(a)
            if lib not in check.LIBS:
                assert b==a
                continue
            tag='// duo219 F1 on\n'
            for mode,result in [('split',split),('on',b)]:
                orthogonal=fn(tag+a,mode)
                assert orthogonal==tag+result.replace('// duo219 F6 ','// F6 R4 ')
                assert orthogonal.count('// duo219 ')==1
                check.expect_error(fn,tag+tag+a,mode)
            check.stage_guard(b)
            assert b.count('tracer.intersect(')==a.count('tracer.intersect(')
            assert b.count('metal::discard_fragment()')==a.count('metal::discard_fragment()')
            check.expect_error(fn,split)
            check.expect_error(fn,b)
            for other in ('profile','zero','lifetime'):
                check.expect_error(apply219.load(check.HERE/other/'patch.py'),b)
            changed={'air_fs','skin_fs'} if trial=='zero' else {'deck_fs'}
            normalized=b.replace('// duo219 F6 '+('cloud' if trial=='zero' else 'deck')+' on','// duo219 F6 split')
            for name in changed:
                x,y=(patch.block(t,'f6_'+name) for t in (split,b))
                assert x!=y
                normalized=normalized.replace(y,x)
            assert normalized==split
            dep='noise' if trial=='zero' else 'night_air_reflection'
            text=patch.block(a,dep)
            check.expect_error(fn,a.replace(text,text.replace('{','{ ',1)))
            print(trial,lib,check.sha256(b.encode()).hexdigest(), 'isolated, orthogonal marker and dependencies checked')
        warnings=[i for i in msl219.check_texts(originals,test,'on') if i['level']!='INFO']
        chain=[w for w in warnings if w['lib']=='night' and w['level']=='WARN' and w['cat']=='链']
        assert len(chain)==1, warnings
        print(chain)
        warnings.remove(chain[0])
        if trial=='zero':
            expected={(n,k) for n in check.LIBS for k in ('air_fs','skin_fs')}
            assert len(warnings)==len(expected)
            for w in warnings:
                assert w['level']=='WARN' and w['cat']=='采样' and w['msg'].startswith('noise_tex.sample~level 静态路径 49 → 49，非直通 49 → 49，分布 {早退后×4, 条件块+早退后×45} → {早退后×2, 条件块+早退后×47}')
                expected.remove((w['lib'],w['where']))
                print(w)
        else:
            assert not warnings,warnings
        for policy in ('off','on'):
            print(trial,'-ffp-contract='+policy,flush=True)
            check.cpu(originals,test,policy,trial)
if __name__=='__main__':
    run()
