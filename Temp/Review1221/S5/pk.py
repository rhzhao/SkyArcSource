import collections,math
exec(open('tri.py').read().split('tot=0;')[0])
def eq(a,b):return all(abs(x-y)<2e-3 for x,y in zip(a,b))
cat=collections.Counter();catl=collections.defaultdict(collections.Counter);ex=collections.defaultdict(collections.Counter);tot=0
def T(f):return len(f[3])-2
per={}
for pk in packs:
    before=collections.Counter(cat)
    F=list(parse(G+pk+'.z'));i=0;N=len(F)
    while i<N:
        lod,k,col,p=F[i]
        ring=0
        if len(p)==4 and i+3<N and all(len(F[i+j][3])==4 and F[i+j][0]==lod and F[i+j][1]==k and F[i+j][2]==col for j in range(4)) and all(eq(F[i+j][3][3],F[i+(j+1)%4][3][0]) for j in range(4)):
            h=ln(sub(p[1],p[0]));w1=ln(sub(p[3],p[0]));w2=ln(sub(F[i+1][3][3],F[i+1][3][0]))
            n=4;tri=8
            if i+4<N and len(F[i+4][3])==4 and F[i+4][0]==lod and F[i+4][1]==k and all(any(eq(v,F[i+j][3][1]) or eq(v,F[i+j][3][2]) for j in range(4)) for v in F[i+4][3]):
                n=5;tri=10
            a,b,c=sorted((h,w1,w2))
            if c<0.35: s='tiny block (<0.35m all sides)'
            elif b<0.35: s='rod/mullion/post (two sides <0.35m)' 
            elif a<0.35: s='thin slab (one side <0.35m): pane/band/sill/sign'
            elif a<1.0: s='box, min side 0.35-1m'
            else: s='massing box (all sides >=1m)'
            if s.startswith('rod'): s+= ' vertical' if h==c else ' horizontal'
            if s.startswith('thin'):
                s+= ' [flat horizontal: eave/sill/balcony]' if h<0.35 else ' [vertical thin: pane/shutter/wall leaf]'
            cat[s]+=tri;catl[lod][s]+=tri;ex[s][(k,'#%02x%02x%02x'%col, round(a,2),round(b,1),round(c,1))]+=1
            tot+=tri;i+=n
        else:
            t=len(p)-2;s='loose faces (roofs, planes, walls, cylinders >4 sides)'
            cat[s]+=t;catl[lod][s]+=t;tot+=t;i+=1
    per[pk]=cat-before
for p,d in per.items():
    n=sum(d.values());rod=sum(v for k,v in d.items() if k.startswith(('rod','tiny')));th=sum(v for k,v in d.items() if k.startswith('thin'))
    print(p,n,'rod+tiny %.1f%% thin %.1f%%'%(100*rod/n,100*th/n))
raise SystemExit
for s,v in cat.most_common():print(f'{v:9d} {100*v/tot:5.1f}% {s}')
for l in sorted(catl):
    n=sum(catl[l].values());print('lod',l,n,[(s[:40],round(100*v/n,1)) for s,v in catl[l].most_common(5)])
for s,c in ex.items():
    if s.startswith(('rod','thin','tiny')):print(s,c.most_common(5))
