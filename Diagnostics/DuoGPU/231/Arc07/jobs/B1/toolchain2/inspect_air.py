"""Strict AIR text reader for this frozen Metal toolchain. Counts definitions once, never execution."""
from compile_ios import ROOT, need, hashfile
from pathlib import Path
import re, hashlib, csv, sys, json
from collections import Counter, defaultdict

DEFINITION=re.compile(r'^define [^\n]*?@([^\( ]+)\([^\n]+\{\n(.*?)^\}',re.S|re.M)
OPCODES=set('fmul call fadd shufflevector fsub insertelement extractelement br fcmp getelementptr phi load select extractvalue insertvalue fdiv store icmp ret fneg add and alloca lshr urem zext xor bitcast mul or switch udiv shl srem trunc sdiv sext'.split())
EXTERNAL_PREFIX=('air.','llvm.','___metal_fract_v')
def short(n):
    m=re.match(r'_Z(\d+)',n)
    return n[m.end():m.end()+int(m[1])] if m else n
def sha(text):return hashlib.sha256(text.encode()).hexdigest()
def writecsv(path,data):
    with path.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n')
        w.writeheader();w.writerows(data)
def tag(text,key):
    ref,=re.findall(r'^!'+re.escape(key)+r' = !\{!(\d+)\}',text,re.M)
    value,=re.findall(r'^!'+ref+r' = !\{(.+)\}$',text,re.M)
    return '.'.join(re.findall(r'i32 (\d+)',value))
def statements(lines,first):
    switch=False
    for line,t in enumerate(lines,first):
        if not t or re.match(r'^\d+:',t): continue
        if switch and t=='  ]':switch=False;continue
        if switch:
            need(re.match(r'^    i32 -?\d+, label %\d+$',t),('switch clause',line,t))
            continue
        m=re.match(r'^  (?:%(\d+) = )?(?:(?:musttail|tail|notail) )?([a-z]+)\b',t)
        need(m and m[2] in OPCODES,('unrecognized instruction',line,t))
        op=m[2]
        if op=='switch':switch=True
        target=''
        if op=='call':
            hits=re.findall(r'@([^\( ]+)\(',t)
            need(len(hits)==1,('indirect or unrecognized call',line,t))
            target=hits[0]
        yield (line,op,target,t)
    need(not switch,'malformed switch')
class Module:
    def __init__(self,file):
        self.file=file
        text=file.read_text()
        self.language=tag(text,'air.language_version')
        self.air=tag(text,'air.version')
        self.triple,=re.findall(r'^target triple = "([^"]+)"',text,re.M)
        self.flags='|'.join(re.findall(r'!"air\.compile\.([^"]+)"',text))
        need(self.triple=='air64_v26-apple-ios17.0.0' and self.air=='2.6.0' and 'fast_math_enable' in self.flags,'compiler ABI')
        need('!"SDK Version", [2 x i32] [i32 27, i32 3]' in text,'SDK')
        self.defs={}
        self.byshort=defaultdict(list)
        self.calls={}
        self.raw={}
        self.lines={}
        self.ranges={}
        self.stats={}
        # Count physical line numbers in metal-objdump output, including its header and symbol list.
        line=1;last=0
        for m in DEFINITION.finditer(text):
            name,body=m[1],m[2]
            line+=text.count('\n',last,m.start())
            last=m.start()
            need(name not in self.defs,'duplicate symbol')
            self.raw[name]=m[0]
            self.ranges[name]=(line,line+body.count('\n')+1)
            self.byshort[short(name)].append(name)
            st=list(statements(body.splitlines(),line+1))
            self.defs[name]=st
            self.calls[name]=[dest for _,op,dest,_ in st if op=='call']
            self.stats[name]=self.count(st)
            self.lines[name]=body
        need(len(self.defs)==len(re.findall(r'^define ',text,re.M)),'unparsed definition')
        external={f for targets in self.calls.values() for f in targets if f not in self.defs}
        need(all(n.startswith(EXTERNAL_PREFIX) for n in external),('unresolved helper',sorted(n for n in external if not n.startswith(EXTERNAL_PREFIX))))
    def one(self,name):
        symbol,=self.byshort[name]
        return symbol
    def closure(self,entry):
        todo=[self.one(entry)]
        found=set()
        while todo:
            f=todo.pop()
            if f in found:continue
            found.add(f)
            todo.extend(n for n in self.calls[f] if n in self.defs)
        return found
    def count(self,st):
        ops=Counter(op for l,op,d,t in st)
        calls=Counter(d for l,op,d,t in st if d)
        return Counter(dict(ops=len(st),branches_i1=sum(t.startswith('  br i1') for l,op,d,t in st),switch=ops['switch'],
          fcmp=ops['fcmp'],icmp=ops['icmp'],select=ops['select'],phi=ops['phi'],call=ops['call'],load=ops['load'],store=ops['store'],
          alloca=ops['alloca'],fadd=ops['fadd'],fsub=ops['fsub'],fmul=ops['fmul'],fdiv=ops['fdiv'],
          rint=calls['air.fast_rint.f32'],sample_tex2d=calls['air.sample_texture_2d.v4f32'],
          read_tex2d=calls['air.read_texture_2d.v4f32'],sample_cmp_depth=calls['air.sample_compare_depth_2d.f32'],
          intersect=calls['air.intersect.triangle_data'],query_ops=sum(v for n,v in calls.items() if 'intersection_query.' in n),
          query_reset=calls['air.reset_intersection_query.triangle_data'],query_next=calls['air.next_intersection_query.triangle_data'],
          derivative=sum(v for n,v in calls.items() if n.startswith(('air.dfdx.','air.dfdy.','air.fwidth.')))))
    def subtotal(self,funcs):
        total=Counter()
        for n in sorted(funcs):total.update(self.stats[n])
        return total
    def entry(self,name):
        names=self.closure(name)
        return dict(definitions=len(names),**self.subtotal(names))
    def semantic_spelling(self,name):
        # Lexical only. Drop index labels on metadata and attribute group references. Never prove semantic equality.
        return re.sub(r'([!#])\d+',r'\1N',self.lines[name])
    def body_hash(self,names):
        return sha('\n'.join(self.raw[n] for n in sorted(names)))
