"""Cross-register original and instrumented observations. A digest is not a hardware hit."""
from replay4 import *
import struct
LABS=('i01','i02','i03','i04')
def parse_fleet():
    # Survey's vehicle mesh records. No assumption about type assignment of a recorded pose.
    for p in (B/'src/traffic.rs',S/'render.rs',S/'scene.rs',G):digest(p)
    p=B/'assets/traffic.bin';digest(p);data=p.read_bytes()
    magic,nr,nm,n=struct.unpack_from('<IIII',data)
    assert (magic,nr,nm,n)==(0x31524143,167,12,1123)
    at=16
    for i in range(nr):at+=4+12*struct.unpack_from('<I',data,at)[0]
    records=[]
    for j in range(nm):
        b,t,m,nv,ni=struct.unpack_from('<IIIII',data,at);at+=20
        v=np.frombuffer(data,'<f4',nv*10,offset=at).reshape(-1,10)[:,:3].astype('f8');at+=nv*40
        idx=np.frombuffer(data,'<u4',ni,offset=at);at+=ni*4+m*28
        assert idx.max()<nv
        records.append((b,m,nv,ni,float(np.linalg.norm(v,axis=1).max())))
    assert at==len(data)
    table('fleet.csv','batch original_cars vertices indices radius_m',records)
    return max(r[-1]for r in records)
def data_index():
    fields=read(Y/'inputs01/fields.csv')
    d={(r['run'],*nums(r,'serial rep'),r['tag']):r for r in fields}
    assert len(d)==len(fields)
    return d
def blob(run,s,n,tag):
    return M/run/'data'/f'{s}-{n:04d}-{tag}.bin'
def plan():
    bank=defaultdict(list);active=defaultdict(list)
    for r in read('tiles.csv'):
        k=nums(r,'series serial rep')
        uid=int(r['tile'])
        bank[k].append(uid)
        if r['visible']==r['in_detail']=='1':active[k].append(uid)
    return bank,active
def register():
    guard()
    d=data_index();bank,active=plan()
    pids={r['run']:int(r['series'])for r in read('series.csv')}
    views={int(r['serial']):r for r in read('view_check.csv')}
    rows=[];checks=[];hashes=defaultdict(set);hist=defaultdict(set);counts=defaultdict(int)
    costs={int(r['tile']):nums(r,'vertices indices width trees')for r in read('costs.csv')}
    verified={r['label']:list(r.values())[1:]for r in read('byte_check.csv')}
    source={};manifest=[]
    for r in read('cameras.csv'):
        s,t=nums(r,'serial rep');k=pids[r['run']],s,t
        hist[s].add(tuple(active[k]))
    ids=defaultdict(set)
    for run in LABS:
        src=read(M/run/'inputs.csv')
        for r in src:
            sn,t=nums(r,'serial rep');tag=r['tag'];rec=d[run,sn,t,tag]
            assert int(rec['bytes'])==int(r['rows'])*int(r['rowbytes'])
            assert r['sha']==rec['sha256']
            assert blob(run,sn,t,tag)==D/rec['path']
        spans=[(sn,t)for sn in LOCK for t in range(4 if run in ('i01','i02')else 1)]
        for sn,t in spans:
            frame=views[sn];k=pids[run],sn,t
            tags=['globals','tiles','traffic','fine']
            if run in ('i02','i04'):tags+=['mainZ']
            for tag in tags:
                p=blob(run,sn,t,tag);stamp=digest(p)
                assert stamp==d[run,sn,t,tag]['sha256']
                hashes[sn,tag].add(stamp)
            path=blob(run,sn,t,'globals')
            main=np.fromfile(path,'<f4').reshape(48,4)
            assert main[:4].astype('>f4').tobytes().hex()==frame['vp_f32_hex']
            for j,fields in [(20,'eye_x eye_y eye_z'),(21,'px py pz')]:
                assert main[j,:3].tobytes()==np.array([frame[n]for n in fields.split()],dtype='<f4').tobytes()
            assert tuple(main[28,:2])==(W,H)
            assert main[3,2]==np.float32(.55)
            tiles=dict(line.split('=',1)for line in blob(run,sn,t,'tiles').read_text().splitlines())
            real=json.loads(blob(run,sn,t,'fine').read_bytes())
            # Exact order is required. Active residency alone does not establish a main-pass draw.
            assert len(real)==len(set(real)) and list(map(int,tiles))==sorted(bank[k])
            assert real==active[k] and hist[sn]=={tuple(real)},(run,sn,t)
            ids[sn].add(tuple(real))
            for key,val in tiles.items():
                n,c,w,trees=costs[int(key)]
                rec=val.split(':')
                assert [rec[j]for j in (0,2,4,5,6,7,8,9)]==list(map(str,(44*n,w*c,c,c,n-trees,n,'false',int(w==4))))
                if int(key)in real:
                    assert rec[:8]==verified[key]
                    counts[sn,int(key)]+=1
            traffic=np.fromfile(blob(run,sn,t,'traffic'),'<f4').reshape(-1,11)
            if len(traffic):assert max(abs(np.linalg.norm(traffic[:,3:7].astype('f8'),axis=1)-1))<1e-5
            signs=tuple(d[run,sn,t,z]['sha256']for z in ('globals','tiles','fine','traffic'))
            rows.append((run,sn,t,len(tiles),len(real),len(traffic),*signs,d.get((run,sn,t,'mainZ'),{}).get('sha256','')))
    assert all(len(v)==1 for v in hashes.values())
    assert all(len(v)==1 for v in ids.values()) and len(ids)==12
    for sn in LOCK:
        actual=next(iter(ids[sn]))
        for j,uid in enumerate(actual):
            assert counts[sn,uid]==10
            n,c,width,trees=costs[uid]
            checks.append((sn,j,uid,counts[sn,uid],n,c,width,trees,*[verified[str(uid)][i]for i in (1,3)]))
    table('actual_views.csv','run serial rep resident drawn cars globals_sha tiles_sha fine_sha traffic_sha stored_mainZ_sha',rows)
    table('actual_fine.csv','serial order0 tile appearances vertices indices width trees vertex_sha index_sha',checks)
    print('exact pose, VP, resident and ordered fine',len(rows),'camera reads,',len(checks),'draws per 12 poses,',len(counts),'pose-tile keys')
    print('same-pose signatures',len(hashes),'unique values per key',set(map(len,hashes.values())))
    store('matrix.sha256')
