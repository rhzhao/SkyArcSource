"""Independent inverse edit and closure checks, on local candidates only."""
import json
from pathlib import Path
import re
import sys
from textwrap import indent
from assemble import ROOT, LIBS, DIR, PAIRS, A, rows, save, sha, table
from patch import _function as fn
from guard import guard, mutants, reachable

sys.path.insert(0, str(ROOT/'evidence/tools'))
import apply219
import msl219 as m

COMMON = 'inline metal::float4 f1_landscape'
OLD = 'metal::float4 landscape'
FWD = 'inline F1Surface f1_forward'
ENTRY = 'fragment facade_fsOutput facade_fs'
DECL = '    metal::float3 finish = {};\n'
RETURN = '    return F1Surface { metal::float4(c_23, 0.0), false };\n}'
RAW = '    if ((s_22.paint.w >= 47.0) && (s_22.paint.w <= 53.0)) {\n'
MAT = '    if (material_1 >= 32.0) {\n'
FORWARD = ('FS','GR','GM','GB','OR','F')


def no_marker(text):
    return re.sub('^// duo219 F1 [^\\n]+\\n','',text,flags=re.M)


def base_forward(text,key):
    # Invert only the expected group braces. Reject changed nested expressions.
    body = fn(text,FWD)
    for guard_line,expected in [(RAW,key in ('GR','GB','F')), (MAT,key in ('GM','GB','F'))]:
        assert body.count(guard_line) == int(expected)
        if expected:
            first,rest = body.split(guard_line)
            area,end = rest.split('\n    }\n',1)
            assert all(line.startswith('        ') for line in area.splitlines())
            body = first + ''.join(line[4:]+'\n' for line in area.splitlines()) + end
    start = body.index('    float material_1 = metal::rint(s_22.paint.w);\n')
    end = body.index('    metal::float3 _e2526 = n_27;')
    payload = body[body.index('\n',start)+1:end]
    arms = payload.strip('\n').split('\n    }\n')
    assert len(arms) == 4 and arms[-1].endswith('\n    }')
    arms[-1] = arms[-1][:-6]
    if key in ('OR','F'):
        body = body.replace(payload,''.join(arms[i]+'\n    }\n' for i in (2,3,1,0)))
    return body


def check_key(src,key,lib,base,fs):
    old = fn(base,OLD)
    common = fn(src,COMMON) if key!='A' else old
    helper = fn(src,FWD) if key in FORWARD+('UF',) else ''
    forward = key in FORWARD
    redirected = key not in ('A','UC')
    if helper:
        assert base_forward(src,key) == fn(fs,FWD)
        assert helper.endswith(RETURN)
        assert helper.count('return F1Surface { ') == 10
    assert fn(src,OLD) == old
    if key!='A':
        prefix = src.index('struct F1Surface {') if helper else src.index(COMMON+'(\n')
        suffix = src.index(OLD+'(\n')
        body = no_marker(src[:prefix]+src[suffix:])
        assert body.count('= f1_landscape(') == int(redirected)
        assert body.replace('= f1_landscape(', '= landscape(') == base
        assert ('= f1_landscape(_e4, ' in fn(src,ENTRY)) == redirected
        assert re.findall(r'\[\[[^]]+\]\]',src) == re.findall(r'\[\[[^]]+\]\]',base)
        assert src.count('f1_forward(')==int(bool(helper))+int(forward)
    assert 'f1_at_night(' not in src and 'f1_opaque_core(' not in src
    assert fn(src,'bool at_night') == fn(base,'bool at_night')
    assert common.count('at_night()' if lib=='night' else 'at_night(g)') == 1
    normal = fn(src,'metal::float3 district_normal')
    assert normal.index('dfdy(p_36)') < normal.index('dfdx(p_36)')
    stages = ['district_normal(', 'metal::fwidth(', 'at_night(', 'night_scene(', 'flight_sun(',
              'crown_sun(', 'town_sun(', 'building_eclipse(', 'sun_visibility(',
              'if (s_22.part == 7.0) {','if (s_22.part == 3.5) {']
    assert sorted(stages,key=common.index)==stages
    restore = common.replace(COMMON+'(', OLD+'(')
    if forward:
        assert common == fn(fs,COMMON)
        formals = re.sub('<[^>]+>', '', helper.split('\n) {')[0].split('(\n')[1])
        names = [t.split()[-1] for t in formals.split(',')]
        assert names == re.search(r'= f1_forward\(([^)]+)\);',common)[1].split(', ')
        original = base_forward(src,key).split(DECL)[1].split(RETURN)[0]
        original,n = re.subn(r'return F1Surface { (_e\d+), true };',r'return \1;',original)
        assert n == 9
        restore,n = re.subn(r'(?m)^ +const F1Surface valueF1 = f1_forward\(.+\);\n'
                             r' +if \(valueF1.complete\) { return valueF1.color; }\n'
                             r' +c_23 = valueF1.color.xyz;\n',indent(original,' '*32),restore)
        assert n==1
    if forward or key in ('CL','UF'):
        restore = restore.replace(' '*32+DECL,'')
        old_pos = '    float exposed = 1.0;\n'
        restore = restore.replace(old_pos,old_pos+DECL)
    assert restore == old, (key,lib)
    return (lib,key,sha(old),sha(restore),sha(common),sha(helper) if helper else '',int(redirected),
            int(forward),int(RAW in helper),int(MAT in helper),int(key in ('OR','F')),sha(fn(src,'bool at_night')))


