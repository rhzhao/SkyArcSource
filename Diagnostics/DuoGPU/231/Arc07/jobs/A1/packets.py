"""Derive immutable A1 evidence from f230 assets. Recheck D1 clustering and
feature counts independently, with no geometry changes. Output CPU tables only.
"""
import csv, os, hashlib, struct, zlib, math, sys
from collections import Counter,defaultdict
from pathlib import Path
import numpy as np
from policy import PACK, B, D1, classify, candidate

def rows(path):
    with Path(path).open(encoding='utf-8-sig') as f: return list(csv.DictReader(f))
def emit(path,data):
    with open(path,'w',newline='') as f:
        out=csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n')
        out.writeheader()
        out.writerows(data)
def sha(data): return hashlib.sha256(data).hexdigest()
def check_pins():
    frozen={p:h for h,p in (line.split('  ',1) for line in (D1/'frozen.sha256').read_text().splitlines())}
    for f in list(PACK.values())+[B/'graphics/src/world.rs', B/'graphics/src/world/kovik.rs', B/'graphics/src/world/survey.rs']:
        old=next(v for p,v in frozen.items() if p.endswith('/graphics/'+str(f.relative_to(B/'graphics'))))
        assert sha(f.read_bytes())==old, f
    for line in Path('prereg.sha256').read_text().splitlines():
        h,p=line.split('  ',1)
        assert sha(Path(p).read_bytes())==h

def read_faces(data):
    tag,nf,nv,ni=struct.unpack_from('<8sIII',data)
    assert tag==b'KOVIK005'
    pos=20
    offsets=np.empty(nf,dtype=np.int32)
    for j in range(nf):
        offsets[j]=pos
        n,k=data[pos],data[pos+2]
        assert n in (3,4) and data[pos+1]<=3 and k<=127
        pos+=6+n*12+(12 if 24<=k<=27 else 0)
    digest=sha(memoryview(data)[20:pos])
    for width in [12,4,9]:
        count=struct.unpack_from('<I',data,pos)[0]
        pos+=4+4*width*count
    assert pos==len(data)
    raw=np.frombuffer(data,np.uint8)
    sizes=raw[offsets]
    assert sizes.sum()==nv and (sizes-2).sum()*3==ni
    return offsets,sizes,raw[offsets+1],raw[offsets+2],digest

