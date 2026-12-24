"""Read only the three admissible, complete R6 groups and only the 558 image payloads."""
from core6 import *
INPUTS='globals rev tiles traffic fine cloud shadow leaves'.split()
DEPTH=['mainZ','planarZ']
AUX={'a':4,'b':4,'c':4,'d':2,'e':1}
WORDS='key lx ly lz dx0 dx1 dx2 dy0 dy1 dy2 nx ny nz footprint paintW'.split()
PIX_SIGN='x y x0 y0 lane'
SIGNATURE='run rep '+PIX_SIGN
def data(run,rep,tag):
    assert run in RUNS and rep in FOUR
    stem=f'{FRAME}-{rep:04d}'
    if tag in ('main','planar'):return M/run/tag/(stem+'.bgra')
    assert tag in INPUTS+DEPTH+list(AUX)
    return M/run/'data'/(stem+'-'+tag+'.bin')
def header(run):
    return ['platform.txt','fixed.txt','observed.csv','witness.csv','inputs.csv','routes.csv','draws.csv']
def chronology():
    root=M/'normal6-result-lock.sha256';names={}
    if root.is_file():
        names=manifest(root)
        for p in ('maclab/normal6-lock.sha256',):
            if p in names:assert names[p]==LOCKSHA
    out=[]
    for run in RUNS:
        logfile=ARC/'logs'/(run+'.log')
        assert logfile.is_file()and 'test result: ok. 1 passed; 0 failed;'in logfile.read_text(),run
        h=sha(logfile)
        if names:assert names[logfile.relative_to(ARC).as_posix()]==h
        for fn in header(run):
            path=M/run/fn;assert path.is_file()
            if names:assert names[path.relative_to(ARC).as_posix()]==sha(path)
            else:sha(path)
        out.append((run,h,sha(root)if names else'',int(bool(names))))
    return out
def select(run,file):
    return [r for r in rows(M/run/(file+'.csv'))if int(r['serial'])==FRAME]
def keyed(run,file):
    seq=select(run,file);assert [int(r['rep'])for r in seq]==list(FOUR),(run,file)
    return seq
