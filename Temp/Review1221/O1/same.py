import re
A=['gpu.rs','post.rs']+['gpu/'+x for x in ['stream.rs','crowns.rs','surf.rs','flight_rays.rs','traffic.rs']]
B=['apple/'+x+'.rs' for x in 'render scene trace geometry effects ray mirror_crop camera pipeline frame inputs'.split()]
def fns(fs):
    d={}
    for f in fs:
        for i,l in enumerate(open(f),1):
            m=re.match(r'\s*(?:pub(?:\([^)]*\))? )?(?:const |async |unsafe )*fn ([a-z_0-9]+)',l)
            if m: d.setdefault(m[1],[]).append(f'{f}:{i}')
    return d
a,b=fns(A),fns(B)
for k in sorted(set(a)&set(b)): print(k,a[k],b[k])
lines=lambda fs:[ (l.strip()) for f in fs for l in open(f) if len(l.strip())>14 and not l.strip().startswith('//')]
la,lb=lines(A),set(lines(B)); print(len(la),sum(x in lb for x in la))