def page_points(data,off,n):
    # Header and ribbon records leave offsets 2-byte aligned. Read as two
    # u16 words per f32. Duplicate first point to pad triangles for bounds only.
    assert (off%2==0).all()
    words=np.frombuffer(data,'<u2')
    points=(off[:,None]//2+3+np.arange(24,dtype=np.int32))
    points[n==3,18:]=points[n==3,:6]
    pts=words[points].view('<f4').reshape(-1,4,3)
    assert np.isfinite(pts).all()
    return pts

def attributes(i,n,all_objects,digest):
    owner=np.zeros(len(n),dtype=np.int32)
    prefix=np.r_[0,np.cumsum(n-2,dtype=np.int64)]
    if i!=8:
        proof,=rows(f'proof{i:02}.csv')
        assert proof['packet_hash']==sha(PACK[i].read_bytes())
        if int(proof['face_stream_exact']): assert proof['face_hash']==digest
        for row in rows(f'objects{i:02}.csv'):
            uid=row['id']
            assert int(row['layer'])==i and uid not in all_objects
            assert classify(row['family'],row['use'],row['finish'],row['bays'],row['roof'])==(row['style'],row['reason'])
            all_objects[uid]=row
            if row['face0']=='':
                continue
            assert all(proof[key]=='1' for key in ['face_stream_exact','registration_exact','metadata_exact'])
            assert row['geometry_hash']==digest
            a,b=int(row['face0']),int(row['face1'])
            assert 0<=a<b<=len(n) and not owner[a:b].any()
            assert prefix[a]==int(row['tri0']) and prefix[b]==int(row['tri1'])
            owner[a:b]=len(all_objects)
    return owner

def main(include_labels=True):
    check_pins()
    ref_tiles=defaultdict(list)
    for r in rows(D1/'tiles.csv'): ref_tiles[int(r['page'])].append(r)
    ref_pages={int(r['page']):r for r in rows(D1/'pages.csv') if r['mode']=='Mono'}
    ref_hist=defaultdict(dict)
    for r in rows(D1/'materials.csv'): ref_hist[int(r['page'])][int(r['material'])]=int(r['triangles'])
    p=0
    objects={}
    table=[];page_rows=[];ranges=[];positives=[];history=[];bounds={}
    for layer,path in PACK.items():
        data=zlib.decompress(path.read_bytes())
        off,sizes,detail,material,digest=read_faces(data)
        # IDs refer to the register recording order in the matching stream.
        owner=(attributes(layer,sizes,objects,digest) if include_labels else np.zeros(len(sizes),np.int32))
        names=['?']+list(objects)
        start=0
        nvtotal=np.cumsum(sizes,dtype=np.int64)
        vbase=0
        while start<len(off):
            p+=1
            end=min(len(off),int(np.searchsorted(nvtotal, vbase+1_000_000))+1)
            nv=int(nvtotal[end-1]-vbase); vbase+=nv
            sl=slice(start,end)
            points=page_points(data,off[sl],sizes[sl])
            n=sizes[sl]-2
            k=material[sl]
            world_bins=np.floor(points[:,0,[0,2]]/np.float32(448)).astype(np.int32)
            bx,bz=world_bins.T
            d=detail[sl]
            order=np.lexsort((bz,bx,d))
            keys=np.stack([d,bx,bz],axis=1)[order]
            cuts=np.r_[0,np.where(np.any(np.diff(keys,axis=0),axis=1))[0]+1,len(order)]
            width=2 if nv<=65536 else 4
            rp=ref_pages[p]
            assert (nv,int(sum(n.astype(np.int64))),len(cuts)-1,width,layer,0)==tuple(map(int,[rp[t] for t in ('vertices','triangles','tiles','width','layer','mixed')]))
            counts=np.bincount(k,weights=n).astype(int)
            assert {i:int(c) for i,c in enumerate(counts) if c}==ref_hist[p]
            idx0=0
            page_styles=Counter()
            linked=Counter()
            for t,(a,b) in enumerate(zip(cuts,cuts[1:])):
                ix=order[a:b]
                r=ref_tiles[p][t]
                count=int(n[ix].sum())
                idx1=idx0+3*count
                assert (idx0,idx1,t)==tuple(int(r[x]) for x in ('first_index','end_index','tile'))
                full=points[ix]
                lo=full.min(axis=(0,1)); hi=full.max(axis=(0,1))
                center=(lo+hi)*np.float32(.5)
                radius=np.float32(np.sqrt(((hi-lo)**2).sum())*.5+.05)
                assert np.array_equal(center,np.array([r[s] for s in ['cx','cy','cz']],np.float32))
                assert abs(float(radius)-float(r['radius']))<.00015
                assert [math.inf,2500.,5000.,10000.][keys[a,0]]==float(r['reach'])
                hist=np.bincount(k[ix],weights=n[ix],minlength=128).astype(int)
                assoc=owner[sl][ix]
                markers=np.r_[0,np.nonzero(np.diff(assoc))[0]+1,len(assoc)]
                prefix=np.r_[0,np.cumsum(n[ix],dtype=np.int64)]
                styles=Counter()
                uids=set()
                for c,e in zip(markers,markers[1:]):
                    uid=names[assoc[c]]
                    lab=objects[uid]['style'] if uid!='?' else 'U'
                    tri=int(prefix[e]-prefix[c])
                    styles[lab]+=tri
                    if uid!='?':
                        uids.add(uid)
                        linked[uid]+=tri
                        vals=full[c:e]
                        oldlo,oldhi=bounds.get(uid,(np.full(3,np.inf),np.full(3,-np.inf)))
                        bounds[uid]=(np.minimum(oldlo,vals.min(axis=(0,1))),np.maximum(oldhi,vals.max(axis=(0,1))))
                    if include_labels:
                        ranges.append(dict(layer=layer,page=p,tile=t,first_index=int(idx0+3*prefix[c]),end_index=int(idx0+3*prefix[e]),id=uid,style=lab,triangles=tri))
                if hist[31]:
                    for j in np.nonzero(k[ix]==31)[0]:
                        for u in range(int(n[ix[j]])):
                            vertices=full[j, [0,1,2] if not u else [0,2,3]]
                            positives.append(dict(layer=layer,page=p,tile=t,tri=idx0//3+int(prefix[j])+u,source_face=int(start+ix[j]),id=names[assoc[j]],x0=vertices[0,0],y0=vertices[0,1],z0=vertices[0,2],x1=vertices[1,0],y1=vertices[1,1],z1=vertices[1,2],x2=vertices[2,0],y2=vertices[2,1],z2=vertices[2,2]))
                assert sum(styles.values())==count and int(hist.sum())==count
                page_styles.update(styles)
                table.append(dict(page=p,tile=t,first_index=idx0,end_index=idx1,n31=int(hist[31]),layer=layer,width=width,
                        split_ok=int(idx0*width%4==0),triangles=count,objects=len(uids),
                        **{s:styles[s] for s in 'OMSFU'},hint=candidate(styles),
                        detail=int(keys[a,0]),bx=int(keys[a,1]),bz=int(keys[a,2]),
                        cx=r['cx'],cy=r['cy'],cz=r['cz'],radius=r['radius'],reach=r['reach'],
                        materials='|'.join(f'{u}:{x}' for u,x in enumerate(hist) if x)))
                idx0=idx1
            assert idx0==3*int(rp['triangles'])
            page_rows.append(dict(page=p,layer=layer,source_first_face=start,source_end_face=end,width=width,
                        tiles=len(cuts)-1,objects=len(linked),triangles=idx0//3,n31=ref_hist[p].get(31,0),
                        **{s:page_styles[s] for s in 'OMSFU'},hint=candidate(page_styles),
                        material_min_gap_to31=min(abs(31-u) for u in ref_hist[p]),
                        nearest_keys='|'.join(map(str,sorted((u for u in ref_hist[p] if abs(u-31)<=1)))),
                        order_sha256=sha(order.astype('<u4').tobytes()),stream_hash=digest))
            for uid,num in linked.items(): history.append(dict(layer=layer,page=p,id=uid,style=objects[uid]['style'],triangles=num))
            start=end
            del points,full
        print(layer, path.name, 'faces',len(sizes),'through page',p, flush=True)
        del data
    assert (p,len(table),sum(t['triangles'] for t in table),len(positives))==(22,455,8366240,96)
    if not include_labels:
        emit('tile_materials.csv',[{s:t[s] for s in ('page','tile','first_index','end_index','n31','layer','width','split_ok','triangles','materials')} for t in table])
        return
    hist=Counter()
    for rec in history: hist[rec['id']]+=rec['triangles']
    assert sum(hist.values()) == sum(t['triangles']-t['U'] for t in table)
    for uid,r in objects.items():
        n=hist[uid]
        assert (n>0)==bool(r['face0'])
        if n: assert n==int(r['tri1'])-int(r['tri0'])
        lo,hi=bounds.get(uid,(['']*3,['']*3))
        r.update(mapped_triangles=n,lo_x=lo[0],lo_y=lo[1],lo_z=lo[2],hi_x=hi[0],hi_y=hi[1],hi_z=hi[2])
    emit('tiles.csv',table)
    emit('pages.csv',page_rows)
    emit('sources.csv',ranges)
    emit('registry.csv',list(objects.values()))
    emit('object_pages.csv',history)
    emit('source31.csv',positives)
if __name__=='__main__': main('--material-only' not in sys.argv)
