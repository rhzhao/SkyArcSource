"""Post-classification join to an independent CPU facade-only depth buffer.
This is a diagnostic for distinguishing submitted work from nearest facade
coverage. It excludes all non-facade occlusion and is not a fragment counter."""
from routes import *
from policy import PACK
from packets import read_faces,page_points
import zlib
import numpy as np
DATA=ROOT.parent/'D1/data'
dtype=np.dtype([('page','u1'),('kind','u1'),('mat','i1'),('draw','u1'),('first','<u4'),('depth','<f4')])
def material_map(src):
    obj=defaultdict(Counter);styles=defaultdict(Counter)
    mapping={}
    for i,f in PACK.items():
        raw=zlib.decompress(f.read_bytes());off,n,d,k,h=read_faces(raw)
        for p,r in pages.items():
            if int(r['layer'])!=i: continue
            assert r['stream_hash']==h
            sl=slice(int(r['source_first_face']),int(r['source_end_face']))
            v=page_points(raw,off[sl],n[sl])
            x,z=np.floor(v[:,0,[0,2]]/np.float32(448)).astype(np.int32).T
            order=np.lexsort((z,x,d[sl]))
            assert sha(order.astype('<u4').tobytes())==r['order_sha256']
            keys=np.repeat(k[sl][order],n[sl][order]-2)
            assert len(keys)==int(r['triangles'])
            mapping[p]=keys
            first=0
            for row in src[p]:
                lo=int(row['first_index'])//3;hi=int(row['end_index'])//3
                assert first==lo and hi>lo
                first=hi
                hist=np.bincount(keys[lo:hi])
                hs={int(m):int(hist[m]) for m in np.flatnonzero(hist)}
                obj[(row['id'],row['style'])].update(hs)
                styles[(p,row['style'])].update(hs)
            assert first==len(keys)
    def profile(hist):
        return dict(triangles=sum(hist.values()),ids='|'.join(map(str,sorted(hist))),
            counts='|'.join(f'{k}:{hist[k]}' for k in sorted(hist)),glass_direct=sum(hist[k] for k in (32,37,63)),
            glass_indirect_keys=sum(hist[k] for k in (1,2,4,5,59)),water31=hist[31])
    emit('object_materials.csv',[dict(id=uid,style=lab,**profile(hist)) for (uid,lab),hist in sorted(obj.items())])
    emit('page_style_materials.csv',[dict(page=p,style=lab,**profile(hist)) for (p,lab),hist in sorted(styles.items())])
    return mapping
def locate(recs,x):
    lo=np.array([int(r['first_index']) for r in recs],np.int64)
    hi=np.array([int(r['end_index']) for r in recs],np.int64)
    i=np.searchsorted(hi,x,side='right')
    assert (lo[i]<=x).all() and (x+2<hi[i]).all()
    return i
def main():
    expected={f:h for h,f in (l.split('  ',1) for l in (DATA/'outputs.sha256').read_text().splitlines())}
    source={p.split('/graphics/assets/')[-1]:h for h,p in (l.split('  ',1)
            for l in (DATA/'inputs.sha256').read_text().splitlines()) if '/graphics/assets/' in p}
    assert all(source[p.parent.name+'/'+p.name]==sha(p.read_bytes()) for p in PACK.values())
    src=defaultdict(list)
    for r in rows('sources.csv'): src[int(r['page'])].append(r)
    mapping=material_map(src)
    expected_n={325:910417,565:792146,595:247291,601:105292,610:0}
    tables=defaultdict(list)
    for arm,base in [('A1',ROOT),('B2',B2)]:
        for r in rows(base/'routes.csv'):
            s=int(r['serial'])
            if s in expected_n: tables[arm,r['level'],s,int(r['page'])].append(r)
    details=[];summary=[];per_id=[];per_page=[]
    for s,n in expected_n.items():
        name=f'owner-{s}.le.z'
        data=(DATA/name).read_bytes()
        assert sha(data)==expected[name]
        a=np.frombuffer(zlib.decompress(data),dtype=dtype)
        assert len(a)==1536*1081
        a=a[a['page']!=0]
        assert len(a)==n and (a['first']%3==0).all() and (a['depth']>0).all() and np.isfinite(a['depth']).all()
        style_pixels=Counter(); style_objects=Counter(); byid=Counter(); ntri=0
        scores=defaultdict(Counter);totals=defaultdict(Counter)
        for p in sorted(set(map(int,a['page']))):
            b=a[a['page']==p]
            first=b['first'].astype(np.int64)
            assert np.all(mapping[p][first//3]==b['mat'])
            t,ix,cnt=np.unique(first,return_index=True,return_counts=True)
            ntri+=len(t)
            rowids=locate(src[p],t)
            st=Counter()
            for i,k in enumerate(np.bincount(rowids,weights=cnt)):
                if not k: continue
                r=src[p][i]
                st[r['style']]+=int(k)
                byid[(r['id'],r['style'])]+=int(k)
            style_pixels.update(st)
            per_page.append(dict(serial=s,t=poses[s][0],page=p,facade_nearest_pixels=len(b),
                 winning_triangles=len(t),direct_glass_key_pixels=int(np.isin(b['mat'],[32,37,63]).sum()),
                 **{k:st[k] for k in 'OMSFU'}))
            for arm in ('A1','B2'):
                for level in levels:
                    recs=tables[arm,level,s,p]
                    j=locate(recs,t)
                    tags=np.array([r['hint'] for r in recs])[j]
                    pi=np.array([int(r['parent']) for r in recs],np.int64)
                    assert np.all(pi[locate(recs,first)]+1==b['draw'])
                    score=int(cnt[tags!='F'].sum())
                    scores[arm,level].update({'pixels':score,'winning_triangles':int((tags!='F').sum())})
                    for label in sorted(set(tags)):
                        ix0=tags==label
                        details.append(dict(serial=s,arm=arm,level=level,page=p,hint=label,
                            facade_nearest_pixels=int(cnt[ix0].sum()),winning_triangles=int(ix0.sum())))
        assert sum(style_pixels.values())==n
        for (uid,sty),c in byid.most_common():
            if uid!='?': style_objects[sty]+=1
            per_id.append(dict(serial=s,t=poses[s][0],id=uid,style=sty,facade_nearest_pixels=c))
        for arm in ('A1','B2'):
            for level in levels:
                selected=scores[arm,level]
                submitted=[r for p in pages for r in tables[arm,level,s,p]]
                score=sum(int(r['triangles']) for r in submitted if r['hint']!='F')
                nt=sum(int(r['triangles']) for r in submitted)
                summary.append(dict(arm=arm,level=level,serial=s,t=poses[s][0],shot=poses[s][1],submitted=nt,hint_triangles=score,
                        submitted_pct=ratio(score,nt),facade_nearest_pixels=n,nearest_under_hint=selected['pixels'],nearest_pct=ratio(selected['pixels'],n),
                        winning_triangles=ntri,hint_winning_triangles=selected['winning_triangles'],
                        winning_registered_ids=sum(style_objects.values()),**{k:style_pixels[k] for k in 'OMSFU'},
                        visible_samples='',gpu_call_count='',verified_deleted_pixels=0))
        print(s,n,ntri,sum(style_objects.values()),style_pixels,[scores['A1',l]['pixels'] for l in levels],flush=True)
    emit('cpu_owners.csv',summary);emit('cpu_owner_spans.csv',details);emit('cpu_owner_objects.csv',per_id);emit('cpu_owner_pages.csv',per_page)
if __name__=='__main__': main()
