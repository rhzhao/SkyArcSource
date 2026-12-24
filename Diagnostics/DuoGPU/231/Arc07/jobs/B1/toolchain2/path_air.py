"""Finite input witnesses. Follow only resolved branch decisions in the textual f1_forward AIR."""
from inspect_air import *
import struct,operator
KEYS={'facade_glass','wall_finish','kovik_surface','district_paving','street_contact'}
TEST={'oeq':operator.eq,'oge':operator.ge,'ole':operator.le,'ult':operator.lt,'ugt':operator.gt,'olt':operator.lt}
def f32(x):return struct.unpack('>f',struct.pack('>f',x))[0]
def fp(token):return struct.unpack('>d',bytes.fromhex(token[2:]))[0] if token.startswith('0x') else float(token)
def bits(x):return struct.pack('>f',x).hex()
def adjacent(k,i):return struct.unpack('>f',struct.pack('>I',int(bits(k),16)+i))[0]
def expected(x,y):
    r=round(x)
    if x in (51,52,47,53,49):return 'raw'+str(int(x)),[],True
    if x in (33,34,35):return 'raw'+str(int(x)),[],True
    if 38<=x<=45 or r==64:return 'wall',['wall_finish'],True
    if 54<=r<=60:return 'kovik',['kovik_surface'],True
    if r in (32,37,63):return 'glass',['facade_glass'],True
    street=24<=x<=28 or x in (46,48)
    complete=1<=r<=5 and abs(y)<f32(.58) or x==31
    return ('paving+street' if street else 'paving'),['district_paving']+(['street_contact'] if street else []),complete
class Graph:
    def __init__(self,mod):
        helper=mod.one('f1_forward')
        rows=mod.lines[helper].splitlines()
        self.defs=set(mod.defs)
        self.graph=defaultdict(list)
        key='entry'
        for j,t in enumerate(rows,mod.ranges[helper][0]+1):
            if not t.strip():continue
            label=re.match(r'^(\d+):',t)
            if label:key=label[1];continue
            self.graph[key].append(next(statements([t],j)))
        need(sum(map(len,self.graph.values()))==len(mod.defs[helper]),'block count')
        need(all(rows[-1][1] in ('br','ret') for rows in self.graph.values()),'unexpected terminator')
    def trace(self,x,y):
        state={'false':False,'true':True}
        nodes=[]
        ops=Counter()
        calls=[]
        markers=[]
        path=[]
        key='entry'
        done=None
        while True:
            need(key in self.graph and key not in nodes,('not a DAG',key))
            nodes.append(key)
            for j,op,d,t in self.graph[key]:
                t=t.strip()
                ops[op]+=1
                if d in self.defs:calls.append(short(d))
                if d=='air.sample_texture_2d.v4f32':ops['samples']+=1
                if d=='air.fast_rint.f32':ops['rint']+=1
                if op=='br':
                    if t.startswith('br label '):key=t.split('%')[1]
                    else:
                        branch=re.fullmatch(r'br i1 (%\d+), label %(\d+), label %(\d+)',t)
                        need(branch and type(state.get(branch[1])) is bool,('unknown branch',j,t))
                        take=state[branch[1]]
                        path.append(str(j)+('T' if take else 'F'))
                        key=branch[2] if take else branch[3]
                    break
                if op=='ret':
                    need(done is not None,'missing completion phi')
                    return dict(branches=len(path),fcmp=ops['fcmp'],rint=ops['rint'],select=ops['select'],
                        samples=ops['samples'],call_count=ops['call'],flags='|'.join(c for c in calls if c in KEYS),
                        complete=done,edges='|'.join(path),calls='|'.join(calls),blocks='|'.join(nodes))
                if ' = ' not in t:continue
                name,expr=t.split(' = ',1)
                if expr=='extractelement <4 x float> %3, i64 3':state[name]=x
                if expr=='extractelement <3 x float> %9, i64 1':state[name]=y
                if d in ('air.fast_rint.f32','air.fast_fabs.f32'):
                    arg,=re.findall(r'\(float (%\d+)\)',t)
                    if arg in state:state[name]=(round if d=='air.fast_rint.f32' else abs)(state[arg])
                if op=='fcmp':
                    m=re.fullmatch(r'fcmp fast (\w+) float (%\d+), (\S+)',expr)
                    need(m and m[1] in TEST and m[2] in state,('comparison',j,t))
                    state[name]=TEST[m[1]](state[m[2]],fp(m[3]))
                if expr.startswith('select i1 ') and ', i1 ' in expr:
                    m=re.fullmatch(r'select i1 (%\d+), i1 (\S+), i1 (\S+)',expr)
                    need(m and m[1] in state,('select',j,t))
                    state[name]=state[m[2] if state[m[1]] else m[3]]
                if expr.startswith('phi i8 '):
                    mapping={src:val=='1' for val,src in re.findall(r'\[ ([01]), %(\d+) \]',expr)}
                    need(nodes[-2] in mapping and done is None,'unknown predecessor')
                    done=mapping[nodes[-2]]
