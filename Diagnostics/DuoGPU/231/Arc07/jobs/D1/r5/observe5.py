"""Validate the sealed sessions and compare every readback within each arm."""
from shared5 import *
def runs(label):
    if label=='pilot':return ['obs01-F','obs02-W','obs03-C'],PILOT,1
    if label=='repeat':return ['obs4-W'],SN,4
    if label=='formal':return ['obs1-F','obs2-W','obs3-C'],SN,4
    raise ValueError(label)
REPEAT='e536a42608d8e3639e02f32fef40da3793afc266f2888badf948c97318c96b18'
FORM='e9f22b3b0223b57752b920a8725c3a74a8e08a2c73c9de84dafba48c78c3aa5e'
INPUTS='globals rev tiles traffic fine cloud shadow leaves'.split()
OUT='mainZ planarZ'.split()
CAP=list('abcde')
PIC=['planar','main','post']
def raw(path,z=None):
    b=path.read_bytes();sig=hashlib.sha256(b).hexdigest()
    assert z==None or sig==z,path.name
    assert u.pins.setdefault(path.relative_to(R).as_posix(),sig)==sig
    return b,sig
def archive(label,run,seq,n):
    arm=run[-1]
    fixed=M/run/'fixed.txt';log=D/'logs'/(run+'.log');digest(log)
    assert 'test result: ok. 1 passed; 0 failed;'in log.read_text()
    assert digest(fixed)==digest(M/'i04'/'fixed.txt')
    digest(M/run/'platform.txt')
    obs=keyed(M/run/'observed.csv','serial rep')
    route=keyed(M/run/'routes.csv','serial rep')
    witness=keyed(M/run/'witness.csv','serial rep')
    draws=defaultdict(list);expected=defaultdict(list)
    for r in read(M/run/'draws.csv'):draws[nums(r,'serial rep')].append(nums(r,'page first_index end_index index_bytes alternate'))
    for r in read('expected_f.csv'):expected[int(r['serial'])].append((*nums(r,'page first_index end_index index_bytes'),0))
    fields=defaultdict(dict)
    for r in read(M/run/'inputs.csv'):
        k=nums(r,'serial rep')
        assert r['tag']not in fields[k]and r['stored']=='1'
        fields[k][r['tag']]=r
    order=[(s,t)for s in seq for t in range(n)]
    assert all(list(v)==order for v in [obs,witness,route,draws,fields])
    views=keyed('view_check.csv','serial')
    act=defaultdict(list)
    for r in read('active.csv'):act[int(r['serial'])].append(int(r['tile']))
    body=keyed('camera_body.csv','serial')
    old={int(r['serial']):r for r in read('old_inputs.csv')if r['run']=='i04'}
    fine={r['label']:list(r.values())[1:]for r in read('byte_check.csv')}
    shader=digest(G)
    for i,k in enumerate(order):
        s,t=k
        o=obs[k];v=views[s,];w=witness[k];u0=route[k]
        assert (o['sha'],o['origin'],o['library'],o['rt'],o['planar'],o['role'])==(shader,'F','2','true','true','read')
        assert all(np.float32(o[j])==np.float32(v[j])for j in 'px py pz eye_x eye_y eye_z'.split())
        assert nums(u0,'pages active_draws switches library')==(22,0,0,2)
        assert (u0['mode'],u0['shader'],u0['role'])==('F',shader,'read')
        assert (w['kind'],int(w['applied']),w['source'],w['fragment'])==(arm,0 if arm=='F'else i+1,shader if arm=='F'else SHADER,'facade_fs'if arm=='F'else'w_facade_'+arm)
        assert draws[k]==expected[s]
        assert list(fields[k])==INPUTS+([]if arm=='F'else CAP)+OUT
        assert len({r['shadow_refresh']for r in fields[k].values()})==1
    def checked(s,t):
        k=s,t;pack={};sigs={}
        for tag,row in fields[k].items():
            p=data(run,s,t,tag);a,sha=raw(p,row['sha'])
            b,h=nums(row,'rowbytes rows');assert len(a)==b*h
            if tag in CAP+OUT:
                width,height=((768,541)if tag=='planarZ'else(W,H))
                arr=np.frombuffer(a,'<u4').reshape(height,width,-1)
                assert arr.shape[2]==(4 if tag in 'abc'else 2 if tag=='d'else 1)
                pack[tag]=arr
            else:pack[tag]=a
            sigs[tag]=sha
        a=np.frombuffer(pack['globals'],'<f4').reshape(48,4)
        assert a[:4].astype('>f4').tobytes().hex()==views[s,]['vp_f32_hex']
        assert a[8:12].astype('>f4').tobytes().hex()==body[s,]['body_hex']
        tiles={i:v.split(':')for i,v in [r.split('=',1)for r in pack['tiles'].decode().splitlines()]}
        ids=json.loads(pack['fine'])
        assert ids==act[s]
        for j in ids:assert fine[str(j)]==tiles[str(j)][:8]
        assert sigs['traffic']==old[s]['traffic_sha']
        for tag in PIC:
            a,sha=raw(image(run,s,t,tag));sigs[tag]=sha
            pack[tag]=np.frombuffer(a,'u1').reshape((*u.SHAPE[tag],4))
        o=obs[k];rec=(run,s,t,*nums(o,'uploads charged'),fields[k]['globals']['shadow_refresh'],len(draws[k]),len(ids),len(tiles),int(sigs['globals']==old[s]['globals_sha']),int(sigs['fine']==old[s]['fine_sha']),*[sigs.get(x,'')for x in INPUTS+CAP+OUT+PIC])
        return pack,sigs,rec
    return checked
