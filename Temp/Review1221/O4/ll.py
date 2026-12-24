import re,sys,collections
def fns(p):
    cur=None;out={}
    for l in open(p):
        m=re.match(r'define .*?@("?[\w.$]+"?)\(',l)
        if m: cur=m.group(1);out[cur]=[l];continue
        if cur: out[cur].append(l)
        if l.startswith('}'): cur=None
    return out
A=fns('air/F.ll');B=fns('air/F-nolb.ll')
def st(b):
    s=''.join(b)
    return dict(n=len(b),br=len(re.findall(r'\bbr i1',s)),vol=len(re.findall('volatile',s)),al=len(re.findall('alloca',s)),call=len(re.findall(r'\bcall\b',s)),sample=len(re.findall('air.sample_texture',s)),phi=len(re.findall(' phi ',s)))
tot=collections.Counter()
for k in A:
    a=st(A[k]);b=st(B.get(k,[]))
    if a['vol'] or a['n']!=b['n']: print(k[:60],a,'|| nolb',b)
print(len(A),len(B))
