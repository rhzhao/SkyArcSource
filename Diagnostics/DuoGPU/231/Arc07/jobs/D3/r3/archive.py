"""Read existing 02 and 09. No inference of a device command list from aggregate counts."""
from common import *
import zlib
from functools import lru_cache
from math import floor,isfinite
def identify(n,lookup):
    i=(float(n['t'])+2.)*120.
    assert isfinite(i)
    poss=[k for k in range(max(0,floor(i)-1),min(floor(i)+3,len(lookup))) if abs(k-i)<=0.50091]
    def close(k):
        return all(abs(float(n[j])-float(lookup[k][j]))<=0.000501 for j in ['cx','cy','cz'])
    result=[k for k in poss if close(k)]
    if len(result)!=1:raise ValueError('absent or ambiguous camera')
    return result[0],len(poss)
def replay():
    predfile=J/'cpu/ticks.csv'
    paths=[J/'archive.py',J/'common.py',predfile,S/'ticks231.csv',R/'expected_f.csv',R/'expected_tile.csv',R/'replay1/decoded_tiles.csv',
           D/'work/f231/graphics/src/apple/scene.rs',A/'scene.rs',A/'bench219/F/daylight.metal',B/'shaders/post.wgsl']
    ticks=rows(predfile); archived=rows(S/'ticks231.csv')
    assert len(ticks)==len(archived)==2761
    for i,(a,b) in enumerate(zip(ticks,archived)):
        assert i==int(a['tick'])==int(b['tick'])
        assert a['mask455_le']==b['mask455_le']
        assert max(abs(float(a[c])-float(b[c])) for c in ['x','y','z','cx','cy','cz'])<=0.000001
    t=[tuple(int(x[c]) for c in ['page','tile','first_index','end_index']) for x in rows(R/'replay1/decoded_tiles.csv')]
    assert len(t)==455
    @lru_cache(maxsize=2761)
    def predict(i):
        mask=int.from_bytes(bytes.fromhex(ticks[i]['mask455_le']),'little')
        assert mask.bit_length()<=455
        selected=[x for k,x in enumerate(t) if mask>>k & 1]
        def compact(v):
            out=[]
            for p,j,a,b in v:
                if out and out[-1][0]==p and out[-1][2]==a:
                    out[-1]=(p,out[-1][1],b)
                else:out.append((p,a,b))
            return (len(v),sum(b-a for p,j,a,b in v)//3,len(out)),out
        cnt,merged=compact(selected)
        half,_=compact([r for r in selected if ((r[1]^(r[1]>>3))&1)==0])
        return (*cnt,*half),merged,[(p,a,b) for p,j,a,b in selected]
    full=groups(R/'expected_f.csv');tile=groups(R/'expected_tile.csv')
    for s in full:
        _,p,q=predict((s-1)*4)
        assert p==[triple(x) for x in full[s]] and q==[triple(x) for x in tile[s]]
    digest=lambda v:sha(json.dumps(v,separators=(',',':')).encode())
    fields='face_tiles face_tris face_draws half_face_tiles half_face_tris half_face_draws'.split()
    results=[]; nearest=[];same=[]
    for arm in ('02-f','09-f'):
        root=D/'runs'/arm
        assert not (root/'exception.json').exists()
        cert=json.loads((root/'record.json').read_bytes())
        paths.append(root/'record.json')
        def data(n):
            paths.append(root/n)
            raw=(root/n).read_bytes()
            assert sha(raw)==cert['hashes'][n],n
            return raw
        spec=json.loads(data('spec.json'))
        assert spec['build']==231 and (spec['arm'],spec['ablate'],spec['period'],spec['kind'])==('F','f',0,'nora')
        meta=json.loads(data('data/nora219.json'))
        assert meta['run']==spec['label'] and str(meta['build'])=='231' and meta['quality']==1 and meta['period']==0
        assert meta['diag231']==dict(selected=1,sha256='',error='') and not meta['interrupted']
        def csvfile(n):
            raw=data('data/'+n)
            assert f'{zlib.crc32(raw):08x}'==meta['files_crc32'][n]
            return csvread(raw)
        nora=csvfile('nora.csv')
        pose=[identify(n,ticks) for n in nora]
        pre=[predict(i) for i,_ in pose]
        # Open counters only after fixing all times from recorded camera plus nominal time.
        fl=csvfile('flight.csv');r=csvfile('route218.csv')
        assert len(nora)==len(fl)==len(r)==cert['rows']==meta['rows'] and cert['sha']==F
        assert [i for i,j in pose]==sorted(i for i,j in pose)
        fork=[];seen=Counter();old_i=-1
        for j,(n,f,row,(i,number),(counts,merged,seq)) in enumerate(zip(nora,fl,r,pose,pre),1):
            assert int(n['serial'])==int(row['serial'])==j and n['id']==f['id'] and n['t']==f['t']
            assert n['aircraft']=='Arc07' and n['shot']=='0'
            assert all(abs(float(f[k])-float(ticks[i][k]))<=0.000501 for k in 'xyz')
            assert [f[k] for k in 'period weather quality rt fx w h out_w out_h status interrupted'.split()]=='0 0 1 1 1 1536 1081 2853 2007 4 0'.split()
            assert row['library_sha256']==F and row['resources']==meta['lab']['resources']
            assert row['arm']==row['requested']==row['actual']==row['library_origin']=='F'
            assert row['library']=='2' and row['used231']=='1' and row['skipped231']=='0'
            assert n['uploads']==row['uploads'] and n['charged_bytes']==row['charged'] and n['planar']==row['planar']
            assert tuple(int(row[k]) for k in fields)==counts
            sh=digest(merged)
            fixed_id=next((s for s in fixed if (s-1)*4==i),'')
            results.append([arm,j,n['t'],i,number,fixed_id,*counts,row['base_draws'],row['base_tris'],n['planar'],sh])
            fork.append([j,i,sh,counts,n['t']]);seen[sh]+=1
            old_i=i
        for s in fixed:
            target=(s-1)*4
            sig=seqhash(full[s])
            matching=[u for u in fork if u[1]==target]
            if not matching:
                d=min(abs(u[1]-target) for u in fork)
                matching=[u for u in fork if abs(u[1]-target)==d]
            for j,i,sh,c,stamp in matching:
                nearest.append([s,arm,target,j,stamp,i,i-target,int(i==target),int(sig==sh),*c[:3],seen[sig]])
            assert all(u[2]==sig for u in fork if u[1]==target)
        for s in [325,490]:
            hits=[j for j,(c,p,q) in enumerate(pre,1) if (7,0,1497126) in p]
            same.append([arm,s,len(hits),int(any(i==(s-1)*4 for (i,_) in pose)),seen[seqhash(full[s])]])
        print(arm,len(fl),'frames',6*len(fl),'matched aggregate counters',sum(u[1]>1 for u in pose),'ambiguous nominal ticks')
    table('archive.csv','run,run_serial,time,tick,candidates,exact_host_serial,'+','.join(fields)+',base_draws,base_tris,planar,predicted_order_sha256',results)
    table('archive_fixed.csv','fixed_serial,run,target_tick,nearest_run_serial,time,tick,tick_delta,exact_tick,predicted_same_order,face_tiles,face_tris,face_draws,n_frames_same_predicted_order',nearest)
    table('archive_p7.csv','run,fixed_serial,n_full_page7_submissions_predicted,exact_tick_present,n_frames_same_predicted_order',same)
    listed(paths,'archive_inputs.sha256')
    print((J/'archive_fixed.csv').read_text())
if __name__=='__main__': replay()
