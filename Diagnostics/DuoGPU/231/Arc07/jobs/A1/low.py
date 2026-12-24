"""Conservative common-plane frustum rejection on every archived low/away
submission. No hardware nor full-scene visibility is inferred."""
from routes import *
from fountain import recon,unit,A
from packets import read_faces,page_points
from policy import PACK
import zlib,math
import numpy as np
def geometry():
    raw=zlib.decompress(PACK[4].read_bytes())
    off,n,d,k,h=read_faces(raw)
    packets={}
    for p,r in pages.items():
        if r['layer']!='4' or p<6: continue
        assert h==r['stream_hash']
        sl=slice(int(r['source_first_face']),int(r['source_end_face']))
        pts=page_points(raw,off[sl],n[sl])
        x,z=np.floor(pts[:,0,[0,2]]/np.float32(448)).astype(np.int32).T
        ix=np.lexsort((z,x,d[sl]))
        verts=pts[ix]
        t=n[sl][ix]-2
        cuts=np.r_[0,np.cumsum(3*t,dtype=np.int64)]
        for tile in tiles[p]:
            a,b=int(tile['first_index']),int(tile['end_index'])
            lo,hi=np.searchsorted(cuts,[a,b])
            assert cuts[lo]==a and cuts[hi]==b
            data=verts[lo:hi].astype(float)
            packets[p,int(tile['tile'])]=(data,t[lo:hi],data.min(axis=(0,1)),data.max(axis=(0,1)))
    return packets
def test(p,eye,draws,packets):
    # Signed distance to each of the four side planes and the near plane.
    # A triangle is guaranteed outside if all three vertices are strictly
    # outside any one common plane. A whole-face test is even stricter.
    f=unit(p-eye); right=unit(np.cross(f,[0,1.,0.])); up=np.cross(right,f)
    ty=math.tan(math.radians(39)/2);tx=ty*A
    planes=np.array([unit(tx*f+right),unit(tx*f-right),unit(ty*f+up),unit(ty*f-up),f])
    bias=planes@eye + np.array([0,0,0,0,.55])
    support_lo=np.minimum(planes,0)
    support_hi=np.maximum(planes,0)
    counts=Counter();min_margin=math.inf;ntiles=0
    for page,a,b in draws:
        for tile in span(page,a,b):
            ntiles+=1
            arr,n,lo,hi=packets[page,int(tile['tile'])]
            box_slack=(support_lo@lo+support_hi@hi-bias).min()
            if box_slack<0:
                counts['aabb']+=int(n.sum())
                min_margin=min(min_margin,-box_slack)
                continue
            val=arr@planes.T-bias
            face=val.max(axis=1).min(axis=1)
            rejected=face<0
            if rejected.any():
                counts['face']+=int(n[rejected].sum())
                min_margin=min(min_margin,-float(face[rejected].max()))
            if np.all(rejected): continue
            # Split only unresolved quads by the canonical Kovik diagonal.
            vals=val[~rejected]
            ss=np.r_[vals[:,:3],vals[n[~rejected]==2][:,[0,2,3]]]
            tri=ss.max(axis=1).min(axis=1)
            counts['single']+=int((tri<0).sum())
            counts['unresolved']+=int((tri>=0).sum())
            if np.any(tri<0): min_margin=min(min_margin,-float(tri[tri<0].max()))
    assert sum(counts.values())==sum(b-a for _,a,b in draws)//3
    return dict(submitted=sum(counts.values()),tiles=ntiles,aabb_reject=counts['aabb'],face_reject=counts['face'],
                triangle_reject=counts['single'],unresolved=counts['unresolved'],
                conservative_margin_m=round(float(min_margin),5) if ntiles else '',actual_gpu_samples='')
def main():
    packets=geometry()
    archived=list(csv.reader((D1/'poses.csv').open()))
    out=[];result=[]
    for mode in ('quintic_f64','archived_mm'):
        for name,ss in [('control610',{610}),('low',window['low']),('away',window['away'])]:
            group=[]
            for sid in sorted(ss):
                ps=archived[sid-1]
                assert int(ps[0])==sid
                p,eye=recon(sid) if mode=='quintic_f64' else (np.array(ps[3:6],float),np.array(ps[6:9],float))
                record=test(p,eye,parents[sid],packets)
                group.append(dict(camera=mode,window=name,serial=sid,t=poses[sid][0],draws=len(parents[sid]),**record))
            out+=group
            rec=dict(camera=mode,window=name,frames=len(group),**{k:sum(r[k] for r in group)
                for k in ('draws','submitted','tiles','aabb_reject','face_reject','triangle_reject','unresolved')},
                conservative_margin_m=min(r['conservative_margin_m'] for r in group if r['tiles']))
            result.append(rec)
            print(rec,flush=True)
    emit('low_geometry.csv',out);emit('low_summary.csv',result)
if __name__=='__main__': main()
