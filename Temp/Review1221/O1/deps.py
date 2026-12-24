import re,os,collections,sys
root='.'
mods={}
for d,_,fs in os.walk(root):
    if 'bench218' in d: continue
    for f in fs:
        if f.endswith('.rs'):
            p=os.path.relpath(os.path.join(d,f),root)
            top=p.split('/')[0].replace('.rs','')
            mods.setdefault(top,[]).append(p)
dep=collections.defaultdict(lambda: collections.Counter())
where={}
for m,ps in mods.items():
    for p in ps:
        t=open(p).read()
        # strip tests? keep
        for i,l in enumerate(t.split('\n'),1):
            if l.strip().startswith('//'): continue
            for x in re.findall(r'crate::\{?([a-z_0-9]+)',l):
                dep[m][x]+=1; where.setdefault((m,x),f'{p}:{i}')
            for x in re.findall(r'\b(sky_(?:sim|world|aero|view|replay|host))\b',l):
                dep[m][x]+=1; where.setdefault((m,x),f'{p}:{i}')
            for x in re.findall(r'\b(wgpu|metal|winit|objc)::',l):
                dep[m][x]+=1; where.setdefault((m,x),f'{p}:{i}')
for m in sorted(mods):
    n=sum(len(open(p).read().split('\n')) for p in mods[m])
    print(m,n,{k:(v,where[(m,k)]) for k,v in dep[m].most_common()})
