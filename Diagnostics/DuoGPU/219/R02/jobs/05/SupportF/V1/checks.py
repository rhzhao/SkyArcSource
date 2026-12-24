"""Offline SupportF V1 reproduction. No compiler, renderer or measurement.
python3 -B checks.py [--emit]     (--emit never replaces an existing file)
"""
import csv
import difflib
import hashlib
import io
import json
import math
from pathlib import Path
import re
import struct
import sys
from collections import Counter
from textwrap import dedent
import patch as draft

HERE = Path(__file__).resolve().parent
D = HERE.parents[3]
A = D / 'baseline/A1'
F = D / 'reviews/R2/F1/input/F1'
M1 = D / 'reviews/R2/MSL/input/M1'
M = D / 'reviews/measure'
P = D / 'packages/dev221c/proof'
FINGERPRINT = 'd5eb7ebd2b49170f8c9e80f64e75ec150ebcf6fa472c2d98ebddde6e3f8ab669'
LOCK = '844f4640fe1f8c8aa91bfbfe6081225b98e3ccc662a2c36fd8e116057e1cd4b7'
LIBS = ('hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night')
MODES = {'off':'A', 'split':'FS', 'on':'F'}
FWD = 'inline F1Surface f1_forward'
HOT = (0,48,61,46)
MID = (40,33)
SHA = lambda data: hashlib.sha256(data).hexdigest()
OUTPUT = {}


def save(rel, s):
    assert rel not in OUTPUT and (HERE / rel).resolve().is_relative_to(HERE)
    OUTPUT[rel] = s.encode()


def table(rel, headers, rows):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator='\n')
    writer.writerow(headers.split())
    writer.writerows(rows)
    save('evidence/' + rel + '.csv', buf.getvalue())


def rows(path):
    return list(csv.DictReader(io.StringIO(path.read_text())))


def pin(path, digest):
    assert SHA(path.read_bytes()) == digest, path


def intake():
    frozen = F.parent.parent / 'input.sha256'
    pin(frozen, FINGERPRINT)
    files = frozen.read_text().splitlines()
    assert len(files) == 93
    for line in files:
        h, rel = line.split(None, 1)
        pin(F.parent / rel, h)
    pin(A.parent / 'A1.sha256','03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513')
    pin(A.parent / '218.sha256','82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6')
    pin(P / 'valid.json',LOCK)
    j = json.loads((P / 'valid.json').read_text())
    assert j['build']==221 and j['tag']=='dev221c' and j['libs']['ok']
    for line in (A.parent / 'A1.sha256').read_text().splitlines():
        h, name = line.split()
        pin(A / name, h)
        assert j['libs']['A1'][Path(name).stem] == h
    pin(F/'patch.py','8c9060e3805533eb9b9a850cb2f997d02d934a11c093112ba752aa25252ca80d')
    pin(M/'assist-221.csv','ce985fdb8cd705e00c6f9590fe94fd5436a81be8fd6fd870005acae5bbce0cb1')
    pin(M1/'msl219.py','2f66be5db56961524b82194e76ee609011aa066a3eaf8aa38483d4bedd66773b')
    pin(M1/'apply219.py','0a567b771805527850435ae7203f198356b195e272e6cc7a5068e4a4fc8c28f1')
    intake_rows = rows(M/'assist-221.csv')
    assert len(intake_rows)==15 and {(r['mode'],r['library']) for r in intake_rows} == {
        (m,k) for m in MODES for k in LIBS}
    for r in intake_rows:
        mode, arm, k, h = (r[x] for x in ('mode','arm','library','sha256'))
        assert MODES[mode]==arm and r['package']==LOCK
        assert (r['owner'],r['edition'],r['build'],r['version'])==('F1','R2','221','0.10.32')
        path = F / mode / (k+'.metal')
        assert path==Path(r['source'])
        pin(path,h)
        if arm=='A':
            pin(A / path.name,h)
        else:
            ref = j['libs']['bench219'][arm+'/'+k]
            assert ref['state']=='accept' and ref['sha256']==h
            pin(P/'src/graphics/src/apple/bench219'/arm/path.name,h)
    archives = [D/'rolls/screen1'/name for name in ('thresholds.csv','experience.csv')]
    archives.append(D/'rolls/entry1/medians.csv')
    inputs = [frozen,F/'patch.py',F/'evidence/face_inventory.csv',F/'face_inventory.py',F/'verify.py',
              F/'flow_check.py',A.parent/'A1.sha256',A.parent/'218.sha256',P/'valid.json',
              M1/'apply219.py',M1/'msl219.py',M/'assist-221.csv', M/'selection-221.md',
              M/'entry-221.md',M/'stages-221.md', M/'deeper-design.md', *archives]
    save('evidence/inputs.sha256',''.join(f'{SHA(p.read_bytes())}  {p.relative_to(D)}\n' for p in inputs))
    for dest, path, keys, take in (
        ('screen',archives[0],'block build p order candidate drift window mean_A delta_ms N T net',
         lambda r:r['block'] in ('fD','fB') and r['window']=='dome'),
        ('tail',archives[1],'block build p order candidate drift field gain N',
         lambda r:r['block'] in ('fD','fB') and r['field'] in ('all_worst','all_longest_ms','all_p95_ms','all_p99_ms')),
        ('entry',archives[2],'period window runs n upload_frames charged three planar med_display_ms',
         lambda r:r['window'] in ('entry','settle','opening','worst','dome'))):
        data = [[r[k] for k in keys.split()] for r in rows(path) if take(r)]
        assert len(data) == dict(screen=2,tail=8,entry=10)[dest]
        table(dest,keys,data)
    print('F1 input 93/93, A1 7/7, assist vs dev221c 15/15, archived summaries only')


