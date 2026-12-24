import re,sys
root=sys.argv[1]; extra=sys.argv[2:]
names="waves common radiance illumination grove city_rays fire_shadow reflections sun district vapour air scene traffic spray battle deck facade".split()
src=""
for n in names:
    try: src+=open(f"{root}/{n}.wgsl").read()+"\n"
    except FileNotFoundError: print("missing",n)
for e in extra: src+=open(e).read()+"\n"
src=re.sub(r"//.*","",src)
fn={}; stage={}
for m in re.finditer(r"((?:@\w+(?:\([^)]*\))?\s*)*)fn (\w+)\(",src):
    i=src.index("{",src.index(")",m.end()) if False else m.end())
    # skip attribute braces: body is first { after return type
    d=0;j=i
    while True:
        d+= src[j]=="{"; d-= src[j]=="}"
        j+=1
        if d==0: break
    if m[2] in fn: print("DUPLICATE",m[2])
    fn[m[2]]=src[i:j]
    s=re.search(r"@(vertex|fragment|compute)",m[1] or "")
    if s: stage[m[2]]=s[1]
binds={m[3]:(m[1],m[2]) for m in re.finditer(r"@group\((\d)\)\s*@binding\((\d+)\)\s*var(?:<[^>]*>)?\s*(\w+)",src)}
def reach(f):
    seen=set();st=[f]
    while st:
        x=st.pop()
        if x in seen: continue
        seen.add(x)
        st+= [w for w in set(re.findall(r"\b(\w+)\s*\(",fn[x])) if w in fn]
    return seen
for e,s in stage.items():
    r=reach(e); used=sorted({binds[w] +(w,) for x in r for w in set(re.findall(r"\b\w+\b",fn[x])) if w in binds})
    g1=[u[2] for u in used if u[0]!="0"]
    print(s[:4],e,"g1:",g1, "DERIV" if s=="vertex" and any(re.search(r"\b(fwidth|dpdx|dpdy|textureSample)\(",fn[x]) for x in r) else "")
calls=set(re.findall(r"\b([a-z_]\w*)\s*\(",src)); print("undefined?",sorted(c for c in calls if c not in fn))
print({k:src.count(k) for k in "{}()"})
