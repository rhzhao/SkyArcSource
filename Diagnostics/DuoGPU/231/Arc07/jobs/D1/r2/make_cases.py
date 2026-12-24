"""Export six minimal, real F230 source quads, plus matched retrospective cuts."""
from coverage import *
def extract():
    s=fx.load();q=np.fromfile('sample-vp.f32','<f4')
    src=q[22:].reshape(-1,4,10)
    data=[]
    def add(kind,x,y,pg,first,expected):
        matches=np.flatnonzero((s['page']==pg)&(s['first']==first))
        assert len(matches)==1
        i=matches[0]
        if s['page'][i-1]==pg and s['face'][i-1]==s['face'][i]:i-=1
        a,b=src[i-1],src[i]
        assert s['page'][i]==pg and s['face'][i]==s['face'][i+1]
        assert np.array_equal(a[[0,2]],b[:2])
        assert (s['paint'][i]==s['paint'][i+1]).all()
        corners=np.vstack((a[:3],b[2],a[3]))
        data.append(dict(name=kind,point=[x,y],page=pg,first=int(s['first'][i]),tag=int(s['tag'][i]),
                         indices=s['vertex'][i:i+2].tolist(),world=corners[:4,:3].tolist(),
                         check_clip=corners[:,6:].tolist(),expect=expected))
    for r in read(Path('edge-witness.csv')):
        if r['case']=='WorldOne' and r['sample']=='0':
            add(r['event'],float(r['x']),float(r['y']),int(r['page']),int(r['first_left']),
                dict(before=[int(t)for t in r['old_hits'].split()],after=[int(t)for t in r['new_hits'].split()]))
    for r in read(Path('local-witness.csv')):
        if r['case']=='WorldBoth' and r['kind']in ('brick40','wood43','identity33','aa_curb0'):
            assert r['page_before']==r['page_after']and r['first_before']==r['first_after']
            add(r['kind'],int(r['x'])+.5,int(r['y'])+.5,int(r['page_before']),int(r['first_before']),
                dict(parent=int(r['first_before']),raw=[r['raw_hex_before'],r['raw_hex_after']],
                     fp=[float(r['fp_before']),float(r['fp_after'])],curb_delta=float(r['fixed_p_curb0_delta']or 0)))
    assert len(data)==6
    dump('cases.json',dict(origin=q[:3].tolist(),eye=q[3:6].tolist(),vp_columns=q[6:22].reshape(4,4).tolist(),
                           frame=325,source='F230 atlas152/06.z',cases=data))
def focus():
    base=[tuple(map(int,r.values()))for r in read(Path('325-F.csv'))]
    tile=[tuple(map(int,r.values()))for r in read(Path('325-ST.csv'))]
    cuts=[379401,565695]
    assert sum(1 for r in tile if r[1:4]==(7,*cuts))==1
    a=owner(325)
    rows=[]
    for suffix,where in [('left',cuts[:1]),('right',cuts[1:]),('both',cuts)]:
        cmd=[]
        for sn,p,lo,hi,w,o,c,t,j,k,t0,t1 in base:
            if p!=7:
                cmd.append((sn,p,lo,hi,w,o,c,t,len(cmd),k,t0,t1));continue
            b=[lo]+where+[hi]
            for x,y in zip(b,b[1:]):
                ft=next(r[10] for r in tile if r[1]==p and r[2]==x)
                lt=next(r[11] for r in tile if r[1]==p and r[3]==y)
                cmd.append((sn,p,x,y,w,x*w,y-x,(y-x)//3,len(cmd),k,ft,lt))
        assert check(cmd,base)=='ok'and len(cmd)==36+len(where)
        rebased=sum(r[7]for r in cmd if base[r[9]][2]!=r[2])
        rebased_winners=np.count_nonzero((a['pg']==7)&(a['first']>=where[0]))
        table('325-p7-'+suffix+'.csv',FIELD,cmd)
        rows.append((suffix,' '.join(map(str,where)),len(cmd),sum(r[7]for r in cmd),sum(r[4]*r[6]for r in cmd),rebased,rebased_winners))
    table('p7-contrast.csv','case,cut_indices,draws,triangles,index_bytes,rebased_primitive_ids,rebased_cpu_winners',rows)
if __name__=='__main__':
    assert Path.cwd().parent==K
    assert verify()==Path('inputs.sha256').read_text()
    extract();focus()
