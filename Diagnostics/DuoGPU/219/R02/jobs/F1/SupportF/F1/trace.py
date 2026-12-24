"""Small CPU comparisons of branch selection and ordered symbolic expressions."""
from collections import Counter
from flow_check import Flow, around
from assemble import ROOT, DIR, LIBS, save, table
import sys


def cases(lib):
    if lib in ('night','nocturnal'):
        for n in range(69):
            yield dict(raw=float(n),night=True,mirror=bool(n%2),airport=n in (46,48))
        return
    gain = 1. if lib=='daylight' else .24
    for n in range(69):
        yield dict(raw=float(n),gain=gain,mirror=bool(n%2),rt=float(n%2),blocked=n%3==1)
    for n in (31.,31.5,32.,32.5,33.,34.,35.,36.5,37.,38.,45.,46.,47.,48.,49.,51.,52.,
              53.,53.5,53.9,54.,60.,60.1,60.5,62.5,63.,63.5,64.,64.5):
        for raw in around(n):
            yield dict(raw=raw,gain=gain,wet=2.,flip=True)
    for n in (0.,6.,32.,33.,38.,40.,45.,46.,47.,48.,57.,61.,64.,67.):
        for i,d in enumerate((619.99,620.,620.01,2249.99,2250.,2399.99,2400.,2400.01,3249.99,3250.,3250.01)):
            yield dict(raw=n,distance=d,rt=1.,mirror=i%3==0,blocked=i%4==2,gain=gain,
                       normal=((.6,.1,-.6),(.41,.85,.58),(.41,.85001,.58),(0.,-1.,0.))[i%4])
    for n in (1.,2.,3.,4.,5.):
        for mask in around(.025):
            yield dict(raw=n,mask=mask,normal=(.7,-.01,.7),gain=gain)
    if lib == 'hardware':
        for n in (-0.,-1.,-128.,127.,float('inf'),float('-inf'),float('nan')):
            yield dict(raw=n)
        for n in (0.,6.,31.,32.,33.,46.,47.,48.,53.,57.,61.,64.):
            for light in (dict(night=True),dict(no_sun=True),dict(gain=1.)):
                for mirror in (True,False):
                    yield dict(raw=n,mirror=mirror,water=True,**light)


def kind(key):
    if key in ('A','UC'):
        return 'a'
    if key in ('CO','CL','UF'):
        return 'clone'
    return 'forward'


def main(emit):
    summary, examples, caught = [], [], []
    for lib in LIBS:
        src = {k:(ROOT/d/(lib+'.metal')).read_text() for k,d in DIR.items()}
        flows = {key:Flow(code,kind(key)) for key,code in src.items()}
        counts = {k:Counter() for k in flows}
        ref = flows['A']
        for i,args in enumerate(cases(lib)):
            target = ref.shade(**args)
            assert [t[0] for t in target[1][:2]] == ['district_normal','metal::fwidth']
            assert [t[0] for t in target[1][-2:]] == ['fog','tonemap']
            for key,f in flows.items():
                if key != 'A':
                    assert f.shade(**args) == target, (key,lib,args)
                assert f.leaf == ref.leaf
                assert [x for x in f.calls if x!='f1_forward'] == ref.calls
                assert f.calls.count('f1_forward') == int(kind(key)=='forward' and f.leaf!='night')
                assert f.visits.count('rint') == ref.visits.count('rint')
                if key in ('UC','CO','CL','UF','FS'):
                    assert f.visits == ref.visits
                c = counts[key]
                c['all'] += 1
                c['night'] += f.leaf=='night'
                c['mirror'] += args.get('mirror',False)
                c['forward'] += 'f1_forward' in f.calls
                c['changed_visit'] += ref.visits != f.visits
                c['glass'] += any(x[0]=='facade_glass' for x in target[1])
                c['lit_water'] += any(x[0]=='water_radiance' for x in target[1])
        for key,c in counts.items():
            if lib not in ('nocturnal','night'):
                assert (c['changed_visit'] > 0) == (key in ('GR','GM','GB','OR','F'))
                assert c['glass'] > 0
            else:
                assert c['all']==c['night'] and not c['forward'] and not c['changed_visit']
            summary.append((lib,key,*[c[k] for k in 'all night mirror forward changed_visit glass lit_water'.split()],0,0,0))
        if lib in ('hardware','clear_dusk','daylight'):
            for k,old,bad,args in (
                    ('GR','(s_22.paint.w >= 47.0)','(s_22.paint.w > 47.0)',dict(raw=47.)),
                    ('GR','(s_22.paint.w <= 53.0)','(s_22.paint.w < 53.0)',dict(raw=53.)),
                    ('GM','if (material_1 >= 32.0)','if (material_1 > 32.0)',dict(raw=32.)),
                    ('GM','if (material_1 >= 32.0)','if (s_22.paint.w >= 32.0)',dict(raw=31.5)),
                    ('CL','(metal::abs(n_13.x) > metal::abs(n_13.z))',
                     '(metal::abs(n_13.x) >= metal::abs(n_13.z))',dict(raw=40.,normal=(.6,.1,-.6))),
                    ('CL','(s_22.paint.w == 46.0)','(material_1 == 46.0)',dict(raw=around(46.)[0])),
                    ('CL','(n_12.y > 0.85)','(n_12.y >= 0.85)',dict(raw=6.,normal=(.4,.85,.1))),
                    ('FS','n_27 = -(_e50);','n_27 = _e50;',dict(raw=57.,flip=True)),
                    ('UF','p_42.xz * 13.0','p_42.xz * 12.0',dict(raw=48.))):
                edited = Flow(src[k].replace(old,bad),kind(k))
                args['gain'] = 1. if lib=='daylight' else .24
                assert ref.shade(**args) != edited.shade(**args), (k,lib,old,args)
                caught.append((lib,k,old,bad,repr(args),ref.leaf,edited.leaf,'ordered expressions or calls differ'))
        if lib in ('hardware','clear_dusk','daylight','night'):
            for raw in (0.,6.,31.5,32.,33.,34.,35.,38.,40.,45.,46.,47.,48.,49.,51.,52.,53.,53.5,57.,61.,63.,64.,67.):
                for key,f in flows.items():
                    f.shade(raw,night=lib=='night',gain=1. if lib=='daylight' else .24)
                    examples.append((lib,key,raw,kind(key),f.leaf,'f1_forward' in f.calls,' '.join(f.visits)))
        print(lib,'cases',counts['A']['all'],'x',len(flows),'keys')
    save('evidence/flow.csv',table('library key cases night mirror forward changed_visits window_samples lit_water mismatched_leaf mismatched_expression mismatched_trace',summary),emit)
    save('evidence/paths.csv',table('library key raw body selected_leaf called_forward visited_in_order',examples),emit)
    save('evidence/mutations.csv',table('library key original mutation input expected_leaf mutated_leaf caught_by',caught),emit)
    print('Comparisons against A',sum(x[2] for x in summary if x[1]!='A'),'negative controls detected',len(caught))
    print('No evaluation of floating-point shading, interpolation, GPU or timings.')


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('assertions required')
    main('--emit' in sys.argv)

