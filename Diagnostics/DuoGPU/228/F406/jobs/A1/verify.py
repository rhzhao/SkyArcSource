"""A1 offline checks. Evaluate only the pinned F/R3 MSL subset, never arbitrary input."""
import ast
from collections import Counter
import difflib
import hashlib
import json
import math
from pathlib import Path
import re
import struct
from candidate import transform

ROOT = Path(__file__).resolve().parent
OLD = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown')
F = OLD/'R2'
B = OLD/'R3'
HOT = (0., 40., 46., 48.)
def sha(s): return hashlib.sha256(s.encode()).hexdigest()

def fn(s, name):
    start = re.search(r'(?m)^(?:inline )?[\w:]+ '+name+r'\(\n',s).start()
    return s[start:s.index('\n}', start)+2]

def spec(s, name):
    header, body = fn(s,name).split(') {\n',1)
    args = re.findall(r'\b(\w+)\s*(?:,|$)',re.sub(r'<[^>]*>','',header.split('(',1)[1].strip()))
    return args, body[:-2]

def lines(body):
    # Turn else-if into an ordinary nested choice, and expose the single
    # inline return in the caller. The generated MSL subset is line oriented.
    body=body.replace('if (valueF1.complete) { return valueF1.color; }',
                      'if (valueF1.complete) {\nreturn valueF1.color;\n}')
    n=body.count('} else if (')
    if n:
        body=body.replace('} else if (','} else {\nif (').replace('\n    if (landing_1) {',
            '\n'+'}\n'*n+'    if (landing_1) {')
    return [ln.strip() for ln in body.replace('} else {','}\nelse {').splitlines() if ln.strip()]

def choose(condition, env, raw, ny):
    v = {'s_22.part':3.5,'s_22.paint.w': raw,'n_12.y':ny,'_e2559':ny,'landing_1':False}
    for k in ('k_2','k_6','material_1','valueF1.complete'):
        if k in env: v[k]=float(env[k])
    def sub(m): return str(v[m[0]]) if m[0] in v else m[0]
    c=re.sub(r'\b[\w.]+\b',sub,condition.replace('metal::abs','abs'))
    c=c.replace('&&',' and ').replace('||',' or ')
    tree=ast.parse(c,mode='eval')
    allowed=(ast.Expression,ast.BoolOp,ast.And,ast.Or,ast.UnaryOp,ast.USub,ast.Constant,
             ast.Compare,ast.Eq,ast.NotEq,ast.Gt,ast.GtE,ast.Lt,ast.LtE,ast.Call,ast.Name,ast.Load)
    assert all(isinstance(n,allowed) and (not isinstance(n,ast.Name) or n.id=='abs') for n in ast.walk(tree)), c
    return eval(compile(tree,'<condition>','eval'),{'__builtins__':{},'abs':abs})

