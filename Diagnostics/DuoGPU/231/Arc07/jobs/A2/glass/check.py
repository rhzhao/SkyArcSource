"""Static checks for HLP: edit scope, call sites, and that no derivative follows the gated call."""
import re,sys,difflib,hashlib
from pathlib import Path
J=Path(__file__).resolve().parent; sys.path.insert(0,str(J)); import candidate as C
F=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F')
ok=True
def want(n,x):
    global ok; ok&=bool(x); print('PASS' if x else 'FAIL',n)
def strip(s): return re.sub(r'//[^\n]*',lambda m:' '*len(m[0]),s)
def funcs(s):
    r={};d=0;last=0
    for i,c in enumerate(s):
        if c=='{':
            if d==0: st=i;head=s[last:i]
            d+=1
        elif c=='}':
            d-=1
            if d==0:
                h=re.sub(r'__attribute__\(\(\w+\)\)',' ',head); m=re.search(r'\b(\w+)\s*\(',h)
                if m and not re.search(r'\bstruct\s+\w+\s*$',head) and '=' not in h.split('(')[0]: r[m[1]]=(last,st,i+1)
                last=i+1
        elif c==';' and d==0: last=i+1
    return r
def deriv(t):
    out=re.findall(r'\b(?:dfdx|dfdy|fwidth|quad_\w+|simd_(?!is_helper)\w+)\s*\(|\bsample_compare\s*\(',t)
    for m in re.finditer(r'\.sample\s*\(',t):
        d=0
        for k in range(m.end()-1,len(t)):
            d+=(t[k]=='(')-(t[k]==')')
            if d==0: break
        if 'level(' not in t[m.start():k]: out.append('implicit .sample')
    return out
for lib in C.FROZEN:
    src=(F/f'{lib}.metal').read_text(); out=C.transform(src,lib); (J/'out').mkdir(exist_ok=True); (J/'out'/f'{lib}.metal').write_text(out)
    d=list(difflib.unified_diff(src.splitlines(1),out.splitlines(1),f'F/{lib}.metal',f'HLP/{lib}.metal')); (J/f'{lib}.diff').write_text(''.join(d))
    want(f'{lib}: one line replaced by two',sum(x[0]=='-' and x[:3]!='---' for x in d)==1 and sum(x[0]=='+' and x[:3]!='+++' for x in d)==2)
    want(f'{lib}: undo restores F',out.replace(C.NEW,C.OLD)==src)
    s=strip(out); fn=funcs(s); calls={n:{x for x in re.findall(r'\b(\w+)\s*\(',s[b:e]) if x in fn} for n,(a,b,e) in fn.items()}
    def reach(r):
        seen=set();q=[r]
        while q:
            n=q.pop()
            if n not in seen: seen.add(n);q+=calls[n]
        return seen
    R=reach('facade_fs'); up={n for n in R if 'facade_glass' in reach(n)}
    # everything textually after the gate / after each call on a path to facade_glass
    a,b,e=fn['facade_glass']; g=s.index('if (!metal::simd_is_helper_thread())',b)
    tails=[('facade_glass',s[g:e])]
    for n in up-{'facade_glass'}:
        _,b1,e1=fn[n]
        for m in re.finditer(r'\b(\w+)\s*\(',s[b1:e1]):
            if m[1] in up:
                p=b1+m.end(); t=s[p:e1]
                r=re.search(r'\n(\s*)return [^\n]*;\n',t)   # call blocks end in a return on the glass paths
                tails.append((f'{n}->{m[1]}@{s.count(chr(10),0,p)+1}',t))
    bad=[]
    for n,t in tails:
        D=set(deriv(t))
        for c in {x for x in re.findall(r'\b(\w+)\s*\(',t) if x in fn}:
            for k in reach(c):
                if deriv(s[fn[k][1]:fn[k][2]]): D.add(k)
        if D: bad.append((n,sorted(D)))
    want(f'{lib}: no derivative or implicit LOD after the gate on {len(tails)} tails; exceptions {bad}',not bad)
    want(f'{lib}: facade_glass reached only from fragment entries',all('fragment' in s[fn[n][0]:fn[n][1]] for n in fn if re.match(r'\s*(vertex|fragment|kernel)\b',s[fn[n][0]:fn[n][1]]) and 'facade_glass' in reach(n)))
    print('  entries reaching facade_glass:',[n for n in fn if re.match(r'\s*(vertex|fragment|kernel)\b',s[fn[n][0]:fn[n][1]]) and 'facade_glass' in reach(n)])
    print('  sha256',lib,hashlib.sha256(out.encode()).hexdigest())
    for badsrc,l in ((out,lib),(src+' ',lib),(src,'nope')):
        try: C.transform(badsrc,l); want('reject',0)
        except ValueError: want(f'{lib}: rejects bad input',1)
for l in C.UNCHANGED:
    t=(F/f'{l}.metal').read_text(); want(f'{l} unchanged',C.transform(t,l)==t)
print('ALL PASS' if ok else 'FAILED')
