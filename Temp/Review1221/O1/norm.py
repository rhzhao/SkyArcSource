import re,sys,difflib
def n(p):
    out=[]
    for l in open(p):
        l=re.sub(r'\b([A-Za-z_]\w*?)_\d+\b',r'\1',l); l=re.sub(r'\bsize\d+\b','size',l); l=re.sub(r'\be\d+\b','e',l)
        out.append(l.strip())
    return out
a=n(sys.argv[1]);b=n(sys.argv[2])
s=difflib.SequenceMatcher(None,a,b,autojunk=False)
d=[o for o in s.get_opcodes() if o[0]!='equal']
print(len(d),'hunks; -',sum(o[2]-o[1] for o in d),'+',sum(o[4]-o[3] for o in d))
for o in d[:60]:
    print(o[0],o[1],o[2],o[3],o[4], '|', (a[o[1]] if o[2]>o[1] else '')[:90],'=>',(b[o[3]] if o[4]>o[3] else '')[:90])