def capture(label):
    watch()
    if label!='pilot':freeze(M/'observe-lock.sha256',D,FORM)
    if label=='repeat':freeze(M/'observe-repeat-lock.sha256',D,REPEAT)
    names,seq,n=runs(label)
    index=[];deltas=[];count=[];points=[];word=[];sets=[]
    coords=defaultdict(list)
    for s,x,y in lookup('points.csv'):coords[s].append((x,y))
    for run in names:
        checked=archive(label,run,seq,n);print('verified index',run,flush=True)
        for s in seq:
            ref={};prev={};look=defaultdict(set);values=defaultdict(set)
            for t in range(n):
                pack,sigs,receipt=checked(s,t)
                index.append(receipt)
                if t==0:ref=pack;prev=sigs
                for tag in sigs:
                    values[tag].add(sigs[tag])
                    if sigs[tag]==prev[tag]:continue
                    if tag in INPUTS:continue
                    b=ref[tag];a=pack[tag]
                    yy,xx=np.nonzero(np.any(b!=a,axis=2));assert len(yy)>0
                    for y,x in zip(yy,xx):
                        lhs=b[y,x];rhs=a[y,x]
                        mask=sum(int(i!=j)<<j0 for j0,(i,j)in enumerate(zip(lhs,rhs)))
                        d=[int(i)-int(j)for i,j in zip(rhs,lhs)]
                        deltas.append((run,s,tag,0,t,x,y,mask,lhs.tobytes().hex(),rhs.tobytes().hex(),*d,*(['']*(4-len(d)))))
                        look[tag].add((x,y))
                for x,y in coords[s]:
                    a=pack['a'][y,x,0].item() if 'a'in pack else ''
                    out=[f'{v:08x}' for tag in CAP if tag in pack for v in pack[tag][y,x]]
                    if len(out)==0:out=['']*15
                    points.append((run,s,t,x,y,pack['main'][y,x].tobytes().hex(),pack['post'][y,x].tobytes().hex(),int(pack['mainZ'][y,x,0]),a,*out))
                if 'a'in pack:
                    ids=pack['a'][:,:,0].copy()
                    branch=ids>>31
                    sha=hashlib.sha256(ids.tobytes()).hexdigest()
                    if run[-1]=='C':
                        assert not branch.any()and not pack['a'][:,:,1:].any()and not any(pack[k].any()for k in 'bcde')
                    if run[-1]=='W':
                        low=branch==0
                        assert not pack['a'][:,:,1:][low].any()and not any(pack[k][low].any()for k in 'bcde')
                    word.append((run,s,t,sha,np.count_nonzero(ids),np.count_nonzero(branch)))
                del pack
            for tag in values:
                count.append((run,s,tag,n,len(values[tag]),''if tag in INPUTS else len(look[tag])))
            sets.append((run,s,len(look['main']),len(set().union(*(look[tag]for tag in CAP)))if run[-1]!='F'else'',len(look['main']&set().union(*(look[tag]for tag in CAP)))if run[-1]!='F'else''))
            del ref
            print(run,s,[(k,len(v))for k,v in look.items()if v],flush=True)
    def tab(name,h,rows):table(label+'_'+name+'.csv',h,rows)
    tab('index','run serial rep uploads charged shadow_refresh draws fine_count residents same_i04_globals same_i04_fine '+' '.join(INPUTS+CAP+OUT+PIC),index)
    tab('deltas','run serial tag lhs rhs x y lane_mask left_bytes right_bytes delta0 delta1 delta2 delta3',deltas)
    tab('captures','run serial rep x y main_bgra post_bgra mainZ_bits key ax ay az aw bx by bz bw cx cy cz cw dx dy ex',points)
    tab('counts','run serial tag reads digests different_coordinates',count)
    tab('events','run serial main_positions attachment_positions main_and_attachment',sets)
    tab('keys','run serial rep ax_sha nonzero high',word)
    store(label+'_archive.sha256')
if __name__=='__main__':capture(sys.argv[1])
