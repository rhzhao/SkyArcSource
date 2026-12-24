"""Receiver census per distinct (a.x plane, mainZ plane) within an arm/pose."""
from observe5 import *
def whole(s):
    return np.frombuffer(zlib.decompress(Path(f'whole-{s}.z').read_bytes()),'<u4').reshape(H,W,4)
def dec(v):
    if not v:return ('','','','')
    return (v>>19&31,(v&0x7ffff)*3,v>>24&127,v>>31)
def address(key):
    return '/'.join(str(x)for x in dec(key)[:3])if key else ''
def addr(h):
    return ((h.t.tag<<24)|(h.t.page<<19)|(h.t.first//3)) if h and h.t.kind=='facade'else 0
def camera_keys(label):
    watch()
    if label!='pilot':freeze(M/'observe-lock.sha256',D,FORM)
    if label=='repeat':freeze(M/'observe-repeat-lock.sha256',D,REPEAT)
    cap={(r['run'],*nums(r,'serial rep')):r for r in read(label+'_index.csv')}
    reads=defaultdict(dict)
    for r in read(label+'_keys.csv'):
        s,t=nums(r,'serial rep');run=r['run']
        reads[s,run,t]=r
    source={};samples=[];census=[];meta=[];checks=[];mats=[];groups={}
    labels={p:np.frombuffer(zlib.decompress(Path(f'tags-{p}.z').read_bytes()),'u1')for p in range(1,23)}
    assert all(a.shape[0]<=524288 and a.max()<127 for a in labels.values())
    draws=defaultdict(list)
    for r in read('expected_f.csv'):draws[int(r['serial'])].append(nums(r,'page first_index end_index'))
    for s in runs(label)[1]:
        model=whole(s);base=model[:,:,0];depth=model[:,:,1];snap=model[:,:,2]
        allowed=np.full(1<<24,255,dtype='u1')
        for p,lo,hi in draws[s]:
            assert lo%3==hi%3==0 and hi//3<=len(labels[p])
            sl=slice((p<<19)+lo//3,(p<<19)+hi//3)
            assert np.all(allowed[sl]==255)
            allowed[sl]=labels[p][lo//3:hi//3]
        for observed in [base,snap]:
            assert not np.any((observed!=0)&(allowed[observed&0xffffff]!=(observed>>24)))
        for run in (r for r in runs(label)[0]if r[-1]!='F'):
            for t in range(runs(label)[2]):
                row=reads[s,run,t];idx=cap[run,s,t]
                key=(s,run,row['ax_sha'],idx['mainZ'])
                ref=groups.setdefault(key,t)
                checks.append((run,s,t,ref))
                if ref!=t:continue
                v,_=raw(data(run,s,t,'a'),idx['a'])
                k=np.frombuffer(v,'<u4').reshape(H,W,4)[:,:,0].copy()
                assert hashlib.sha256(k.tobytes()).hexdigest()==row['ax_sha']
                v,_=raw(data(run,s,t,'mainZ'),idx['mainZ'])
                z=np.frombuffer(v,'<u4').reshape(H,W)
                arm=run[-1]
                ids=(k&0xffffff);norm=k&0x7fffffff;tag=norm>>24;branch=(k>>31).astype('?')
                hit=(k!=0);active=(base!=0)
                assert (int(hit.sum()),int(branch.sum()))==nums(row,'nonzero high')
                unknown=hit&(allowed[ids]==255)
                material_bad=hit&(allowed[ids]!=255)&(allowed[ids]!=tag)
                incorrect=branch!=(((tag==32)|(tag==37)|(tag==63))if arm=='W'else False)
                assert not np.any(tag==127)
                counter=np.bincount(tag[hit],minlength=128)
                enabled=np.bincount(tag[branch],minlength=128)
                for q in range(128):
                    if counter[q]or q in(32,37,63,64,65,66,67):
                        mats.append((run,s,t,q,counter[q],enabled[q]))
                # Partition by CPU/GPU key presence and normalized identity.
                actual=hit&active
                mismatch=actual&(base!=norm);exact=actual&(base==norm)
                changed_tag=mismatch&(tag!=(base>>24))
                changed_page=mismatch&((ids>>19)!=((base>>19)&31))
                only_cpu=active&~hit;only_obs=hit&~active
                distance=z.astype('i8')-depth
                closer=(distance>32);close=np.abs(distance)<=32
                masks=[hit,branch,unknown,material_bad,incorrect,active,~(hit|active),only_cpu,only_obs,actual,exact,mismatch,changed_tag,changed_page,
                    hit&(snap==norm),hit&(norm!=base)&(snap==norm),hit&(norm==base)&(snap!=norm),
                    exact&close,exact&closer,exact&(distance< -32),mismatch&close,mismatch&closer,mismatch&(distance< -32),
                    only_cpu&close,only_cpu&closer,only_cpu&(distance< -32)]
                sums=[np.count_nonzero(mask)for mask in masks]
                assert sums[6]+sum(sums[7:10])==W*H and sums[10]+sums[11]==sums[9]
                assert sum(sums[-9:])==sums[5]
                census.append((run,s,t,*sums))
                diff=(base!=norm)|(snap!=norm)|unknown|material_bad|incorrect
                linear=np.flatnonzero(diff)
                # Packed u32 lanes: linear id, raw key, exact key, exact z, snap key, snap z, submitted mainZ.
                out=np.column_stack([linear,k.ravel()[linear],model.reshape(-1,4)[linear],z.ravel()[linear]]).astype('<u4')
                file=f'diff-{run}-{s}-{t}.z'
                with open(file,'xb')as f:f.write(zlib.compress(out.tobytes(),1))
                meta.append((run,s,t,file,len(out),hashlib.sha256(out.tobytes()).hexdigest()))
                for name,mask in [
                    ('bad_page_or_index',unknown),('bad_material',material_bad),('bad_branch',incorrect),
                    ('cpu_only',only_cpu),('observed_only',only_obs),('tag_change',changed_tag),('page_change',changed_page),
                    ('same_tag_change',mismatch&~changed_tag),('snap_repairs',hit&(norm!=base)&(snap==norm)),
                    ('snap_breaks',hit&(norm==base)&(snap!=norm)),('exact_nearer_z',exact&closer),('exact_farther_z',exact&(distance< -32))]:
                    where=np.flatnonzero(mask)
                    if len(where):
                        i=int(where[0]);y,x=divmod(i,W)
                        samples.append((run,s,t,x,y,name,len(where),address(int(k[y,x])),address(int(base[y,x])),address(int(snap[y,x])),z[y,x],depth[y,x],distance[y,x]))
        print(label,s,census[-1][3:16],flush=True)
    def tab(name,h,rows):table(label+'_'+name+'.csv',h,rows)
    tab('census','run serial rep written high invalid_id invalid_material invalid_high cpu neither cpu_only observed_only overlap exact different different_tags different_pages snap_exact snap_repairs snap_breaks exact_close exact_nearer exact_farther diff_close diff_nearer diff_farther cpu_only_close cpu_only_nearer cpu_only_farther',census)
    tab('examples','run serial rep x y kind count actual model snapped mainZ_bits modelZ_bits mainZ_minus_model_ulp',samples)
    tab('materials','run serial rep tag written high',mats)
    tab('equivalent','run serial rep key_depth_representative',checks)
    tab('diff_index','run serial rep file records uncompressed_sha256',meta)
    store(label+'_raster.sha256')
if __name__=='__main__':camera_keys(sys.argv[1])
