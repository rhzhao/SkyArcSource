"""Offline receipts, source-level decisions and per-frame visibility accounting."""
from pathlib import Path
import csv, hashlib, json, math, re, statistics as st
from collections import Counter
def req(ok,msg):
    if not ok: raise ValueError(msg)
def rows(name):
    with Path(name+'.csv').open() as f:return list(csv.DictReader(f))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def helpers(src,root):
    # Restricted to the exact pair of pinned F shader libraries.
    src=re.sub(r'//[^\n]*|/\*.*?\*/','',src,flags=re.S)
    funcs={}
    for m in re.finditer(r'(?m)^(?:inline\s+)?[\w:]+\s+(\w+)\s*\([^{};]*\)\s*\{',src):
        key=m.group(1)
        req(key not in funcs,'duplicate helper '+key)
        n=1
        i=m.end()
        while n>0 and i<len(src):
            n+=(src[i]=='{')-(src[i]=='}')
            i+=1
        req(n==0,'bad body')
        funcs[key]=src[m.end():i-1]
    seen=set()
    taps=[]
    todo=[root]
    while todo:
        k=todo.pop()
        if k in seen:continue
        seen.add(k)
        b=funcs[k]
        req(not re.search(r'\b(?:dfdx|dfdy|fwidth|sample_compare|gather\w*|calculate_\w*lod\w*|quad_\w+)\s*\(',b),'derivative '+k)
        for line in b.splitlines():
            if re.search(r'\.\s*sample\s*\(',line):
                req(line.count('.sample(')==1 and line.rstrip().endswith(', metal::level(0.0));'),'implicit '+k)
                taps.append(k)
        todo.extend(f for f in re.findall(r'(?<![:.])\b(\w+)\s*\(',b) if f in funcs)
    req({'f1_forward','facade_glass','kovik_surface','district_paving','wall_finish'}<=seen and len(taps)>=3,'call graph')
    return seen,taps
def check_msl():
    result={}
    for lib,info in json.loads(Path('shader-pins.json').read_text()).items():
        path=Path(lib+'.metal')
        req(sha(path)==info['candidate'] and info['candidate'] in Path('gate.rs').read_text(),'shader key mismatch')
        src=path.read_text()
        old,taps=helpers(src,'f1_forward')
        hot,new=helpers(src,'d1_forward')
        req(hot==old|{'d1_forward'} and sorted(new)==sorted(taps),'reachable helpers differ')
        for change in ['metal::dfdx(c_23);','extra.sample(s,uv);','quad_sum(1);']:
            try:helpers(src.replace('    if ((D1 == 6)','    '+change+'\n    if ((D1 == 6)'), 'd1_forward')
            except ValueError:pass
            else:raise ValueError('derivative check bypassed')
        result[lib]=dict(helpers=len(hot),transitive_f_helpers=len(old),explicit_taps=sorted(new),negative_mutations=3)
    return result
def aggregate(a):
    def total(k):return sum(int(r[k]) for r in a)
    six=total('six');nine=total('nine');t=total('triangles')
    h6=total('six_exact33');h9=total('nine_exact0')
    req(six==h6+total('six_misses') and nine==h9+total('nine_misses'),'arithmetic')
    # Each exact hit skips three source-level material ifs. A miss adds one.
    # Zero, 33 both reach four original if statements in f1_forward.
    # Does not model GPU instruction counts, raster coverage, overlap or cost.
    return dict(n=len(a),triangles=t,six=six,nine=nine,
       target_pct=100*(six+nine)/t,exact33=h6,exact0=h9,
       six_fast_pct=100*h6/six,nine_fast_pct=100*h9/nine,
       nominal_fast_pct=100*(h6+h9)/t,miss_count=six+nine-h6-h9,
       six_saved_source_ifs=4*h6-six,nine_saved_source_ifs=4*h9-nine,
       bindings_static=Counter(int(r['binding_calls_static'])for r in a),
       switches_all=Counter(int(r['changes_all_pages'])for r in a),
       switches_active=Counter(int(r['changes_drawn_pages'])for r in a),
       empty=sum(int(r['draws'])==0 for r in a))
r=rows('replay')
req(len(r)==691 and all(int(x['serial'])==i for i,x in enumerate(r)),'frame order')
raw=rows('../parent')
last={}
visible=Counter()
for x in raw:
    j=int(x['serial']);p=int(x['page'])
    key='six' if p in range(7,10) else ('nine' if p in range(12,18) else 'f')
    visible[j]+=int(j in last and last[j]!=key)
    last[j]=key
req(all(int(x['changes_drawn_pages'])==visible[int(x['serial'])] for x in r),'cross-check drawn pages')
u=rows('ulp')
req(len(u)==39 and all(x['original']==x['six']==x['nine'] for x in u),'ULP')
samples=[float(s['ns_per_frame'])for s in rows('preflight-cpu')]
out=dict(
    msl=check_msl(),ulp=len(u),wrong_rounding=sum(int(x['changed_by_unsafe'])for x in u),
    cpu_median_ns=st.median(samples),cpu_p95_ns=sorted(samples)[math.ceil(len(samples)*.95)-1],
    static=aggregate(r[:1]),dome=aggregate(r[325:326]),
    town=aggregate([x for x in r if 7.37<=float(x['t'])<9.6 and x['shot']=='0']),
    full=aggregate([x for x in r if float(x['t'])>=0 and x['shot']=='0']))
for label,pages in [('six',range(7,10)),('nine',range(12,18))]:
    sample=[r for r in rows('samples') if int(r['page']) in pages]
    sums={k:sum(int(r[k])for r in sample)for k in ('interior_samples','identical_input','unsafe_path_changes','guard_hits')}
    sums['nominal_shortcuts']=sum(int(r['interior_samples'])for r in sample if int(r['material'])==(33 if label=='six'else 0))
    sums['estimated_saved_source_ifs']=4*sums['guard_hits']-sums['interior_samples']
    print(label,sums)
    out[label+'_centroid_experiment']=sums
Path('summary.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out,indent=2))
# Sensitivity analysis only. This row does not submit a third pipeline.
def what_if(pages,tag):
    r=[x for x in rows('samples') if int(x['page']) in pages]
    n=sum(int(x['interior_samples']) for x in r)
    hits=sum(int(x['identical_input'])for x in r if int(x['material'])==tag)
    return [str(n),str(hits),str(round(hits*100/n,4)),str(4*hits-n)]
six=set(range(7,10))
nine=set(range(12,18))
with Path('shadow-model.csv').open('w') as f:
    print('source_pages,test_material,samples,hits,hit_pct,estimated_source_ifs_saved',file=f)
    for p,keys,name in [(six,(33,0),'Six'),(nine,(0,),'Nine'),(six|nine,(0,),'Union')]:
        for key in keys:print(','.join([name,str(key)]+what_if(p,key)),file=f)