def simulate(s,raw,ny):
    # Preserve operation trees as strings. Never evaluate float arithmetic or
    # commute operands. Keep original call order and evidence for all taps.
    trace=[]
    branch=[]
    subfn={'f1_forward','district_paving','wall_finish','land_radiance',
           'a1_nora_zero','a1_nora_street','a1_nora_brick'}
    def run(name,env):
        args,body=spec(s,name)
        if name=='f1_landscape':
            body=body[body.index('    float light_5 = '):].split('\n',1)[1]
        live=True
        stack=[]
        def resolve(x):
            x=x.replace('s_22.paint.w',str(raw)).replace('s_22.part','3.5')
            x=x.replace('(base_5 ? 0.0 : s_22.occlusion.y)','s_22.occlusion.y')
            x=x.replace('(material_1 == 64.0) ? 39.0 : '+str(raw),str(raw))
            x=re.sub(r'(?<![\w.])\w+',lambda m:env.get(m[0],m[0]),x)
            if x.startswith('metal::rint('):
                assert x=='metal::rint('+str(raw)+')' or x=='metal::rint(s_22.paint.w)'
                return str(float(round(raw)))
            return x
        rows=lines(body)
        for i,row in enumerate(rows):
            if row.startswith('if ('):
                assert row.endswith(') {')
                yes=live and choose(row[4:-3],env,raw,ny)
                if live: branch.append(name)
                stack.append((live,yes))
                live=yes
            elif row=='}':
                live,prev=stack.pop()
            elif row=='else {':
                stack.append((live,not prev))
                live=live and not prev
            elif live:
                assert row.endswith(';'),row
                if row.startswith('return '):
                    if row=='return F1Surface { metal::float4(c_23, 0.0), false };':
                        return False,env['c_23']
                    if row=='return F1Surface { _e2405, true };':
                        return True,env['_e2405']
                    if row=='return valueF1.color;': return env['valueF1.color']
                    return resolve(row[7:-1])
                dest,expr=row[:-1].split(' = ',1)
                var=dest.split()[-1]
                call=expr.partition('(')[0]
                if call in subfn:
                    params,_=spec(s,call)
                    actual=[resolve(x) for x in expr[len(call)+1:-1].split(', ')]
                    assert len(params)==len(actual),(params,actual)
                    val=run(call,dict(zip(params,actual)))
                    if call=='f1_forward':
                        done,color=val
                        env['valueF1.complete']=str(int(done))
                        env['valueF1.color']=color
                        if not done: env['valueF1']=color
                    else: env[var]=val
                else:
                    if expr=='valueF1.color.xyz':
                        env[var]=env['valueF1']
                        continue
                    val=resolve(expr)
                    env[var]=val
                    if call in ('noise','street_contact','curb_line','rotate','ground_radiance','fog','tonemap'):
                        trace.append((call,sha(val)))
        raise AssertionError('unexpected fallthrough '+name)
    color=run('f1_landscape',{'c_23':'s_22.paint.xyz','jet_1':'1.0','contact_1':'1.0'})
    return dict(result=sha(color),trace=trace),Counter(branch)

def routed_values(s):
    main=fn(s,'f1_landscape').split('    float light_5 = ')[1].split('    if (landing_1)')[0]
    tests=re.findall(r'(?m)^    (?:} else )?if \((.*)\) \{\n        c_23 = a1_nora_(\w+)\(',main)
    assert [name for _,name in tests]==['zero','brick','street']
    predicates=[]
    for expr,target in tests:
        assert re.fullmatch(r'[()0-9. |=s_paintw]+',expr),expr
        tags=re.findall(r's_22\.paint\.w == (\d+\.\d+)',expr)
        assert expr.replace('(','').replace(')','')==' || '.join('s_22.paint.w == '+x for x in tags)
        predicates.extend((float(tag),target) for tag in tags)
    assert len(predicates)==4
    values=[-0.0,math.inf,-math.inf,math.nan]
    for n in range(-512,513):
        bits=struct.unpack('I',struct.pack('f',n/4))[0]
        values.extend(struct.unpack('f',struct.pack('I',bits+i))[0] for i in (-1,0,1) if bits+i>=0)
    for raw in values:
        active=[target for tag,target in predicates if tag==raw]
        expected={0.:['zero'],40.:['brick'],46.:['street'],48.:['street']}.get(raw,[])
        assert active==expected,(raw,active,expected)
    return len(values)

def audit(s):
    names=set(re.findall(r'(?m)^(?:inline )?[\w:]+ (\w+)\(\n',s))
    work=['f1_forward','ground_radiance','fog','tonemap']+sorted(n for n in names if n.startswith('a1_nora_'))
    seen=set()
    taps=[]
    while work:
        n=work.pop()
        if n in seen:continue
        seen.add(n)
        body=fn(s,n)
        assert not re.search(r'\b(?:dfdx|dfdy|fwidth|sample_compare|gather\w*|calculate_\w*lod\w*|quad_\w+)\s*\(',body),n
        for line in body.splitlines():
            if re.search(r'\.\s*sample\s*\(',line):
                assert line.count('.sample(')==1 and line.endswith(', metal::level(0.0));'),line
                taps.append(n)
        work.extend(names.intersection(re.findall(r'\b(\w+)\s*\(',body)))
    assert {'facade_glass','kovik_surface','wall_finish','district_paving','noise','street_contact','nativeHit'}<=seen
    return sorted(seen),sorted(taps)

