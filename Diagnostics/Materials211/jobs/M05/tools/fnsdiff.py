import re,sys
def norm(s):
    s=re.sub(r'\b_e\d+\b','_e',s); s=re.sub(r'\btype_\d+\b','type',s)
    s=re.sub(r'\b([A-Za-z][A-Za-z0-9]*?)_+\d*\b',r'\1',s)
    return s
def funcs(path):
    t=open(path).read()
    out={}
    # top-level blocks: header line(s) ending with '{' at col 0 ... '\n}\n'
    for m in re.finditer(r'\n((?:[\w:<>,\s\[\]\(\)&\*]+?)\b(\w+)\(\n[^{]*?\{\n.*?\n\})\n',t,re.S):
        out.setdefault(m.group(2),[]).append(norm(m.group(1)))
    return out
a=funcs(sys.argv[1]); b=funcs(sys.argv[2])
changed=[k for k in set(a)|set(b) if a.get(k)!=b.get(k)]
print('functions base',len(a),'test',len(b),'changed:',sorted(changed))