def reject(fn,*args,**kwargs):
    try:
        fn(*args,**kwargs)
    except ValueError:
        return
    raise AssertionError('invalid input accepted')


def generate():
    import apply219, msl219
    assert tuple(msl219.LIBS)==LIBS
    base = {k:(A/(k+'.metal')).read_text() for k in LIBS}
    out = {}
    for mode in MODES:
        if mode=='off':
            group = {k:draft.transform(a,'off') for k,a in base.items()}
            findings = msl219.check_texts(base,group,'off')
        else:
            seen,group,findings = apply219.build(draft.transform,A,mode)
            assert seen==base
        assert all(r['level']=='INFO' for r in findings), findings
        save('evidence/M1-'+mode+'.log',msl219.render(findings,'SupportF V1 '+mode)+'\n')
        for k in LIBS:
            name = k+'.metal'
            if mode!='on':
                assert group[k].encode()==(F/mode/name).read_bytes()
            save('full/'+mode+'/'+name,group[k])
        out[mode] = group
    for k in reversed(LIBS):
        src = base[k]
        parent = (F/'on'/(k+'.metal')).read_text()
        assert draft.choose(src,parent) is parent
        assert draft.choose(src,parent,enabled=True)==draft.transform(src)==out['on'][k]!=parent
        assert draft.transform(src,'off') is src and draft.choose(src,parent,enabled=False) is parent
        for wrong in LIBS:
            if k!=wrong:
                reject(draft.choose,base[wrong],parent,enabled=True)
        for switch in ('False',1,None):
            reject(draft.choose,src,parent,enabled=switch)
        reject(draft.choose,src,parent+' ')
        reject(draft.choose,src+' ',parent,enabled=True)
        for bad in (parent,out['on'][k],out['split'][k],src+' ',src[:80]):
            for mode in ('on','split'):
                reject(draft.transform,bad,mode)
        reject(draft.transform,src,'unknown')
    save('variants.sha256',''.join(f'{SHA(OUTPUT[p])}  {p}\n' for p in sorted(OUTPUT) if p.startswith('full/')))
    print('off=A, split=FS, on=V1, disable=F. Strict M1 no waivers. Bad pair/switch/input refused.')
    return out


