import struct,sys
S='/Volumes/SkyArcStorage/Workspace/SkyArcEngine/'
W,H,X0,Z0=292,322,64,-5536
g=open(S+'graphics/assets/atlas148/grade.f32','rb').read()
def post(i,j,l):
    v=struct.unpack_from('<f',g,8*(j*W+i)+l)[0]
    return v if v==v and abs(v)<1e30 else None
def floor(x,z):
    i,j=int((x-X0)//16),int((z-Z0)//16)
    if not(0<=i<W-1 and 0<=j<H-1): return None
    hs=[post(i+a,j+b,0) for a in(0,1) for b in(0,1)]; ws=[post(i+a,j+b,4) for a in(0,1) for b in(0,1)]
    h=max([v for v in hs if v is not None]+[-99]); w=max([v for v in ws if v is not None]+[-99])
    return max(h,w)
b=open(S+'maps/02-Kovik-v5/beacons.bin','rb').read()
BEA=[struct.unpack_from('<4f',b,i*16) for i in range(len(b)//16)]
if __name__=='__main__':
    tops={}
    for x,y,z,r in BEA: tops.setdefault(round(y,1),[]).append((round(x),round(z)))
    for y in sorted(tops): xs=[p[0] for p in tops[y]];zs=[p[1] for p in tops[y]]; print(y,len(tops[y]),min(xs),max(xs),min(zs),max(zs))
    print('lake c',floor(2400,-3200),'old',floor(1484,-2975))