def validate_key(k,kind,allowed):
    if kind not in ('C','N'):raise ValueError('unknown_group')
    if type(k)!=int or k<0 or k>=2**32:raise ValueError('width')
    if not k:return 'empty'
    pg,first,tag,high=decode(k)
    if tag==127:raise ValueError('reserved')
    if kind=='C'and high:raise ValueError('C_high')
    if pg not in allowed:raise ValueError('page')
    tags,commands=allowed[pg]
    if first//3>=len(tags):raise ValueError('page_index')
    if not any(start<=first<end for start,end in commands):raise ValueError('draw')
    if tags[first//3]!=tag:raise ValueError('tag')
    return 'valid'
def validate_vec(v,kind,allowed):
    if len(v)!=15:raise ValueError('attachment_size')
    result=validate_key(v[0],kind,allowed)
    if (kind=='C'or result=='empty'):
        if any(v[1:]):raise ValueError('unused')
    else:
        f=[uf(i)for i in v[1:]]
        if not all(math.isfinite(x)for x in f):raise ValueError('nonfinite')
        if int(round(f[-1]))!=decode(v[0])[2]:raise ValueError('rounding')
    return result
def drawtable():
    pins=manifest(R5/'handoff.sha256',R5SHA);allowed={}
    for pg,start,end,size in expected_draws():
        assert end>start and start%3==end%3==0
        if pg not in allowed:
            p=R5/f'stage/tags-{pg}.z';assert sha(p)==pins[p.relative_to(R5).as_posix()]
            allowed[pg]=(zlib.decompress(p.read_bytes()),[])
        assert len(allowed[pg][0])*3>=end
        allowed[pg][1].append((start,end))
    return allowed
def metadata(run):
    arm=run[-1]
    obs=keyed(run,'observed')
    routes=keyed(run,'routes')
    witness=keyed(run,'witness')
    draws=defaultdict(list);fields=defaultdict(dict)
    for r in select(run,'draws'):
        draws[int(r['rep'])].append(ints(r,'page first_index end_index index_bytes alternate'))
    assert list(draws)==list(FOUR)
    for r in select(run,'inputs'):
        t=int(r['rep']);assert r['stored']=='1'and r['tag']not in fields[t]
        fields[t][r['tag']]=r
    v=next(r for r in rows(R5/'stage/view_check.csv')if r['serial']=='558')
    reference=[r for r in rows(R5/'stage/formal_index.csv')if r['run']=='obs1-F'and r['serial']=='558']
    assert list(fields)==list(FOUR)
    # R5 asset identity and pose are geometric preconditions, never value substitutes for R6.
    assert sha(M/run/'fixed.txt')=='113e01038961b2fff6e1defb437ae6aa76cc1c5b3cd81d67c81a1987d1ad94c6'
    active=[r for r in rows(R5/'stage/active.csv')if r['serial']=='558']
    out=[];digest_rows=[]
    for t in FOUR:
        o=obs[t];a=routes[t];b=witness[t]
        assert (o['origin'],o['role'],o['library'],o['sha'],o['rt'],o['planar'])==('F','read','2',BASE,'true','true')
        assert all(vf(float(o[k]))==vf(float(v[k]))for k in 'px py pz eye_x eye_y eye_z'.split())
        assert (a['mode'],a['role'],a['shader'],*ints(a,'library pages active_draws switches'))==('F','read',BASE,2,22,0,0)
        assert (b['kind'],b['source'],b['fragment'])==(arm,SHADER,'w_facade_'+arm)
        assert int(b['applied'])==61+t # zero-based pose index 15, recorded count after each read
        assert draws[t]==[(*v0,0)for v0 in expected_draws()]and len(draws[t])==20
        assert ints(o,'uploads charged')==ints(reference[t],'uploads charged')
        idx=fields[t]
        assert set(idx)==set(INPUTS+DEPTH+list(AUX))
        assert len({v0['shadow_refresh']for v0 in idx.values()})==1
        h={}
        for tag,row in idx.items():
            path=data(run,t,tag)
            size,lines=ints(row,'rowbytes rows')
            if tag in AUX:assert (size,lines)==(W*4*AUX[tag],H)
            if tag=='mainZ':assert (size,lines)==(W*4,H)
            if tag=='planarZ':assert (size,lines)==(3072,541)
            assert path.stat().st_size==size*lines and sha(path)==row['sha'],(run,t,tag)
            h[tag]=row['sha']
        for tag,sz in (('main',W*H*4),('planar',768*541*4)):
            path=data(run,t,tag);assert path.stat().st_size==sz;h[tag]=sha(path)
        raw=data(run,t,'globals').read_bytes();vp=struct.unpack_from('<16f',raw)
        assert vp==struct.unpack('>16f',bytes.fromhex(v['vp_f32_hex']))
        assert struct.unpack_from('<3f',raw,20*16)==tuple(vf(float(v[k]))for k in 'eye_x eye_y eye_z'.split())
        assert struct.unpack_from('<3f',raw,21*16)==tuple(vf(float(v[k]))for k in 'px py pz'.split())
        assert struct.unpack_from('<2f',raw,28*16)==(W,H)
        ids=json.loads(data(run,t,'fine').read_text())
        assert ids==[int(v0['tile'])for v0 in active] and len(ids)==23
        tiles={int(i):b0.split(':')for i,b0 in (line.split('=',1)for line in data(run,t,'tiles').read_text().splitlines())}
        for i,old in zip(ids,active):
            assert (tiles[i][1],tiles[i][3])==(old['vsha'],old['isha'])
        digest_rows.append((run,t,*[h[k]for k in INPUTS+DEPTH+['planar','main']+list(AUX)]))
        out.append((run,t,b['fragment'],b['source'],b['applied'],len(draws[t]),len(ids),len(tiles),o['uploads'],o['charged'],idx['globals']['shadow_refresh'],int(h['globals']==reference[t]['globals']),int(h['fine']==reference[t]['fine'])))
    return out,digest_rows
def sparse(run,rep,tag,positions):
    n=AUX.get(tag,1)*4;fmt='<'+('4B'if tag=='main'else str(n//4)+'I')
    found={}
    with data(run,rep,tag).open('rb')as stream:
        for x,y in sortedq(positions):
            stream.seek((y*W+x)*n)
            found[x,y]=struct.unpack(fmt,stream.read(n))
    return found
def group_payload(run,rep,cells,neighbors,pos,cohorts,allowed):
    arm=run[-1]
    parts={k:sparse(run,rep,k,(neighbors if k=='a'else pos))for k in AUX}
    image=sparse(run,rep,'main',pos);depth=sparse(run,rep,'mainZ',pos)
    sample=[];observed=[];counts=Counter()
    for origin in sortedq(cells):
        targets=corners(origin);keys=[parts['a'][q][0]for q in targets]
        for k in keys:validate_key(k,arm,allowed)
        kind=classify(keys)
        match=sum(printable(k)==neighbors[q]['actual']for q,k in zip(targets,keys))
        raw_mask=sum(int(bool(qualify(k)))<<i for i,k in enumerate(keys))
        target_mask=sum(int(q in pos)<<i for i,q in enumerate(targets))
        observed.append((run,rep,*origin,cells[origin]['group'],kind,target_mask,raw_mask,match,*[f'{k:08x}'for k in keys],*[printable(k)for k in keys]))
        counts[(kind,'cells')]+=1
        for p,k in zip(targets,keys):
            if p not in pos:continue
            words=sum((parts[tag][p]for tag in AUX),())
            valid=validate_vec(words,arm,allowed)
            pred=pos[p];pg,first,material,branch=decode(k)
            match=bool(pg==7 and first==pred[0]and material==32)
            kindmatch=kind==pred[2]
            counts[(kind,'samples')]+=1
            counts[(kind,'exact')]+=int(match)
            counts[(kind,'high')]+=int(k>>31)
            previous=neighbors[p]
            sample.append((run,rep,*p,*origin,lane(p),pred[1],pred[0],pred[2],kind,int(kindmatch),int(match),pg,first,material,(branch if arm=='N'else''),*[int(p in m)for m in cohorts.values()],*image[p],depth[p][0],depth[p][0]-int(previous['cpuZ_bits']),*[f'{x:08x}'for x in words]))
    return sample,observed,[(run,rep,k,c['cells'],c['samples'],c['exact'],c['high'] if arm=='N'else'')for k in sorted({k for k,l in counts})for c in [{j:counts[k,j]for j in ('cells','samples','exact','high')}]]
def collect():
    guard();cells,neighbors,pos,cohorts=load_geometry()
    status=chronology()
    packets=[];digests=[]
    for run in RUNS:
        info,hashes=metadata(run);packets+=info;digests+=hashes
    alltags=INPUTS+DEPTH+['planar','main']+list(AUX)
    put('status.csv','run log_sha result_lock_sha lock_present',status)
    put('registration.csv','run rep fragment source_sha applied draws fine residents uploads charged shadow_refresh same_R5_globals same_R5_fine',packets)
    put('readbacks.csv','run rep '+' '.join(alltags),digests)
    consistency=[]
    for run in RUNS:
        rr=[r for r in digests if r[0]==run]
        for i,tag in enumerate(alltags):
            n=len({r[i+2]for r in rr});consistency.append((run,tag,n))
    put('distinct.csv','run tag full_plane_sha_count',consistency)
    allowed=drawtable()
    summary=[];corn=[];allrows=[]
    for run in RUNS:
        for t in FOUR:
            rs,blocks,counts=group_payload(run,t,cells,neighbors,pos,cohorts,allowed)
            assert len(rs)==258 and len(blocks)==71
            summary+=counts;corn+=blocks;allrows+=rs
    put('samples.csv',SIGNATURE+' first_a predicted_first predicted_group group group_match identity_match page first material derivative i02 W8 W37 B G R A z_bits z_minus_cpu_ulp '+' '.join(WORDS),allrows)
    put('cells.csv','run rep x0 y0 predicted_group group fixture_mask measured_mask corners_matching key_tl key_tr key_bl key_br top_left top_right bottom_left bottom_right',corn)
    put('strata.csv','run rep group blocks points exact derived',summary)
    keep('inputs.sha256')
    print('accepted positions',len(allrows),'blocks',len(corn),'source files',len(PINS))
if __name__=='__main__':
    assert Path.cwd()==HERE and sys.argv[1].isalnum()
    out=HERE/sys.argv[1];out.mkdir();os.chdir(out);collect()
