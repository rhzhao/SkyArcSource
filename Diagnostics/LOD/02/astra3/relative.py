import struct,math,glob
for path in sorted(glob.glob('n1/*.lod')):
 b=open(path,'rb').read()
 raw=open("../../01/data/pages/"+path[3:-3]+"bin","rb").read()
 def at(f,o):return struct.unpack_from('<'+f,b,o)
 nc,nt,np,nf,_,_,_,ng,ns=at('9I',8)
 t=44+72*nc; nxt=t+16*nt; sp=nxt+16*nt+24*ng
 def pt(v):return at('3f',sp+12*(v-2**31 if v>=2**31 else ns+v))
 def rgb(f):
  if f>=nf:return at('3f',sp+12*(ns+np)+4*nf+16*(f-nf)+4)
  vertex=at('I',sp+12*(ns+np)+4*f)[0]
  return struct.unpack_from("<3f",raw,44*vertex+44)
 print("snap",sum(at("f",nxt+16*nt+24*i+20)[0]>0.99 for i in range(ng)),ng)
 par={};bad=[];res=[];outside=[]
 for i in range(nc):
  x,y,z,r,*_,first,count,lev,g=at('14f4I',44+i*72)
  if lev:
   for j in range(first,first+count):
    a,c,d,f=at('4I',t+16*j)
    par.setdefault((at('16s',60+i*72),tuple(sorted([a,c,d]))),set()).add(f)
 for i in range(nc):
  x,y,z,r,*_,first,count,lev,g=at('14f4I',44+i*72)
  if g==2**32-1:continue
  for j in range(first,first+count):
   a,c,d,f=at('4I',nxt+16*j)
   if any(math.dist(pt(v),(x,y,z))>r for v in (a,c,d)):outside.append((max(math.dist(pt(v),(x,y,z))-r for v in (a,c,d)),j))
   if len({a,c,d})!=3:continue
   if max(a,c,d)>=2**31:
    p,q,s=map(pt,[a,c,d]);u=[h-k for h,k in zip(q,p)];v=[h-k for h,k in zip(s,p)]
    area=math.hypot(*(u[k]*v[k-1]-u[k-1]*v[k] for k in range(3)))/2
    if area:res.append((area/at("f",44+i*72+52)[0]**2,j,area))
   else:
    fs=par.get((at('16s',76+i*72),tuple(sorted([a,c,d]))),set())
    if f not in fs:bad.append((j,f,fs,rgb(f),[rgb(h) for h in fs]))
 print(path,len(bad),bad[:2],len(res),max(res,default=None),len(outside),max(outside,default=None))
