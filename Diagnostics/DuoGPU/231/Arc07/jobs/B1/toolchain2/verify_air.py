"""Verify default AIR definitions via a separate direct textual emission and test witness rejection."""
from inspect_air import *
from path_air import Graph,expected,adjacent
from compile_ios import run,SDK,CACHE
def canon(s):
    # Bitcode roundtrip may reorder the debug-only predecessor list on label lines.
    def normalize(m):
        return m[1]+', '.join(sorted(m[2].split(', ')))
    return re.sub(r'^(\d+:\s+; preds = )(%\d+(?:, %\d+)*)$',normalize,s,flags=re.M)
def defs(text):return {m[1]:m[0] for m in DEFINITION.finditer(text)}
def rejected(f,*args):
    try:f(*args)
    except (ValueError,KeyError,AssertionError):return True
    return False
def check(batch,out):
    out.mkdir()
    msl=json.loads((batch/'inputs.json').read_text())
    pins={a['target']:a for a in json.loads((batch/'compile.json').read_text()) if a['profile']=='default'}
    home=batch/'default'
    records=[]
    for r in msl[:9]:
        name=r['target']
        need(hashfile(batch/r['copy'])==r['sha256'],'modified shader')
        src='../'+r['copy']
        cmd=SDK+['metal','-mios-version-min=17.0','-fmodules-cache-path='+str(CACHE),'-S','-emit-llvm',src,'-o','-']
        result=run(cmd,home)
        need(result['rc']==0 and pins[name]['ll']==hashfile(home/(name+'.ll')),'direct emission')
        text=result.pop('stdout')
        (out/(name+'.json')).write_text(json.dumps(result,indent=2)+'\n')
        raw=defs(text)
        dis=defs((home/(name+'.ll')).read_text())
        need(set(raw)==set(dis) and len(raw)>0,'symbols differ')
        delta=[f for f in dis if canon(dis[f])!=canon(raw[f])]
        rec=dict(name=name,definitions=len(raw),raw_equal=sum(raw[n]==dis[n] for n in dis),canonical_equal=len(raw)-len(delta),
           raw_ll=sha(text),objdump_ll=pins[name]['ll'],changed='|'.join(map(short,delta)))
        print(name,rec['definitions'],rec['raw_equal'],rec['canonical_equal'],flush=True)
        records.append(rec)
    writecsv(out/'verify.csv',records)
    m=Module(home/'F.daylight.ll')
    graph=Graph(m)
    name=m.one('f1_forward')
    cases=[]
    def case(label,ok):
        need(ok,label);cases.append(label)
    case('unknown opcode rejected',rejected(list,statements(['  %1 = unexpected float %2, %3'],1)))
    case('indirect call rejected',rejected(list,statements(['  %1 = call float %3(float %2)'],1)))
    case('unclosed switch rejected',rejected(list,statements(['  switch i32 %0, label %2 ['],1)))
    bad=Graph(m)
    bad.graph['entry'][-1]=(1,'br','','  br i1 %99999, label %10, label %11')
    case('unknown branch rejected',rejected(bad.trace,33.,0.))
    case('33 next ULP takes paving',graph.trace(33.,0.)['flags']=='' and graph.trace(adjacent(33,1),0.)['flags']=='district_paving')
    case('38 prior ULP leaves wall',graph.trace(38.,0.)['flags']=='wall_finish' and graph.trace(adjacent(38,-1),0.)['flags']=='district_paving')
    case('31 next ULP flips completion',graph.trace(31.,0.)['complete'] and not graph.trace(adjacent(31,1),0.)['complete'])
    case('48 next ULP misses street contact','street_contact' in graph.trace(48.,0.)['flags'] and 'street_contact' not in graph.trace(adjacent(48,1),0.)['flags'])
    case('59 next ULP keeps rounded kovik',graph.trace(adjacent(59,1),0.)['flags']=='kovik_surface')
    (out/'selftest.json').write_text(json.dumps(cases,indent=2)+'\n')
    print('witness control cases passed',len(cases))
if __name__=='__main__':
    batch=(ROOT/(sys.argv[1] if len(sys.argv)>1 else 'batch')).resolve()
    out=(ROOT/(sys.argv[2] if len(sys.argv)>2 else 'verify')).resolve()
    need(batch.parent==ROOT and out.parent==ROOT and not out.exists(),'fresh local output')
    check(batch,out)
