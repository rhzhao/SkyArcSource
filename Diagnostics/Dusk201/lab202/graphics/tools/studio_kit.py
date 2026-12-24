"""Factor Blender facades and survey poses into reusable local-space meshes.
Run after facades.py. Authoring data is left intact for catalogue exports.
"""
from collections import Counter,defaultdict
from pathlib import Path
from struct import pack,unpack_from,iter_unpack
import io,json,math,runpy,zlib
import numpy as np

a=Path('graphics/assets')
poses=json.loads(Path('.local/catalog/era-poses.json').read_text())
encode=runpy.run_path('graphics/tools/eras.py')['encode']
names=json.loads((a/'facades.json').read_text())['groups']
home=lambda k:k.startswith('house-')
remove=Counter(encode(m) for k,rows in poses.items() if home(k) for r in rows for m in r)
def save(name,data):
    (a/(name+'.bin')).write_bytes(data)
raw=zlib.decompress((a/'district-era.bin').read_bytes())
key,nv,ni,nb,p,e=unpack_from('<6I',raw)
i=24+28*p+4*e
stream=bytearray(raw[:i])
shapes={}
for b in range(nb):
    n,h,c=unpack_from('<3I',raw,i)
    i+=12
    shapes[b]=(np.frombuffer(raw,'<f4',n*3,i).reshape(-1,3),np.frombuffer(raw,'<u4',h,i+n*12))
    j=i+n*12+4*h
    rest=bytearray()
    for r in range(j,j+c*52,52):
        record=raw[r:r+52]
        canonical=pack('<12f4B',*(x or 0 for x in unpack_from('<12f4B',record)))
        if remove[b,record]:remove[b,record]-=1
        elif remove[b,canonical]:remove[b,canonical]-=1
        else:rest.extend(record)
    kept=len(rest)//52
    nv-=(c-kept)*n;ni-=(c-kept)*h
    stream+=pack('<3I',n,h,kept)+raw[i:j]+rest
    i=j+c*52
assert i==len(raw) and sum(remove.values())==0
stream[4:12]=pack('<II',nv,ni)
stripped=zlib.compress(stream,6)
full=(a/'facades.bin').read_bytes()
nv,ni,num=unpack_from('<3I',full,8)
src=io.BytesIO(zlib.decompress(full[20:]))
rest=bytearray()
layers={}
groups=defaultdict(list)
def dims(row):
    m=row[1]
    return math.hypot(m[1],m[3]),math.hypot(m[7],m[9]),math.atan2(m[3],m[1])
for k,rows in names.items():
    for j,*_ in rows:
        hdr=src.read(20)
        v,t=unpack_from('<II',hdr)
        data=src.read(16*v+t*4)
        if home(k) or k.startswith('tower-'):
            layers[k,j]=(v,t,data)
        if not home(k):
            rest+=hdr+data
            continue
        nv-=v;ni-=t;num-=1
        row=poses[k][j]
        groups[k,not any(m[0]=='native-11' for m in row)].append((k,j))
assert not src.read()
faces=full[:8]+pack('<3I',nv,ni,num)+zlib.compress(rest,6)
def model(key):
    k,j=key
    row=poses[k][j]
    w,d,angle=dims(row)
    x,y,z=row[0][10:13]
    y+=row[0][5]/2
    c,s=math.cos(angle),math.sin(angle)
    xyz=[];rgba=[];idx=[];offset=0
    for m in row:
        b,payload=encode(m)
        pt,inds=shapes[b]
        pos=np.einsum("ij,jk->ik",pt,np.array(m[1:10]).reshape(3,3))+m[10:13]
        xyz.append(pos)
        col=np.array(list(payload[-4:]))
        # Convert survey square-law sRGB to the profile gamma convention.
        col[:3]=np.rint(255*(col[:3]/255.)**(2/2.2))
        rgba.append(np.tile(col,(len(pos),1)))
        idx.append(inds+offset);offset+=len(pos)
    v,t,data=layers[key]
    xyz.append(np.frombuffer(data,'<f4',4*v).reshape(-1,4)[:,:3])
    rgba.append(np.frombuffer(data,'u1',16*v).reshape(-1,16)[:,12:])
    idx.append(np.frombuffer(data,'<u4',t,16*v)+offset)
    pos=np.einsum("ij,jk->ik",np.concatenate(xyz)-[x,y,z],np.array([[c,0,-s],[0,1,0],[s,0,c]]))
    # Centimetres, with exact shared positions at profile seams.
    coords=np.rint(pos*100)
    assert np.abs(coords).max()<32767 and len(pos)<65536
    col=np.concatenate(rgba)
    indices=np.concatenate(idx)
    assert indices.max()<len(pos)
    vtx=np.column_stack([coords.astype('<i2').view('u1'),col.astype('u1')])
    return pack('<IIfff',len(pos),len(indices),w,d,pos[:,1].max())+vtx.tobytes()+indices.astype('<u2').tobytes()
models=[];sites=[]
for (k,flat),keys in sorted(groups.items()):
    def aspect(q):
        w,d,_=dims(poses[q[0]][q[1]])
        return w/d
    keys.sort(key=aspect)
    choices=[keys[(2*i+1)*len(keys)//16] for i in range(8)]
    for q in [('house-2',455),('house-2',130)]:
        if q in keys:choices[min(range(8),key=lambda n:abs(aspect(choices[n])-aspect(q)))]=q
    start=len(models)
    models.extend(model(q) for q in choices)
    for key0 in keys:
        row=poses[k][key0[1]]
        w,d,angle=dims(row)
        x,y,z=row[0][10:13]
        y+=row[0][5]/2
        slot=min(range(8),key=lambda n:abs(aspect(choices[n])-w/d))
        roof=row[3] if not flat else row[6]
        sites.append(pack('<6fI',x,y,z,w,d,angle,start+slot)+encode(row[1])[1][-4:]+encode(roof)[1][-4:])
homes=zlib.compress(b''.join(models+sites),9)
# Reuse a small selection of the original mid- and high-rise buildings.
towers=[]
for k in ['tower-0','tower-1','tower-2','tower-3','tower-5','tower-8']:
    for j,r in enumerate(poses[k]):
        w,d,_=dims(r)
        if max(w,d)<48 and len(r)>10 and r[0][0]=='native-3' and r[0][5]<3:
            block=model((k,j))
            if 35<unpack_from('<f',block,16)[0]<120:
                towers.append(block);break
assert len(sites)==1830 and len(models)==40 and len(towers)>=3
kit=b'SKYKIT02'+pack('<3I',len(models),len(towers),len(sites))+zlib.compress(b''.join(models+towers+sites),9)
before=(a/'district-era.bin').stat().st_size+len(full)-len(stripped)-len(faces)
print(dict(homes=len(sites),variants=len(models),towers=len(towers),before=before,after=len(homes)+20,ratio=before/(len(homes)+20),kit=len(kit)))
assert before>15*(len(homes)+20)
save('district-runtime',stripped);save('facades-runtime',faces);save('studio-kit',kit)