def structural(base, split, candidate):
    # Independently erase only the routing shell. Compare all original tests,
    # ordered statements, return values, and the entire shared paving tail.
    original = draft._function(split,FWD)
    new = draft._function(candidate,FWD)
    body = fc.parts(split,FWD)[1]
    alt = fc.parts(candidate,FWD)[1]
    assert alt[1][0:3]==('set','v1Paving',None) and alt[2][0:3]==('set','v1Full',None)
    raw = fc.RAW
    def gap(lo,hi):
        return ('&&',('>',raw,lo),('<',raw,hi))
    roads = ('&&',gap(45.,49.),('!=',raw,47.))
    assert alt[1][3]==('||',('||',('==',raw,0.),roads),gap(60.5,62.5))
    wall = ('&&',('>=',raw,38.),('<=',raw,45.))
    assert alt[2][3]==('unary!',('||',('||','v1Paving',wall),gap(32.5,36.5)))
    def unwrap(stmt,test):
        assert stmt[:2]==('if',test) and not stmt[3]
        return stmt[2]
    literals = unwrap(alt[3],'v1Full')
    rest = unwrap(alt[5],('unary!','v1Paving'))
    assert len(literals)==4 and len(rest)==3 and len(rest[0][2])==2
    assert alt[:1]+literals+alt[4:5]+unwrap(rest[0],'v1Full')+rest[1:]+alt[6:]==body
    assert alt[4]==('set','material_1',None,('metal::rint',fc.RAW))
    assert new.count('metal::rint(')==1 and new.count('district_paving(')==1
    assert new[new.index('    metal::float3 _e2526'):]==original[original.index('    metal::float3 _e2526'):]
    assert candidate.replace(new,original).replace('// duo219 F1 SupportF V1 dispatch on','// duo219 F1 split')==split
    # Verify FS's 3.5 branch against the actual A text, independent of the alternate.
    branch = draft._function(base,'metal::float4 landscape').split(draft._START)[1].split(draft._END)[0]
    actual = original.split('    metal::float3 finish = {};\n')[1].split('    return F1Surface { metal::float4(c_23, 0.0), false };')[0]
    actual,n = re.subn(r'return F1Surface { (_e\d+), true };',r'return \1;',actual)
    assert n==9 and dedent(actual)==dedent(branch)
    before = split.split('struct F1Surface {')[0]
    after = split[split.index('metal::float4 landscape(\n'):]
    assert (before+after).replace('// duo219 F1 split\n','').replace('= f1_landscape(', '= landscape(')==base
    assert 'paint [[user(loc2), center_perspective]]' in base


def path_model(fs):
    """Read the real dispatch AST, stop at first reached leaf, never evaluate shading."""
    labels = ('51','52','47/53','49','kovik','glass','wall','metal')
    bodies = [s[2] for s in fc.parts(fs,FWD)[1][1:10] if s[0]=='if']
    assert len(bodies)==len(labels)

    class Dispatch(fc.Flow):
        def __init__(self,text):
            self.functions = {}
            tree = fc.parts(text,FWD)[1]
            self.head = tree[:next(i for i,s in enumerate(tree) if s[:2]==('set','_e2526'))]

        def test(self,expr,env):
            if isinstance(expr,tuple) and expr[0] in ('==','!=','<=','>=','<','>'):
                self.cmp += 1
            return super().test(expr,env)

        def follow(self,body,env):
            for stmt in body:
                if stmt[0]=='set':
                    assert stmt[1] in ('finish','material_1','v1Paving','v1Full')
                    if stmt[1]=='material_1':
                        self.rounds += 1
                    env[stmt[1]] = self.value(stmt[3],env)
                    if stmt[1]=='v1Full':
                        self.stage = ('full' if self.known(env['v1Full']) else
                                      'pave' if self.known(env['v1Paving']) else 'wall_metal')
                else:
                    assert stmt[0]=='if' and not stmt[3]
                    self.branches += 1
                    if self.test(stmt[1],env):
                        if stmt[2] in bodies:
                            return labels[bodies.index(stmt[2])]
                        leaf = self.follow(stmt[2],env)
                        if leaf:
                            return leaf

        def route(self,raw):
            self.constants = {fc.RAW:raw}
            self.stage = None
            self.cmp = self.branches = self.rounds = 0
            leaf = self.follow(self.head,{'s_22':'s_22'}) or 'paving'
            return leaf,self.rounds,self.cmp,self.branches

    return Dispatch


