import zlib,struct,sys,collections,math
G='/Volumes/SkyArcStorage/Workspace/SkyArcEngine/graphics/assets/'
packs=['atlas150/01','atlas150/02','atlas152/03','atlas152/04','atlas150/05','atlas152/06','atlas150/07','atlas154/08']
def parse(path):
    d=zlib.decompress(open(path,'rb').read()); assert d[:8]==b'KOVIK005'
    nf,nv,ni=struct.unpack_from('<3I',d,8); o=20
    for _ in range(nf):
        n,lod,k,r,g,b=d[o:o+6];o+=6
        p=[struct.unpack_from('<3f',d,o+12*i) for i in range(n)];o+=12*n
        if 24<=k<=27:o+=12
        yield lod,k,(r,g,b),p
def sub(a,b):return (a[0]-b[0],a[1]-b[1],a[2]-b[2])
def cr(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def ln(a):return math.sqrt(sum(x*x for x in a))
W=[0.05,0.1,0.2,0.4,0.8,1.6,4,1e9]
def bucket(w):
    for i,e in enumerate(W):
        if w<e:return i
tot=0;bylod=collections.Counter();bymat=collections.defaultdict(lambda:[0]*len(W));bw=[0]*len(W);bw_lod=collections.defaultdict(lambda:[0]*len(W))
area=collections.Counter();kinds=collections.Counter();verts=0;box6=collections.Counter()
for pk in packs:
    prev=None;c=0
    for lod,k,col,p in parse(G+pk+'.z'):
        verts+=len(p)
        for t in ([(0,1,2)] if len(p)==3 else [(0,1,2),(0,2,3)]):
            a,b,cc=[p[i] for i in t]
            A=ln(cr(sub(b,a),sub(cc,a)))/2
            L=max(ln(sub(b,a)),ln(sub(cc,b)),ln(sub(a,cc)))
            w=2*A/L if L else 0
            i=bucket(w);tot+=1;bylod[lod]+=1;bymat[k][i]+=1;bw[i]+=1;bw_lod[lod][i]+=1;area[k]+=A;c+=1
    kinds[pk]=c
print('total tris',tot,'verts',verts);print('per pack',dict(kinds))
print('lod',dict(sorted(bylod.items())))
print('width buckets m',W);print(bw,[round(100*x/tot,1) for x in bw])
for l in sorted(bw_lod):print(' lod',l,[round(100*x/bylod[l],1) for x in bw_lod[l]])
print('material: tris, %, cum area m2, width hist%')
for k,v in sorted(bymat.items(),key=lambda kv:-sum(kv[1]))[:24]:
    s=sum(v);print(k,s,round(100*s/tot,1),int(area[k]),[round(100*x/s) for x in v])