def validate(base, short, s):
    # F and R3 must agree outside the tag chain. The candidate has the same
    # original derivative and illumination prefix, cold fallback and tail.
    def split(text):
        pre,rest=text.split('    float light_5 = ',1)
        light,rest=rest.split('\n',1)
        dispatch,tail=rest.split('    if (landing_1) {\n        float _e3030 = gear_contact',1)
        return pre+light,dispatch,tail
    before,f_dispatch,after=split(base)
    pre,cold,tail=split(short)
    cut=s.index('inline metal::float3 a1_nora_zero(')
    main=s.index('inline metal::float4 f1_landscape(')
    prefix,hot,suffix=split(s[:cut]+s[main:])
    assert before==pre==prefix and after==tail==suffix
    assert '    f_2.part = 3.5;\n    Surface _e4 = f_2;' in s and s.count('f1_landscape(')==2
    assert '    bool base_5 = s_22.part < 0.5;' in pre and 'base_5 || ((s_22.part == 1.0)' in pre
    assert 'float jet_1 = 1.0;' in pre and 'float contact_1 = 1.0;' in pre
    assert 'vis_3 = (landing_1 ? 1.0 : _e128) * _e131;' in pre
    assert 'metal::fwidth(s_22.local)' in pre and 'district_normal(s_22.n, s_22.local' in pre
    assert fn(base,'district_normal')==fn(s,'district_normal')
    assert hot.endswith('    } else {\n'+''.join('    '+line for line in cold.splitlines(True))+'    }\n')
    assert all(line.strip() in f_dispatch for line in cold.splitlines())
    values=routed_values(s)
    orig,orig_taps=audit(base)
    alt,alt_taps=audit(s)
    assert set(alt)-set(orig)=={'a1_nora_zero','a1_nora_street','a1_nora_brick'}
    assert set(orig)<=set(alt) and orig_taps==alt_taps
    results={}
    for raw in HOT:
        for ny in [-1.,-0.58,0.,0.58,0.999,1.]:
            expected,original=simulate(base,raw,ny)
            r3,old=simulate(short,raw,ny)
            actual,new=simulate(s,raw,ny)
            assert expected==r3==actual,(raw,ny,expected,actual)
            assert 'f1_forward' not in new
            results[int(raw)]={'same_expression':actual['result'],'calls':[k for k,_ in actual['trace']],
                               'F_conditions':sum(original.values()),'R3_conditions':sum(old.values()),'A1_conditions':sum(new.values())}
    return dict(boundaries=values,paths=results,symbolic_comparisons=24,reachable=len(alt),samplers=alt_taps)

def replay(source,delta):
    # Apply unified hunks in memory and demand exact context.
    a=source.splitlines(True)
    b=[]
    pos=0
    for row in delta.splitlines(True)[2:]:
        if row.startswith('@@ '):
            m=re.match(r'@@ -(\d+),\d+ \+(\d+),\d+ @@',row)
            old,new=map(int,m.groups())
            b.extend(a[pos:old-1])
            pos=old-1
            assert len(b)==new-1
        else:
            assert row[0] in ' +-'
            if row[0]!='+':
                assert row[1:]==a[pos]
                pos+=1
            if row[0]!='-': b.append(row[1:])
    return ''.join(b+a[pos:])


