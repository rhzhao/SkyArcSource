import re,sys,json,hashlib,difflib,pathlib,csv
J=pathlib.Path(__file__).parent; sys.path.insert(0,str(J)); import ablate
F=pathlib.Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F')
def strip(s): return re.sub(r'//[^\n]*|/\*.*?\*/',lambda m:re.sub(r'[^\n]',' ',m[0]),s,flags=re.S)
def funcs(s):
    r={};d=0;last=0
    for i,c in enumerate(s):
        if c=='{':
            if d==0: st=i; head=s[last:i]
            d+=1
        elif c=='}':
            d-=1
            if d==0:
                h=re.sub(r'__attribute__\(\(\w+\)\)',' ',head)
                m=re.search(r'\b(\w+)\s*\(',h)
                if m and not re.search(r'\bstruct\s+\w+\s*$',head) and '=' not in h.split('(')[0]:
                    assert m[1] not in r,m[1]; r[m[1]]=(last,st,i+1)
                last=i+1
        elif c==';' and d==0: last=i+1
    return r
RT=re.compile(r'\bintersector\s*<|\bintersection_query\s*<|\.\s*intersect\s*\(|\bquery\.(?:reset|next)\s*\(')
ok=True; rows=[]
def want(n,x):
    global ok; ok&=bool(x); print('PASS' if x else 'FAIL',n)
for lib in ('daylight','clear_dusk'):
    src=(F/f'{lib}.metal').read_text(); s=strip(src); fn=funcs(s); line=lambda i:s.count('\n',0,i)+1
    calls={n:[(m[1],b+m.start()) for m in re.finditer(r'\b(\w+)\s*\(',s[b:e]) if m[1] in fn] for n,(a,b,e) in fn.items()}
    def reach(root):
        seen=set();q=[root]
        while q:
            n=q.pop()
            if n not in seen: seen.add(n); q+=[c for c,_ in calls[n]]
        return seen
    allrt={n for n,(a,b,e) in fn.items() if RT.search(s[b:e])}
    R=reach('facade_fs'); live=R&allrt
    want(f'{lib}: functions parsed {len(fn)}, facade_fs reaches {len(R)}; RT leaves {sorted(live)}', live==set(ablate.LEAVES) and allrt==live)
    # every RT token lives in one of the leaves
    want(f'{lib}: no RT token outside leaves', all(any(fn[n][1]<=m.start()<fn[n][2] for n in live) for m in RT.finditer(s)))
    need={n for n in R if reach(n)&live}
    for n in sorted(need,key=lambda n:fn[n][0]):
        for c,p in calls[n]:
            if c in need: rows.append([lib,n,line(p),c,'RT leaf' if c in live else '',src.split('\n')[line(p)-1].strip()])
    others=[n for n in fn if re.match(r'\s*(fragment|vertex|kernel)\b',s[fn[n][0]:fn[n][1]]) and n!='facade_fs' and reach(n)&live]
    print('  other entries sharing these leaves:',', '.join(others))
    on=ablate.transform(src,lib,'FRQ'); off=ablate.transform(src,lib,'FRQ',enabled=False)
    (J/'out'/f'{lib}.metal').write_text(on); (J/'tmp'/f'{lib}.off.metal').write_text(off); (J/'tmp'/f'{lib}.f.metal').write_text(src)
    d=list(difflib.unified_diff(src.splitlines(1),on.splitlines(1),f'F/{lib}.metal',f'FRQ/{lib}.metal'))
    (J/f'{lib}.diff').write_text(''.join(d))
    add=[x for x in d if x[0]=='+' and x[:3]!='+++']; rem=[x for x in d if x[0]=='-' and x[:3]!='---']
    want(f'{lib}: 6 leaf opening lines split, 6 early returns + 1 constant, no other text changed',len(rem)==6 and all(x[1:].startswith(') {    ') for x in rem) and sum('if (FRQ' in x for x in add)==6 and sum('constant bool FRQ' in x for x in add)==1 and re.sub(r'\s','',''.join(x[1:] for x in rem))==re.sub(r'\s|if\(FRQ_FACADE_NO_RT\)returnmetal::float2\(\w+,-1\.0f\);|constantboolFRQ_FACADE_NO_RT=true;','',re.sub(r'\s','',''.join(x[1:] for x in add))))
    back=re.sub(r'\n    if \(FRQ_FACADE_NO_RT\) return [^\n]*\n','',on).replace('constant bool FRQ_FACADE_NO_RT = true;\n\n','')
    want(f'{lib}: removing inserts restores F bytes',back==src)
    want(f'{lib}: on/off differ only in constant',on.replace(' = true;\n\nmetal::float2 airHit',' = false;\n\nmetal::float2 airHit')==off)
    print('  sha256',lib,hashlib.sha256(on.encode()).hexdigest())
    for bad,why in ((on,'already transformed'),(src.replace('rayBias_3','rb',1),'changed leaf')):
        try: ablate.transform(bad,lib,'FRQ'); want(f'{lib}: rejects {why}',0)
        except ValueError: want(f'{lib}: rejects {why}',1)
for lib in ablate.UNCHANGED:
    t=(F/f'{lib}.metal').read_text(); want(f'{lib}: unchanged',ablate.transform(t,lib,'FRQ')==t)
for a,l in (('F','daylight'),('FRQ','dayligth')):
    try: ablate.transform('',l,a); want(f'rejects {a}/{l}',0)
    except ValueError: want(f'rejects {a}/{l}',1)
with open(J/'queries.csv','w',newline='') as f:
    w=csv.writer(f); w.writerow('library caller line callee kind source'.split()); w.writerows(rows)
print('ALL PASS' if ok else 'FAILED'); sys.exit(not ok)