def clouds():
    # Geometric envelope of all submitted car vertices in every captured pose.
    # q-based rotation is norm preserving for unit q. Bound the deviation conservatively.
    guard()
    radius=parse_fleet()
    assert radius<6.55
    pset=[xy(r)for r in read('pixels.csv')]
    by=defaultdict(list)
    for q in pset:by[q[0]].append(q)
    views=g.rays();out=[];summary=[]
    for sn in LOCK:
        p=blob('i02',sn,3,'traffic');digest(p)
        cars=np.fromfile(p,'<f4').reshape(-1,11).astype('f8')
        # 7 m envelope adds >0.45 m to all vertex radii. It makes no
        # assumption about the currently bound model or its downscale.
        if not len(cars):
            out.extend((*q,0,'','','',0)for q in by[sn]);summary.append((sn,0,len(by[sn]),0,''));continue
        norms=np.linalg.norm(cars[:,3:7],axis=1)
        assert (np.abs(norms-1)<1e-5).all()
        eye,d,near=g.ray(views,by[sn][0])
        centers=cars[:,:3]-eye
        dirs=np.stack([g.ray(views,q)[1]for q in by[sn]])
        dirs/=np.linalg.norm(dirs,axis=1)[:,None]
        t=np.maximum(0,np.einsum('ij,kj->ik',dirs,centers))
        assert np.isfinite(t).all()
        gap=np.linalg.norm(centers[None,:,:]-t[:,:,None]*dirs[:,None,:],axis=2)
        assert np.isfinite(gap).all()
        for i,q in enumerate(by[sn]):
            k=int(gap[i].argmin());out.append((*q,len(cars),k,gap[i,k],t[i,k],int((gap[i]<=7).sum())))
        summary.append((sn,len(cars),len(by[sn]),int((gap.min(axis=1)<=7).sum()),gap.min()))
    table('traffic_clearance.csv','serial x y poses nearest_pose0 closest_ray_m along_ray_m spheres7m',out)
    table('traffic_summary.csv','serial poses centers inside_7m nearest_ray_m',summary)
    print('vehicle mesh radius',radius,'m, potential ray overlaps in all windows',sum(a[3]for a in summary))
    store('vehicles.sha256')
if __name__=='__main__':
    register()
    clouds()