def run(lib,other):
    name=lib+'.metal'
    base=(F/name).read_text()
    short=(B/name).read_text()
    assert sha(base)==json.loads((F/'pins.json').read_text())['libs'][lib]['F']
    assert sha(short)==json.loads((B/'pins.json').read_text())[lib]['output']
    s=transform(base,lib)
    assert s==transform(base,lib)
    stats=validate(base,short,s)
    wrong={
        'missing_src':'', 'null_src':None, 'other_period':(F/(other+'.metal')).read_text(),
        'FS':(OLD/'R1'/name).read_text(), 'R3':short, 'second_application':s,
        'shared_caller':base+'\nvoid test() { f1_landscape(extra); }',
        'caller_tag':base.replace('f_2.part = 3.5;', 'f_2.part = 3.0;'),
        'derivative':base.replace('metal::fwidth(s_22.local)','metal::dfdx(s_22.local)'),
        'normal_flip':base.replace('n_27 = -(_e50);','n_27 = _e50;'),
        'wall_pitch':base.replace('0.356, 0.132','0.356, 0.135'),
        'land_wrapper':base.replace('transfer_1, 1.0, 1.0, g','transfer_1, 1.0, 0.9, g'),
        'trailing_bytes':base+' ',
    }
    for desc,x in wrong.items():
        assert x!=base
        try: transform(x,lib)
        except ValueError:continue
        raise AssertionError(desc)
    # Alter post-transform output. Check the proof itself, independently of SHA.
    mutations={
        'wrong_40_gate':('s_22.paint.w == 40.0','s_22.paint.w == 41.0'),
        'rounded_street_gate':('s_22.paint.w == 46.0','metal::rint(s_22.paint.w) == 46.0'),
        'wrong_brick_width':('0.356, 0.132','0.385, 0.132'),
        'lost_contact':('c_23 = _e2551 * _e2549.x;', 'c_23 = _e2551;'),
        'wrong_pavement':('if (k_6 == 48.0)', 'if (k_6 == 46.0)'),
        'wrong_grain':('p_42.xz * 13.0','p_42.xz * 11.0'),
        'wrong_footprint':('p_72, footprint_1, n_27, noise_tex','p_72, dist_16, n_27, noise_tex'),
        'extra_derivative':('    return c_19;', '    float dx = metal::dfdx(fp_6);\n    return c_19;'),
        'implicit_lod':('    return c_19;', '    float tap = noise_tex.sample(repeat_samp, p_42.xz).x;\n    return c_19;'),
        'wrong_cold':('if (valueF1.complete)', 'if (!valueF1.complete)'),
        'quad':('    return c_19;', '    float q = quad_sum(fp_6);\n    return c_19;'),
    }
    i=s.index('inline metal::float3 a1_nora_zero(')
    j=s.index('metal::float4 landscape(',i)
    for desc,(a,b) in mutations.items():
        assert s[i:j].count(a)==1,(desc,s[i:j].count(a))
        changed=s[:i]+s[i:j].replace(a,b)+s[j:]
        try: validate(base,short,changed)
        except AssertionError:continue
        raise AssertionError('undetected shader fault '+desc)
    target=ROOT/name
    if target.exists(): assert target.read_text()==s
    else:target.write_text(s)
    for tag,source in (('F',base),('R3',short)):
        delta=''.join(difflib.unified_diff(source.splitlines(True),s.splitlines(True),'a/'+name,'b/'+name))
        assert replay(source,delta)==s
        (ROOT/(name+'.diff' if tag=='F' else name+'.from-R3.diff')).write_text(delta)
    stats.update(patches_replayed=['F','R3'],F=sha(base), R3=sha(short), output=sha(s),
                 bytes_F=len(base.encode()),bytes_R3=len(short.encode()),bytes_output=len(s.encode()),
                 input_negatives=list(wrong),output_negatives=list(mutations))
    return stats

if __name__=='__main__':
    if not __debug__: raise SystemExit('run without -O')
    passthrough=['hardware','nocturnal','night']
    for lib in passthrough:
        base=(F/(lib+'.metal')).read_text()
        assert transform(base,lib) is base
    assert transform('unrelated','other')=='unrelated'
    both=['daylight','clear_dusk']
    stats={'candidate_sha256':sha((ROOT/'candidate.py').read_text()),'passthrough':passthrough,
           'libraries':{lib:run(lib,both[1-i]) for i,lib in enumerate(both)}}
    (ROOT/'checks.json').write_text(json.dumps(stats,indent=2)+'\n')
    print(json.dumps(stats,indent=2))