def boundary_values():
    # All signed/unsigned byte tags and adjacent floats for every integer
    # and half-integer around the actual dispatch thresholds.
    values = set(map(float,range(-128,256)))
    for i in range(1,139):
        values.update(verify.around(i*.5))
        values.add(i*.5-.25)
    tiny = struct.unpack('<f',struct.pack('<I',1))[0]
    values.update((tiny,-tiny,-.5,3.4028234663852886e38,-3.4028234663852886e38))
    return sorted(values)+[-0.,math.inf,-math.inf,math.nan]


def profile(fs, parent, alt):
    Dispatch = path_model(fs)
    models = [Dispatch(s) for s in (fs,parent,alt)]
    # Synthetic stress control for exact-only classification. No extra library.
    start = alt.index('    const bool v1Paving = ')
    end = alt.index('    if (v1Full)',start)
    eq = lambda tags:' || '.join(f'(s_22.paint.w == {v}.0)' for v in tags)
    exact = Dispatch(alt[:start]+'    const bool v1Paving = '+eq(HOT)+';\n'
                     +'    const bool v1Full = !(v1Paving || '+eq(MID)+');\n'+alt[end:])
    boundaries = []
    for raw in boundary_values():
        cases = [m.route(raw) for m in models]
        assert len(set(t[:2] for t in cases))==1,(raw,cases)
        expected_rounds = 0 if raw in (51,52,47,53,49) else 1
        assert cases[0][1]==expected_rounds
        stage = models[-1].stage
        assert stage in ('pave','wall_metal','full')
        if stage=='pave':
            assert cases[0][0]=='paving'
        if stage=='wall_metal':
            assert cases[0][0] in ('wall','metal','paving')
        boundaries.append([repr(raw),struct.pack('>f',raw).hex(),stage,*cases[0][:2],
                           *(x[2] for x in cases),*(x[3] for x in cases)])
    metrics = 'FS_cmp F_cmp V1_cmp FS_if F_if V1_if'
    table('boundaries','raw f32_bits start leaf rint '+metrics,boundaries)
    inventory = rows(F/'evidence/face_inventory.csv')
    sets = [('dome_box','dome_count'),('gate_box','gate_count'),('06_faces','faces'),
            ('06_triangles','triangles'),('all_faces','faces'),('all_triangles','triangles')]
    detail,summary,stress = [],[],[]
    for name,unit in sets:
        counts = Counter()
        for r in inventory:
            if name.startswith('06_') and not r['source'].endswith('/06.z'):
                continue
            if int(r[unit]):
                counts[int(r['k'])]+=int(r[unit])
        total = sum(counts.values())
        routes = Counter()
        weighted = [0]*6
        for k,n in counts.most_common():
            paths = [m.route(float(k)) for m in models]
            assert len({x[:2] for x in paths})==1
            routes[models[-1].stage]+=n
            values = [x[2] for x in paths]+[x[3] for x in paths]
            for i,v in enumerate(values):
                weighted[i] += n*v
            detail.append([name,k,n,models[-1].stage,paths[0][0],*values])
        hot,mid = routes['pave'],routes['wall_metal']
        summary.append([name,total,hot,mid,total-hot-mid,*[f'{n/total:.6f}' for n in weighted]])
        # A center-perspective interpolant can miss an exact integer.
        # Stress only the five non-zero hot labels. No pixel-frequency claim.
        for direction in (-1,0,1):
            costs = [0,0,0,0]
            for k,n in counts.items():
                raw = verify.around(float(k))[direction+1] if k and k in HOT+MID else float(k)
                paths = [m.route(raw) for m in models+[exact]]
                assert len({x[:2] for x in paths})==1
                for i,path in enumerate(paths):
                    costs[i] += n*path[2]
            stress.append([name,direction,*[f'{v/total:.6f}' for v in costs]])
        if name=='dome_box':
            assert (total,hot,mid)==(18401,16441,1772)
            assert tuple(sorted(HOT,key=counts.get,reverse=True))==HOT
            assert tuple(sorted(MID,key=counts.get,reverse=True))==MID
    table('cost_per_label','region k count start leaf '+metrics,detail)
    table('coverage','region n to_pave to_wall_metal full '+metrics,summary)
    table('interpolation_stress','region ulp_nonzero_hot FS_cmp F_cmp V1_cmp exact_only_cmp',stress)
    fields = 'source sha256 k faces triangles witness_0 lod dome_count dome_witness_0'
    table('dome_witness',fields,[[r[f] for f in fields.split()] for r in inventory if int(r['dome_count'])])
    print('Boundary cases',len(boundaries),'same leaf and rint count. Static nominal-label model only.')


