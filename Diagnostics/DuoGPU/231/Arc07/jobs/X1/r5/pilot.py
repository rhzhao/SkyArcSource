"""Scope X1 at the original 325 window. Historical outcomes always retain their R2 label."""
from census import *
N=128*96
def previous():
    read(X/'r2/probe.metal','e8706718da9f9d88ebe3160656dea1c59a2ceb3266c44d6f8a19fed38b6428ae')
    pins=asjson(X/'r2/mac01.json')['raw_sha256']
    raw={}
    for f,digest in pins.items():
        arm,attribute,_=f.split('.')
        value=read(M/'x1r2-01'/f,digest)
        raw[arm,attribute]=np.frombuffer(value,'<u4').reshape(N,-1)
    d=raw['direct0','detail'];b=raw['bc3','detail']
    direct=raw['direct0','record'];res=raw['bc3','record']
    visibility=raw['record16','record']
    cover=direct[:,0]!=0
    for arm in ('direct0','direct1','bc3','bc2','retain','record16'):
        assert np.array_equal(raw[arm,'record'][:,0],direct[:,0])
    for arm in ('direct1','retain'):assert np.array_equal(d,raw[arm,'detail'])
    for stage in ('direct0','direct1','bc3','bc2','retain','record16'):
        assert np.array_equal(raw[stage,'depth'][:,0],d[:,3])
    assert np.array_equal(visibility,raw['retain','record'])
    assert not np.any(visibility[~cover])
    assert np.array_equal(d[:,1],b[:,1])
    for branch in (d,b):
        mat=branch[:,0].view('<f4')
        assert np.all(np.rint(mat)==branch[:,1])
        gate=np.where(mat==33.,33,np.where(mat==0.,0,np.where((mat>=38.)&(mat<=45.),np.where(mat==np.rint(mat),np.rint(mat),100),-1)))
        assert np.all(gate==branch[:,2].view('<i4'))
    f=d[:,0]!=b[:,0]
    assert np.array_equal(f,d[:,2]!=b[:,2])
    pure=f&(d[:,3]==b[:,3])&np.all(direct==res,1)
    assert (count(cover),count(f),count(pure))==(9781,1287,69)
    return raw,cover,f,pure
def words(v):return ' '.join(hx(w) for w in v)
def evaluate():
    geom=Geom()
    cap=Capture('formal')
    old,old_cover,old_branch,old_only=previous()
    for name in ('x1_template.metal','r3/report.md','r2/report.md'):
        read(X/name)
    y,x=np.mgrid[640:736,704:832]
    i=(y*W+x).reshape(-1)
    x=x.ravel();y=y.ravel()
    a=cap.raw('obs2-W',325,0,'a')[i,0]
    z=cap.raw('obs2-W',325,0,'mainZ')[i]
    addr=a&GEO
    eligible=geom.admitted[addr]
    assert not np.any(a[eligible]>>31)
    key=(addr>>19<<24)|((addr&MASK)+1)
    face=np.frombuffer(read(X/'r3/faces.bin'),'<u4').reshape(-1,8)
    face_ix=(face[:,0]<<SH)+face[:,1]//3
    match=np.searchsorted(face_ix,addr[eligible])
    assert np.all(face_ix[match]==addr[eligible])
    vertex_pair=(face[match,0].astype('u8')[:,None]<<32)+face[match,2:5]
    distinct_tri=len(np.unique(match))
    distinct_v=len(np.unique(vertex_pair))
    assert np.all(geom.width[addr[eligible]>>SH]==4)
    oldrecord=old['direct0','record'];oldd=old['direct0','detail'];oldb=old['bc3','detail']
    exact=eligible&old_cover&(oldrecord[:,0]==key)
    assert np.all((a[exact]>>24)==oldd[exact,1])
    samez=exact&(z==oldd[:,3])
    first=int(np.flatnonzero(samez&old_only)[0])
    negative=[]
    def save(j,why):
        negative.append(dict(reason=why,x=int(x[j]),y=int(y[j]),new_W_key=hx(a[j]),new_W_mat=(int(a[j])>>24)&127,
             new_W_depth=hx(z[j]),converted_address=hx(key[j]),R2_record16=words(old['record16','record'][j]),
             R2_direct_RGB=words(oldrecord[j,1:]),R2_resolve_RGB=words(old['bc3','record'][j,1:]),
             R2_direct_raw=hx(oldd[j,0]),R2_direct_rint=int(oldd[j,1]),R2_direct_predicate=oldd[j,2].view('<i4'),
             R2_resolve_raw=hx(oldb[j,0]),R2_resolve_rint=int(oldb[j,1]),R2_resolve_predicate=oldb[j,2].view('<i4'),
             R2_D32=hx(oldd[j,3]),R2_estimated_depth=hx(oldb[j,3])))
    for j in np.flatnonzero(samez&old_only):save(j,'R2_raw_gate_change_only')
    for j in np.flatnonzero(eligible&~exact):save(j,'different_address_do_not_join')
    details=[]
    for label,mask in [('R2_covered',old_cover),('R2_and_W_address',exact),('R2_and_W_address_D32',samez)]:
        for tag in (-1,0,33,40,43):
            keep=mask if tag<0 else mask&(oldd[:,1]==tag)
            details.append(dict(predicate=label,tag='all' if tag<0 else tag,pixels=count(keep),
                     R2_raw_gate_changed=count(keep&old_branch),R2_only_raw_gate_changed=count(keep&old_only)))
    n=count(eligible)
    tallies=dict(window_pixels=N,stamps=count(a),no_stamp=count(a==0),outside_bitset=count((a!=0)&~eligible),eligible=n,
                 triangles=distinct_tri,vertices=distinct_v,scan_bytes=N*16,whole_screen_slot_bytes=P*16,
                 window_store_plus_read=N*32,whole_screen_store_plus_read=P*32,
                 window_colour_depth_store_load=16*N,whole_screen_colour_depth_store_load=P*16,
                 qualifying_visible_bytes=n*16,three_vertices_and_indices=n*(3*24+3*4),
                 distinct_index_and_vertex_addresses_bytes=distinct_tri*12+distinct_v*24,
                 duplicate_vertex_transforms_model=3*n,barycentric_helper_scalars_model=6*n,
                 projected_integer_inner_loop_upper_bound=6*23*n,flag_bytes=sum(len(read(X/f'metal/page-{pg}.bits')) for pg in ARCH),
                 draw_constants_model=len(cap.cmd[325])*16)
    history=dict(R2_all_coverage=count(old_cover),R2_branch_mismatches=count(old_branch),
             W_eligible_with_R2_different_address=count(eligible&~exact),intersect_address=count(exact),
             R2_branch_mismatches_among_matching_addresses=count(exact&old_branch),
             intersect_address_depth=count(samez),R2_branch_changes_on_matching_key_depth=count(samez&old_branch),
             R2_only_raw_gate_changes_on_matching_key_depth=count(samez&old_only),first_negative=[int(x[first]),int(y[first])])
    print(tallies,history)
    if '--trial' in sys.argv:return
    publish('pilot_cases.csv',negative)
    publish('pilot_strata.csv',details)
    finish('pilot.json',dict(W_325=tallies,historical_overlap=history))
if __name__=='__main__':evaluate()