def index_air(batch,out):
    out.mkdir()
    inputs={r['target']:r for r in json.loads((batch/'inputs.json').read_text())}
    logs=json.loads((batch/'compile.json').read_text())+json.loads((batch/'ios24/compile.json').read_text())
    logs={(r['profile'],r['target']):r for r in logs}
    data=defaultdict(list)
    lib={}
    for label,pin in inputs.items():
        if label.endswith('.rs'):continue
        need(hashfile(batch/pin['copy'])==pin['sha256'],'changed MSL')
        arm,season=label.split('.')
        variants=[]
        for profile in ('default','explicit','ios24'):
            trace=logs[profile,label]
            air=batch/profile/(label+'.air')
            ll=batch/profile/(label+'.ll')
            need(trace['source']==pin['sha256'] and trace['air']==hashfile(air) and trace['ll']==hashfile(ll),('trace',label,profile))
            need(trace['read']['rc']==trace['compile']['rc']==0,'compiler failure')
            mod=Module(ll)
            need(mod.language==('2.4.0' if profile=='ios24' else '3.1.0'),'language')
            f=mod.closure('facade_fs')
            variants.append(dict(arm=arm,season=season,profile=profile,triple=mod.triple,language=mod.language,AIR=mod.air,flags=mod.flags,
                sha_msl=pin['sha256'],sha_air=trace['air'],sha_text=trace['ll'],sha_facade_defs=mod.body_hash(f),
                warnings=trace['compile']['stderr'].count('warning:'),psostage='not specialized',hardware_isa=None,run_psobinary=None))
            if profile=='default':lib[label]=mod
        need(variants[0]['sha_air']==variants[1]['sha_air'] and variants[0]['sha_text']==variants[1]['sha_text'],'default not identical')
        data['profiles']+=variants
        m=lib[label]
        for entry in ('facade_fs','facade_clip_fs','facade_vs'):
            f=m.closure(entry)
            data['entry'].append(dict(arm=arm,season=season,entry=entry,**m.entry(entry),sha_definitions=m.body_hash(f)))
        roots=m.closure('facade_fs')
        for n in sorted(roots,key=short):
            begin,end=m.ranges[n]
            data['functions'].append(dict(arm=arm,season=season,name=short(n),begin=begin,end=end,**m.stats[n],body_sha=sha(m.raw[n]),mangled=n))
            for callee,count in sorted(Counter(m.calls[n]).items()):
                if callee in m.defs:
                    data['calls'].append(dict(arm=arm,season=season,source=short(n),callee=short(callee),sites=count,
                      lines='|'.join(str(j) for j,op,dest,t in m.defs[n] if dest==callee)))
            for j,op,dest,t in m.defs[n]:
                if not dest:continue
                if dest.startswith(('air.intersect.','air.sample_texture','air.sample_compare','air.read_texture','air.dfdx','air.dfdy','air.fwidth')) or 'intersection_query.' in dest:
                    data['sites'].append(dict(arm=arm,season=season,caller=short(n),line=j,primitive=dest))
        for key in ('facade_fs','landscape' if arm=='A' else 'f1_landscape','f1_forward','wall_finish','city_query','scene_ray','reflectedHit','town_sun','building_eclipse','facade_glass'):
            if not m.byshort[key]:continue
            n=m.one(key)
            for line,op,dest,t in m.defs[n]:
                if (key=='facade_fs' or key in ('f1_landscape','landscape') and ('3.500000e+00' in t or short(dest)=='f1_forward')
                  or key=='f1_forward' and (op=='fcmp' or dest=='air.fast_rint.f32' or dest in m.defs)
                  or key=='reflectedHit' and (op=='ret' or arm=='FRQ')
                  or 'intersection_query.' in dest or dest.startswith('air.intersect.') or key=='wall_finish' and dest.startswith('air.sample_texture')):
                    data['witness'].append(dict(arm=arm,season=season,caller=key,in_closure=n in roots,line=line,op=op,target=short(dest),text=t.strip()))
    for season in ('daylight','clear_dusk'):
        pairs=[('A','FS'),('FS','F'),('A','F')]+([('F','FK'),('F','FTW'),('F','FRQ')] if season=='daylight' else [])
        for a,b in pairs:
            u,v=lib[a+'.'+season],lib[b+'.'+season]
            first,second=u.closure('facade_fs'),v.closure('facade_fs')
            before,after=u.entry('facade_fs'),v.entry('facade_fs')
            changed=[n for n in first&second if u.semantic_spelling(n)!=v.semantic_spelling(n)]
            data['deltas'].append(dict(before=a,after=b,season=season,**{k:after[k]-before[k] for k in before},
                removed='|'.join(sorted(map(short,first-second))),added='|'.join(sorted(map(short,second-first))),
                lexical_deltas_shared='|'.join(sorted(map(short,changed)))))
    f,fs,fk,ftw,frq=[lib[a+'.daylight'] for a in ('F','FS','FK','FTW','FRQ')]
    need(fk.entry('facade_fs')['ops']==1 and fk.defs['facade_fs'][0][1]=='ret','constant ablation')
    need(all(x.one('wall_finish') in x.closure('facade_fs') for x in (f,fs,frq))
         and ftw.one('wall_finish') not in ftw.closure('facade_fs'),'wall ablation')
    need(f.entry('facade_fs')['intersect']>0 and f.entry('facade_fs')['query_reset']>0 and
         frq.entry('facade_fs')['intersect']==frq.entry('facade_fs')['query_ops']==0 and
         all('air.intersect.' not in n and 'intersection_query.' not in n for targets in frq.calls.values() for n in targets),'RT ablation')
    for season in ('daylight','clear_dusk'):
        x,y=[lib[a+'.'+season] for a in ('FS','F')]
        for k in ('facade_fs','f1_landscape'):
            need(x.raw[x.one(k)]==y.raw[y.one(k)],('wrapper AIR mismatch',k,season))
        for m in (x,y):
            need('float 3.500000e+00' in m.lines['facade_fs'] and 'fcmp fast oeq float %5, 3.500000e+00' in m.lines[m.one('f1_landscape')],'part compare')
            need(m.calls[m.one('f1_landscape')].count(m.one('f1_forward'))==1,'forward use')
    for title,records in data.items():writecsv(out/(title+'.csv'),records)
    report=dict(source=hashfile(Path(__file__)),inputs=hashfile(batch/'inputs.json'),compile=hashfile(batch/'compile.json'),ios24=hashfile(batch/'ios24/compile.json'),
      targets=len(lib),readable_artifacts=len(data['profiles']),flags_paired_equal=9,old_language_equal_facade_defs=sum(g['sha_facade_defs']==h['sha_facade_defs'] for g,h in zip(data['profiles'][::3],data['profiles'][2::3])),
      outputs={f.name:hashfile(f) for f in sorted(out.iterdir())})
    (out/'checks.json').write_text(json.dumps(report,indent=2)+'\n')
    print({k:v for k,v in report.items() if isinstance(v,int)})
if __name__=='__main__':
    batch=(ROOT/(sys.argv[1] if len(sys.argv)>1 else 'batch')).resolve()
    out=(ROOT/(sys.argv[2] if len(sys.argv)>2 else 'analysis')).resolve()
    need(batch.parent==ROOT and out.parent==ROOT and not out.exists(),'fresh local analysis')
    index_air(batch,out)