def shades(k,base,fs,parent,alt):
    flows = [fc.Flow(src,kind) for src,kind in ((base,'a'),(fs,'split'),(parent,'on'),(alt,'on'))]
    counts = Counter()
    for args in verify.cases(k):
        ref = flows[0].shade(**args)
        assert [t[0] for t in ref[1][:2]]==['district_normal','metal::fwidth']
        assert [t[0] for t in ref[1][-2:]]==['fog','tonemap']
        for flow in flows[1:]:
            assert ref==flow.shade(**args),(k,args)
            assert ('f1_forward' in flow.calls) != args.get('night',False)
        counts['n']+=1
        counts['night' if args.get('night') else 'active']+=1
        counts['mirror']+=int(args.get('mirror',False))
        counts['window']+=int(1<=args['raw']<=5 and any(t[0]=='facade_glass' for t in ref[1]))
        counts['water']+=int(args['raw']==31 and args.get('water',False))
    return counts


def negative(k,base,alt):
    # Inject misroutes by changing the *real* dispatch, not an expected table.
    ref,mutant = fc.Flow(base,'a'),fc.Flow(alt,'on')
    fwd = draft._function(alt,FWD)
    result = []
    def inject(label,needle,wrong,raw):
        assert fwd.count(needle)==1,needle
        changed = fwd.replace(needle,wrong)
        mutant.functions['f1_forward'] = fc.parts('\n'+changed+'\n',FWD)
        expected = ref.shade(raw=raw)
        actual = mutant.shade(raw=raw)
        assert actual != expected,(k,label,raw)
        result.append([k,label,repr(raw),int(actual[0]!=expected[0]),int(actual[1]!=expected[1])])
    for tag in (51,52,47,53,49,54,60,32,37,63,38,45,64,33,34,35):
        inject('wrong_pave','(s_22.paint.w == 0.0)',f'(s_22.paint.w == {tag}.0)',float(tag))
    for tag in (47,54,37):
        inject('wrong_wall_metal','!(v1Paving ||',f'!(v1Paving || (s_22.paint.w == {tag}.0) ||',float(tag))
    for test,wrong,raw in (
            ('> 45.0','>= 45.0',45.),('< 49.0','<= 49.0',49.),('!= 47.0','!= 46.0',47.),
            ('> 60.5','>= 60.5',60.5),('< 62.5','< 63.0',62.75),
            ('> 32.5','>= 32.5',32.5),('< 36.5','< 37.0',36.75)):
        inject('expanded_interval', 's_22.paint.w '+test,'s_22.paint.w '+wrong,raw)
    for tag in (46,48):
        for raw in verify.around(float(tag))[::2]:
            # Only substitute the contact test, not the initial exact classifier.
            start = '    metal::float3 _e2526 = n_27;'
            tail = fwd[fwd.index(start):]
            inject('rounded_contact',tail,tail.replace(f's_22.paint.w == {tag}.0',f'material_1 == {tag}.0'),raw)
    for raw in (31.5,36.75,63.5,60.5):
        token = {31.5:32,36.75:37,63.5:64,60.5:60}[raw]
        op = '<=' if token==60 else '=='
        needle = f'material_1 {op} {token}.0'
        test = next(line for line in fwd.splitlines() if 'if (' in line and needle in line)
        inject('raw_in_rounded_exit',test,test.replace(needle,f's_22.paint.w {op} {token}.0'),raw)
    return result


