import os,re,sys,csv,collections,json
E='/Volumes/SkyArcStorage/Workspace/SkyArcEngine'; G=E+'/graphics/src'
OUT='/Volumes/SkyArcStorage/SideChat/2026-12-21-Review/agents/S3-edges.csv'
TMP='/Volumes/SkyArcStorage/Temp/Review1221/S3'

def strip(s):
    # remove comments and string/char literal contents, keep newlines
    out=[];i=0;n=len(s)
    while i<n:
        c=s[i]
        if s.startswith('//',i):
            j=s.find('\n',i); j=n if j<0 else j; i=j; continue
        if s.startswith('/*',i):
            j=s.find('*/',i+2); j=n if j<0 else j+2; out.append('\n'*s.count('\n',i,j)); i=j; continue
        m=re.compile(r'b?r(#*)"').match(s,i)
        if m and (i==0 or not (s[i-1].isalnum() or s[i-1]=='_')):
            end='"'+m.group(1); j=s.find(end,m.end()); j=n if j<0 else j+len(end)
            out.append('""'+'\n'*s.count('\n',i,j)); i=j; continue
        if c=='"':
            j=i+1
            while j<n and s[j]!='"': j+=2 if s[j]=='\\' else 1
            out.append('""'+'\n'*s.count('\n',i,j+1)); i=j+1; continue
        if c=="'":
            m=re.compile(r"'(\\.[^']*|[^\\'\n])'").match(s,i)
            if m: out.append("' '"); i=m.end(); continue
        out.append(c);i+=1
    return ''.join(out)

def block_end(s,i):
    d=0
    for j in range(i,len(s)):
        if s[j]=='{': d+=1
        elif s[j]=='}':
            d-=1
            if d==0: return j+1
    return len(s)

def split_tests(s):
    """return (prod, test) - removes items under cfg(test)/cfg(all(test..)) and #[test] fns"""
    spans=[]
    for m in re.finditer(r'#\[(?:cfg\((?:test|all\(\s*test)[^\]]*\)|test)\]',s):
        if any(a<=m.start()<b for a,b in spans): continue
        k=m.end()
        # skip further attributes
        while True:
            a=re.compile(r'\s*#\[[^\]]*\]').match(s,k)
            if not a: break
            k=a.end()
        br=s.find('{',k); sc=s.find(';',k)
        if br<0 or (sc>=0 and sc<br): end=sc+1
        else: end=block_end(s,br)
        spans.append((m.start(),end))
    prod=[];test=[];p=0
    for a,b in spans:
        prod.append(s[p:a]); test.append(s[a:b]); p=b
    prod.append(s[p:])
    return ''.join(prod),'\n'.join(test)

files={}
for d,_,fs in os.walk(G):
    for f in fs:
        if f.endswith('.rs'):
            p=os.path.join(d,f); files[os.path.relpath(p,G)]=p
included={'apple/review_conditions.rs':'apple::review'}
def modname(rel):
    if rel in ('lib.rs',): return 'crate'
    if rel=='main.rs': return 'bin_dev'
    if rel=='apple_main.rs': return 'bin_apple'
    if rel=='window_test.rs': return 'bin_dev::window_test'
    if rel in included: return included[rel]
    return rel[:-3].replace('/mod','').replace('/','::')
mods={}
for rel,p in sorted(files.items()):
    mods.setdefault(modname(rel),[]).append(rel)
names=set(mods)
# aliases created by #[path]
alias={'apple::effects::surf':'gpu::surf','atlas::timing':'mobile::timing',
       'world::proxy_replay::route':'apple::route','gpu::arc49':'EXT:graphics/external_aircraft.rs',
       'apple::proxy_metal_check':'EXT:bench/render020'}

def parent(m):
    if m=='crate': return None
    return m.rsplit('::',1)[0] if '::' in m else 'crate'

def expand(tree):
    tree=tree.strip()
    i=tree.find('{')
    if i<0: return [re.split(r'\s+as\s+',tree)[0].strip()]
    head=tree[:i]; body=tree[i+1:block_end(tree,i)-1]
    parts=[];d=0;cur=''
    for c in body:
        if c=='{': d+=1
        if c=='}': d-=1
        if c==',' and d==0: parts.append(cur);cur=''
        else: cur+=c
    parts.append(cur)
    res=[]
    for part in parts:
        if part.strip():
            for e in expand(part): res.append(head+e)
    return res

def inline_mod_depth(src,pos):
    # number of inline `mod x {` blocks enclosing pos (affects super::)
    d=0
    for m in re.finditer(r'\bmod\s+\w+\s*\{',src):
        if m.start()<pos<block_end(src,m.end()-1): d+=1
    return d

def resolve(path,cur,depth=0):
    seg=[x.strip() for x in path.split('::') if x.strip()]
    if not seg: return None
    if seg[0] in ('crate','sky_arc'):
        if seg[0]=='crate' and cur.startswith('bin_'): base=['bin_dev']
        else: base=[]
        rest=seg[1:]
    elif seg[0]=='self': base=cur.split('::') if cur!='crate' else []; rest=seg[1:]
    elif seg[0]=='super':
        base=cur.split('::') if cur!='crate' else []
        k=0
        while k<len(seg) and seg[k]=='super': k+=1
        up=k-depth
        if up>0: base=base[:-up] if up<=len(base) else []
        rest=seg[k:]
    else:
        child=(seg[0] if cur=='crate' else cur+'::'+seg[0])
        if child in names or child in alias: base=cur.split('::') if cur!='crate' else []; rest=seg
        elif cur=='bin_dev' and 'bin_dev::'+seg[0] in names: base=['bin_dev']; rest=seg
        else: return None
    full=base+rest
    for k in range(len(full),0,-1):
        c='::'.join(full[:k])
        if c in alias: return alias[c]
        if c in names: return c
    return 'crate'

