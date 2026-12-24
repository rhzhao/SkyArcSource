import re,sys
def end(s,i):
    d=0
    for j in range(i,len(s)):
        if s[j]=='{':d+=1
        elif s[j]=='}':
            d-=1
            if d==0: return j
    return len(s)-1
for f in sys.argv[1:]:
    s=open(f).read(); res=[]
    for m in re.finditer(r'(?m)^[ \t]*(?:pub(?:\([^)]*\))? )?(?:unsafe )?fn (\w+)',s):
        b=s.find('{',m.end()); 
        a=s[:m.start()].count('\n')+1; z=s[:end(s,b)].count('\n')+1
        res.append((z-a+1,a,m.group(1)))
    print(f, len(res), 'fns; top:', ', '.join(f'{n}@{a}={l}' for l,a,n in sorted(res,reverse=True)[:14]))