def main(batch,out):
    logs=json.loads((batch/'compile.json').read_text())+json.loads((batch/'ios24/compile.json').read_text())
    logs={(r['profile'],r['target']):r for r in logs}
    cases=[]
    spelling=[]
    pins=json.loads((batch/'inputs.json').read_text())[:9]
    for pin in pins:
        target=pin['target']
        mods=[]
        for profile in ('default','ios24'):
            p=batch/profile/(target+'.ll')
            need(hashfile(p)==logs[profile,target]['ll'],'trace')
            m=Module(p)
            mods.append(m)
        u,v=mods
        roots=u.closure('facade_fs')
        need(roots==v.closure('facade_fs'),'different definitions')
        changed=[short(f) for f in roots if u.raw[f]!=v.raw[f]]
        rest=[short(f) for f in roots if u.raw[f].replace(' noundef','')!=v.raw[f].replace(' noundef','')]
        spelling.append(dict(target=target,defs=len(roots),defs_different=len(changed),different_after_removing_noundef=len(rest),
             aggregate_counts_identical=u.entry('facade_fs')==v.entry('facade_fs'),rest='|'.join(sorted(rest))))
    for season in ('daylight','clear_dusk'):
        graphs={(profile,arm):Graph(Module(batch/profile/(arm+'.'+season+'.ll'))) for profile in ('default','ios24') for arm in ('FS','F')}
        for k in range(68):
            for delta in ([0] if k==0 else [-1,0,1]):
                x=adjacent(k,delta)
                for y in (0.0,1.0):
                    label,flags,complete=expected(x,y)
                    res={}
                    for (profile,arm),g in graphs.items():
                        outcome=g.trace(x,y)
                        need(outcome['flags']=='|'.join(flags) and outcome['complete']==complete,('L1 marker mismatch',profile,arm,season,k,delta,y))
                        if profile=='default':res[arm]=outcome
                        else:need(all(val==res[arm][key] for key,val in outcome.items() if key not in ('edges','blocks')),'profile control flow')
                    a,b=[res[arm] for arm in ('FS','F')]
                    cases.append(dict(season=season,base=k,offset_ulp=delta,raw_hex=bits(x),raw=x,normal_y=y,expected=label,
                        flags=a['flags'],complete=complete,br_FS=a['branches'],br_F=b['branches'],fcmp_FS=a['fcmp'],fcmp_F=b['fcmp'],
                        **{f'{key}_{arm}':r[key] for key in ('rint','samples','call_count','edges','calls','blocks') for arm,r in res.items()}))
    need(len(cases)==808,'case count')
    out.mkdir()
    writecsv(out/'paths.csv',cases)
    writecsv(out/'standards.csv',spelling)
    writecsv(out/'exact.csv',[x for x in cases if x['season']=='daylight' and x['offset_ulp']==0 and x['normal_y']==0])
    print(len(cases),'paired finite control paths, no differing direct material-call marker or completion flag')
if __name__=='__main__':
    batch=(ROOT/(sys.argv[1] if len(sys.argv)>1 else 'batch')).resolve()
    out=(ROOT/(sys.argv[2] if len(sys.argv)>2 else 'paths')).resolve()
    need(batch.parent==ROOT and out.parent==ROOT and not out.exists(),'fresh local path output')
    main(batch,out)