def verify_all():
    out = generate()
    census,mutants = [],[]
    for k in LIBS:
        a,fs,v1 = (out[m][k] for m in MODES)
        parent = (F/'on'/(k+'.metal')).read_text()
        structural(a,fs,v1)
        if k=='clear_dusk':
            profile(fs,parent,v1)
        stats = shades(k,a,fs,parent,v1)
        bad = negative(k,a,v1) if stats['active'] else []
        census.append([k,*[stats[s] for s in ('n','active','night','mirror','window','water')],len(bad)])
        mutants.extend(bad)
        print(k,dict(stats),'mutants detected',len(bad))
    assert sum(x[1] for x in census)==4556 and len(mutants)==102
    table('flow','lib cases forward night mirror window water mutants',census)
    table('negative','lib fault raw changed_expression changed_samples',mutants)


def diff(from_path, target, old, new):
    return ''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),
                                        'a/'+from_path,'b/'+target,n=3))


def replay(old,delta):
    """Apply single-file unified hunks in memory with strict line checks."""
    lines = old.splitlines(True)
    out = []
    data = delta.splitlines(True)[2:]
    i = pos = 0
    while i<len(data):
        m = re.fullmatch(r'@@ -(\d+),(\d+) \+(\d+),(\d+) @@\n',data[i])
        assert m,data[i]
        a,na,b,nb = map(int,m.groups())
        assert a-1>=pos
        out.extend(lines[pos:a-1])
        assert b==len(out)+1
        pos,i = a-1,i+1
        while i<len(data) and not data[i].startswith('@@ '):
            sign,ln = data[i][0],data[i][1:]
            assert sign in ' +-'
            if sign!='+':
                assert lines[pos]==ln
                pos+=1
            if sign!='-':
                out.append(ln)
            i+=1
        assert pos==a-1+na and len(out)==b-1+nb
    return ''.join(out+lines[pos:])


def patches():
    for path,stem in [('patch.py','minimal.patch'),('on/clear_dusk.metal','dusk-from-F.patch')]:
        old = (F/path).read_text()
        new = (HERE/path).read_text() if path=='patch.py' else OUTPUT['full/'+path].decode()
        delta = diff(path,path,old,new)
        assert replay(old,delta)==new
        save(stem,delta)
    print('Both diffs replay exactly against the frozen parent.')


def finish(emit):
    for rel,data in sorted(OUTPUT.items()):
        p = HERE/rel
        if emit and not p.exists():
            p.parent.mkdir(exist_ok=True,parents=True)
            with p.open('xb') as f:
                f.write(data)
        assert p.read_bytes()==data,rel
    print('Artifacts reproduced:',len(OUTPUT))


if __name__=='__main__':
    if not __debug__ or sys.argv[1:] not in ([],['--emit']):
        raise SystemExit('python3 -B checks.py [--emit]')
    if not sys.dont_write_bytecode:
        raise SystemExit('Use python3 -B')
    intake()
    sys.path[:0] = [str(M1),str(F)]
    import flow_check as fc
    import verify
    verify_all()
    patches()
    finish('--emit' in sys.argv)
