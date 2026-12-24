from forge import *
sys.path.insert(0,str(T/'jobs/F1/R2/F1'))
from verify import Flow, cases, around
def check(round):
    stats={}
    for lib in ('daylight','clear_dusk','hardware','nocturnal','night'):
        name=lib+'.metal'
        ref=(H/'baseline/A1'/name).read_text() if round==1 else (P/'R1'/name).read_text()
        revised=(P/f'R{round}'/name).read_text()
        a,b=Flow(ref,'a' if round==1 else 'split'),Flow(revised,'split' if round==1 else 'on')
        count=mutants=0
        for args in cases(lib):
            assert a.shade(**args)==b.shade(**args),args
            count+=1
        if lib not in ('night','nocturnal'):
            mods=[('n_27 = -(_e50);','n_27 = _e50;',dict(raw=57.,flip=True)),
                  ('(s_22.paint.w == 46.0)','(material_1 == 46.0)',dict(raw=around(46.)[0]))]
            if round==2:mods+=[('if (material_1 >= 32.0) {','if (material_1 > 32.0) {',dict(raw=32.)),('(s_22.paint.w >= 47.0)','(s_22.paint.w > 47.0)',dict(raw=47.))]
            for old,new,args in mods:
                altered=Flow(revised.replace(old,new),b.kind)
                assert a.shade(**args)!=altered.shade(**args),(lib,old)
                mutants+=1
        print(name,count,mutants,flush=True)
        stats[lib]=dict(symbolic=count,negatives=mutants)
    (P/f'R{round}'/'flow.json').write_text(json.dumps(stats,indent=2))
check(int(sys.argv[1]))
