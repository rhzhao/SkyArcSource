# lowered()/stump() of demolition.rs on every real box of a building that may fall.
import zlib,struct,csv
R='/Volumes/SkyArcStorage/Workspace/SkyArcBattle/2-12/'
own=zlib.decompress(open(R+'crates/sky-world/src/battle/registry/owners.bin','rb').read());o=8
def u(n):
    global o
    v=struct.unpack_from('<%dI'%n,own,o);o+=4*n;return v
reg={int(r['id']):r for r in csv.DictReader(open(R+'crates/sky-world/src/battle/registry/registry.csv'))}
B=[]
for n in ['atlas150/01','atlas150/02','atlas152/03','atlas152/04','atlas150/05','atlas152/06','atlas150/07','atlas154/08']:
    raw=zlib.decompress(open(R+f'graphics/assets/{n}.z','rb').read())
    nf,nr,nb,nl,na=u(5);u(2*nr);ids=u(nb);u(nl);u(na)
    F,V,I=struct.unpack_from('<3I',raw,8);p=20
    for _ in range(F):
        m=raw[p+2];p+=6+12*raw[p]+(12 if 24<=m<=27 else 0)
    p+=4
    for i,id in enumerate(ids):
        s=struct.unpack_from('<12f',raw,p+48*i)
        if 0<id<=1571: B.append((id,s[1]-s[4],s[1]+s[4]))
def stump(id,c):
    b,h=float(reg[id]['base']),float(reg[id]['height']);r=b+.5*min(max(.16*h,.5),13)
    f=min(max((c-.48)/.38,0),1);return b,r+(b+h-r)*(1-f*f),r
def new(lo,hi,s,ID):
    b,c,r=s;t=min(hi,c)
    if t==hi:return lo,hi
    w=min(hi,b+float(reg[ID]['height']));k=min(max((w-t)/(w-r),0),1);return lo+min(b-lo,0)*k,t
def old(lo,hi,s,ID):
    b,c,r=s;t=min(hi,c)
    return (min(lo,b) if t<hi and t-lo<1 else lo),t
def worst(f,boxes):
    w=(0,);thin=9e9
    for id,lo,hi in boxes:
        q=f(lo,hi,stump(id,.3),id)
        for i in range(301,1001):
            n=f(lo,hi,stump(id,i/1000),id);w=max(w,(abs(n[0]-q[0]),id,'bottom',i/1000),(abs(n[1]-q[1]),id,'top',i/1000));thin=min(thin,n[1]-n[0]);q=n
    return w,'thinnest',round(thin,3)
two=[b for b in B if b[0] in(29,74)]
for b in B:
    if b[0]==1455: print('1455 box',b[1:],'at .3',new(*b[1:],stump(1455,.3),1455))
print(len(B),'boxes; hanging more than 1 m above the plot:',sum(b[1]>float(reg[b[0]]['base'])+1 for b in B))
for name,s in(('29 and 74',two),('all',B)):
    print(name,'draft',worst(old,s));print(name,'final',worst(new,s))
for id,lo,hi in two:
    print(id,'box',round(lo,2),round(hi,2),'ruin',[round(v,2) for v in new(lo,hi,stump(id,1),id)])
print('29 at .804/.805',*[[round(v,2) for v in f(*two[0][1:],stump(29,c),29)] for f in(old,new) for c in(.804,.805)])