edges=collections.Counter(); tedges=collections.Counter(); cross=collections.Counter()
info={}
for m,rels in mods.items():
    raw=''.join(open(files[r]).read() for r in rels)
    s=strip(raw); prod,test=split_tests(s)
    if m in ('world::proxy','world::proxy_replay','apple::review'): prod,test='',s
    info[m]=dict(files=rels,lines=raw.count('\n'),prod=prod.count('\n'),
        pub=len(re.findall(r'(?m)^\s*pub\s+(?:async\s+)?(?:unsafe\s+)?(?:const\s+|static\s+|fn\s+|struct\s+|enum\s+|trait\s+|type\s+|mod\s+|use\s+)',prod)),
        pubr=len(re.findall(r'(?m)^\s*pub\([^)]*\)\s+(?:unsafe\s+)?(?:const\s+|static\s+|fn\s+|struct\s+|enum\s+|trait\s+|type\s+|mod\s+|use\s+)',prod)))
    for src,tgt in ((prod,edges),(test,tedges)):
        aliases={}
        uses=[]
        def take(mm):
            uses.append((mm.group(1),mm.start())); return ' '*0
        body=re.sub(r'(?<![\w])use\s+([^;]+);',take,src)
        for tree,pos in uses:
            dp=inline_mod_depth(src,pos) if src is prod else 1 if tree.strip().startswith('super') else 0
            for path in expand(re.sub(r'\s+',' ',tree)):
                t=resolve(path,m,dp)
                if t:
                    if t!=m: tgt[(m,t)]+=1
                    last=path.split('::')[-1].strip()
                    if last=='self': last=path.split('::')[-2].strip()
                    if last!='*': aliases[last]=t
                head=path.split('::')[0]
                if head.startswith('sky_') and head!='sky_arc' and src is prod: cross[(m,head)]+=1
        for mm in re.finditer(r'(?<![\w:])((?:(?:crate|super|self|sky_arc)::|[a-z_][a-z0-9_]*::)(?:\w+::)*\w+)',body):
            path=mm.group(1); head=path.split('::')[0]
            if head.startswith('sky_') and head!='sky_arc' and src is prod: cross[(m,head)]+=1
            dp=inline_mod_depth(body,mm.start()) if src is prod else (1 if head=='super' else 0)
            if head in aliases:
                base=aliases[head]; full=base+'::'+path.split('::',1)[1]
                t=base if base.startswith('EXT') else resolve('crate::'+full.replace('crate::',''),'crate') if base!='crate' else resolve('crate::'+path.split('::',1)[1],m)
            else: t=resolve(path,m,dp)
            if t and t!=m: tgt[(m,t)]+=1

with open(OUT,'w') as f:
    w=csv.writer(f); w.writerow(['from','to','refs','scope','kind'])
    for scope,c in (('prod',edges),('test',tedges)):
        for (a,b),n in sorted(c.items()):
            kind='child->parent' if b==parent(a) or a.startswith(b+'::') else 'parent->child' if b.startswith(a+'::') else 'lateral'
            w.writerow([a,b,n,scope,kind])

def scc(E_):
    g=collections.defaultdict(set)
    for a,b in E_: g[a].add(b)
    idx={};low={};st=[];on=set();res=[];sys.setrecursionlimit(10000)
    def go(v):
        idx[v]=low[v]=len(idx);st.append(v);on.add(v)
        for w in g[v]:
            if w not in idx: go(w);low[v]=min(low[v],low[w])
            elif w in on: low[v]=min(low[v],idx[w])
        if low[v]==idx[v]:
            c=[]
            while True:
                w=st.pop();on.discard(w);c.append(w)
                if w==v: break
            if len(c)>1: res.append(sorted(c))
    for v in list(g):
        if v not in idx: go(v)
    return sorted(res,key=len,reverse=True)
print('modules',len(mods),'prod edges',len(edges),'test edges',len(tedges))
print('SCC all prod:',scc(edges))
lat=[(a,b) for a,b in edges if not (a.startswith(b+'::') or b.startswith(a+'::') or a=='crate' or b=='crate')]
print('SCC excluding ancestor/descendant edges:',scc(lat))
def top(m): return m.split('::')[0]
te=collections.Counter()
for (a,b),n in edges.items():
    if b.startswith('EXT'): continue
    if top(a)!=top(b): te[(top(a),top(b))]+=n
print('SCC top-level:',scc(te))
print('TOP adjacency')
for a in sorted({a for a,b in te}):
    print(' ',a,'->',', '.join(f'{b}({te[(a,b)]})' for (x,b) in sorted(te) if x==a))
fi=collections.Counter();fo=collections.Counter()
for a,b in edges: fo[a]+=1;fi[b]+=1
print('fan-in',fi.most_common(15));print('fan-out',fo.most_common(15))
print('mutual pairs',sorted({tuple(sorted(p)) for p in edges if (p[1],p[0]) in edges}))
print('cross crate',sorted(cross.items()))
print('--modules')
for m,i in sorted(info.items()): print(f"{m}|{i['lines']}|{i['prod']}|{i['pub']}|{i['pubr']}|in {fi[m]}|out {fo[m]}|{','.join(i['files'])}")