def check_period(sources):
    period = []
    for key in DIR:
        for up,lib in (('hardware','daylight'),('hardware','nocturnal'),('daylight','clear_dusk')):
            assert m.specialize(sources[key,up],lib)==sources[key,lib]
        for name in ([OLD] if key=='A' else [COMMON]):
            hw, night = [fn(sources[key,k],name) for k in ('hardware','night')]
            needle = 'bool _e60 = at_night(g);'
            assert hw.count(needle)==1 and hw.replace(needle,'bool _e60 = at_night();')==night
            if key in FORWARD+('UF',):
                assert fn(sources[key,'hardware'],FWD)==fn(sources[key,'night'],FWD)
            period.append((key,name,hw[:hw.index(needle)].count('\n')+1,sha(hw),sha(night),
                           'at_night(g)','at_night()','unchanged per-library predicate',
                           'original' if key=='A' else 'requires independent review'))
    return period


def graph(sources):
    # Every non-hardware form was checked by inverse reconstruction above.
    base = m.Analysis(sources['A','hardware'])
    path_counts = []
    for key in DIR:
        src = sources[key,'hardware']
        candidate = base if key=='A' else m.Analysis(src)
        guard(base,candidate)
        assert base.bindings() == candidate.bindings()
        assert candidate.ray_kernels() == base.ray_kernels()
        profile = candidate.profile('facade_fs')
        assert profile == base.profile('facade_fs')
        routed = reachable(candidate)
        assert ('f1_forward' in routed) == (key in FORWARD)
        assert ('f1_landscape' in routed) == (key not in ('A','UC'))
        for entry in base.unit.entries():
            if entry != 'facade_fs':
                assert base.unit.fns[entry].text == candidate.unit.fns[entry].text
                assert base.profile(entry) == candidate.profile(entry)
        path_counts.extend((key,'hardware',cat,op,mask,count) for (cat,op,mask),count in sorted(profile.items()))
    assert mutants(m,base,sources['FS','hardware'])==8
    return path_counts


def main(emit):
    bases = {lib:(A/(lib+'.metal')).read_text() for lib in LIBS}
    frozen = {lib:(A/(lib+'.metal')).read_text() for lib in m.FROZEN}
    sources = {(k,lib):(ROOT/d/(lib+'.metal')).read_text() for k,d in DIR.items() for lib in LIBS}
    for pair,left,right,_ in PAIRS:
        path = ROOT if pair=='extract' else ROOT/'pairs'/pair
        apply = apply219.load(path/'patch.py')
        for mode,key in [('split',left),('on',right)]:
            generated, issues = apply219.contract(apply,bases,frozen,mode)
            assert not issues and all(generated[lib]==sources[key,lib] for lib in LIBS)
    print('Standalone interfaces, off identity, wrong input, repeat and order rejection:',len(PAIRS),'pairs')
    inverse = [check_key(sources[key,lib],key,lib,bases[lib],sources['FS',lib]) for key in DIR for lib in LIBS]
    period = check_period(sources)
    save('evidence/inverse.csv',table('library key old_sha256 recovered_sha256 common_sha256 declared_forward_sha256 routed called_when_lit raw_guard rounded_guard reordered at_night_sha256',inverse),emit)
    save('evidence/night.csv',table('key function relative_line hardware_sha256 night_sha256 hardware_call night_call comparison release',period),emit)
    print('A recovered',len(inverse),'times, exact three specialization links and night signature only for',len(period),'keys')
    for key in ('FS','CL'):
        stamp = json.loads((ROOT/'evidence'/('m1-'+key.lower()+'.json')).read_text())
        assert stamp['package'] and not any(stamp[k] for k in ('waive','allow_bind','allow_missing','allow_ray_kernel'))
        assert stamp['frozen']==stamp['cand_sha256']=={lib:sha(sources[key,lib]) for lib in LIBS}
        fails = [r for r in stamp['findings'] if r['level']=='FAIL']
        assert len(fails)==1 and fails[0]['lib']=='night' and 'f1_landscape' in fails[0]['msg']
        print(key,'package BLOCKED by M1 R3 night review, no waivers')
    paths = graph(sources)
    save('evidence/closure.csv',table('key library category op flags static_paths',paths),emit)
    print('Hardware graph profiles match, unchanged other entries, 8 negative controls rejected')


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('assertions required')
    main('--emit' in sys.argv)

