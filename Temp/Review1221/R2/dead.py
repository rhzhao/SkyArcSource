import json,re,collections,os,sys
def spans(fn):
    out=collections.defaultdict(set)
    src={}
    for l in open(fn):
        try:j=json.loads(l)
        except: continue
        if j.get('reason')!='compiler-message':continue
        m=j['message']
        if not m.get('code') or m['code']['code']!='dead_code':continue
        for s in m['spans']:
            if not s['is_primary']: continue
            f=s['file_name']
            if not f.endswith('.rs') or not os.path.exists(f):continue
            L=src.setdefault(f,open(f).read().split('\n'))
            i=s['line_start']-1
            # extend item to matching close brace or ;
            depth=0;k=i;started=False
            if re.search(r'^\s*(pub(\([^)]*\))?\s+)?(unsafe |const |extern "C" )*(fn|struct|enum|const|static|type|trait|impl|use|mod)\b',L[i]):
                while k<len(L):
                    for c in L[k]:
                        if c in '{[(':depth+=1;started=True
                        elif c in '}])':depth-=1
                    if (depth==0) and (L[k].rstrip().endswith((';','}'))): break
                    k+=1
            out[f].update(range(i,k+1))
    return out
fs=sys.argv[1:]
for fn in fs:
    o=spans(fn);tot=0
    print(fn)
    for f in sorted(o):
        n=len(o[f]);T=open(f).read().count('\n');tot+=n
        if n>20: print('  ',f,n,'/',T)
    print('  total',tot)
