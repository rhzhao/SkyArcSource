"""Independent byte-level checks, fault injection and compact delivery tables."""
from focus5 import *
import math
def check_range(row,keys):
    for key in keys.split():
        assert key in row
def key_legal(rawkey,s,arm,draws,tags):
    # Independent scalar unpacking using division, not the image-vector masks.
    if arm=='F':return 'unavailable'
    if rawkey==0:return 'empty'
    high,low=divmod(rawkey,2147483648)
    tag,uid=divmod(low,16777216)
    page,tri=divmod(uid,524288)
    if tag==127:return 'reserved'
    if page not in tags:return 'page'
    if tri>=len(tags[page]):return 'page_extent'
    if not any(pg==page and first<=tri*3 and tri*3+3<=end for pg,first,end in draws[s]):return 'draw_extent'
    if tag!=tags[page][tri]:return 'tag'
    if high!=int(arm=='W'and tag in {32,37,63}):return 'high'
    return (page,tri*3,tag,high)
def compact(stage,detail):
    focus=lookup(detail/'surface.csv')
    evidence=read(detail/'paired.csv')
    cover=lookup(detail/'fine.csv')
    points=lookup(stage/'points.csv')
    assert len(points)==44
    seq=defaultdict(list)
    for r in evidence:seq[r['run'],xy(r)].append(r)
    accepted=[];historic=[];fh=[]
    draws=defaultdict(list)
    for r in read(stage/'expected_f.csv'):draws[int(r['serial'])].append(nums(r,'page first_index end_index'))
    tags={n:zlib.decompress((stage/f'tags-{n}.z').read_bytes())for n in range(1,23)}
    assert max(map(len,tags.values()))==499964 and sum(map(len,tags.values()))==8366240
    for q,r in sorted(points.items()):
        s,x,y=q;model=focus[q];tile=cover[q]
        assert all(model[k]=='1'for k in ('inside','same_snap'))and model['front_coplanar']=='0'
        row=[*q,r['family'],model['first'],model['original_parts'],model['original_info'],model['primitive0'],model['offset_bytes'],model['area_px2'],model['edge_px'],model['tilt_deg'],tile['tile'],tile['selected_order'],tile['first_index']]
        for run in ('obs1-F','obs2-W','obs3-C','obs4-W'):
            rr=seq[run,q]
            assert len(rr)==4 and len({v['key']for v in rr})==1 and len({v['mainZ_bits']for v in rr})==1
            if run=='obs1-F':
                assert all(v['state']=='unobserved'and v['key']==''for v in rr)
            else:
                v=rr[0];num=int(v['key'])
                result=key_legal(num,s,run[-1],draws,tags)
                if num:
                    assert result==nums(model,'page first_index material')+(int(run[-1]=='W'),)
                    assert result[2]==32 and model['type']=='glass_32'and float(model['tilt_deg'])==90.
                else:assert result=='empty'and model['type']in ('town','ground')
                accepted.append((run,*q,model['type'],4,address(num),str(result)))
                row.append(f'{num:08x}')
            row.extend([rr[0]['mainZ_minus_cpu_ulp'],len({v['main_bgra']for v in rr})])
        historic.append(row)
    header='serial x y family cpu_first parts info primitive0 offset_bytes area_px2 edge_px tilt_deg fine_tile fine_order0 fine_first F_z_ulp F_colors W2_key W2_z_ulp W2_colors C3_key C3_z_ulp C3_colors W4_key W4_z_ulp W4_colors'
    assert all(len(r)==len(header.split())for r in historic)
    original=[r for r in historic if r[3]!='stored'];assert len(original)==33
    table('historic33.csv',header,original)
    table('stored11.csv',header,[r for r in historic if r[3]=='stored'])
    table('keys.csv','run serial x y cpu_surface repeats seen independent_division',accepted)
    # The 8, 37, and 51 labels derive only from within-arm comparisons. No historical or cross-arm claim.
    negatives=[]
    s=558;key=int(seq['obs4-W',(s,239,706)][0]['key'])
    assert key_legal(key,s,'W',draws,tags)==(7,238440,32,1)
    cases=[('empty',0,'W','empty'),('F_absence',key,'F','unavailable'),('tag127',key|(127<<24),'W','reserved'),('W_flag_removed',key-(1<<31),'W','high'),('C_flag_added',key,'C','high'),('page0',key-(7<<19),'W','page'),('page31',key+(24<<19),'W','page'),('index_out_of_page',(key&~524287)|524287,'W','page_extent'),('outside_draw',key&~524287,'W','draw_extent'),('wrong_material',key+(1<<24),'W','tag')]
    for name,v,arm,answer in cases:
        actual=key_legal(v,s,arm,draws,tags);assert actual==answer,(name,actual)
        negatives.append((name,arm,f'{v:08x}',answer,actual))
    q0=key_legal(4324470,545,'W',draws,tags)
    assert q0==(8,390498,0,0)
    negatives.append(('nonzero_key_tag0','W',f'{4324470:08x}',str(q0),str(q0)))
    table('negative.csv','case arm raw_hex expected result',negatives)
    # Actual bit fields, complete changing records and unchanged-color counterexamples.
    byrun=defaultdict(dict);events=read(detail/'events.csv');allraw=[];hist=[]
    for r in events:
        run=r['run'];q=xy(r);s,x,y=q
        rr=seq[run,q]
        assert len(rr)==4
        changing=bool(int(r['attachment']))
        datawords=[];colors=[];groups=[];st=[]
        for t,rawr in enumerate(rr):
            rgb=bytes.fromhex(rawr['main_bgra'])
            colors.append(rgb)
            assert t==int(rawr['rep'])
            if run[-1]=='F':
                datawords.append(());continue
            out=tuple(int(np.memmap(data(run,s,t,k),'<u4','r').reshape(H,W,-1)[y,x,i]) for k,n in zip(CAP,(4,4,4,2,1))for i in range(n))
            assert len(out)==15 and out[0]==int(rawr['key'])
            datawords.append(out)
            meaning=key_legal(out[0],s,run[-1],draws,tags)
            if meaning!='empty':assert meaning==nums(rawr,'page first_index material high')
        assert (len(set(datawords))>1)==changing
        assert (len(set(colors))>1)==bool(int(r['color']))
        qmodel=focus[q]
        for left,right in itertools.combinations(range(4),2):
            l,h=datawords[left],datawords[right]
            sig=[j for j in range(len(l))if l[j]!=h[j]]
            if not sig and colors[left]==colors[right]:continue
            delta=[int(b0)-int(a)for a,b0 in zip(colors[left],colors[right])]
            allraw.append((run,s,x,y,left,right,colors[left].hex(),colors[right].hex(),*[delta[j]for j in(2,1,0,3)],sum(1<<k for k in sig),' '.join(f'{v:08x}'for v in l),' '.join(f'{v:08x}'for v in h)))
            if sig:st.extend(sig)
        if st:assert not 0 in st
        k=datawords[0][0]if datawords[0]else None
        hist.append((run,*q,*nums(r,'color attachment'),r['changed'],qmodel['first'],qmodel['original_info'],rawr['state'],address(k)if k else'',k>>31 if k else'',min(st)if st else'',int(q in points),len(set(colors)),len(set(datawords))if k is not None else''))
    table('event_records.csv','run serial x y left right lhs_bgra rhs_bgra dR dG dB dA word_mask lhs_words rhs_words',allraw)
    table('events.csv','run serial x y color attachment fields model original_info state actual high first_word historical color_values word_vectors',hist)
    assert len(hist)==69 and sum(r[4]for r in hist)==26 and sum(r[5]for r in hist)==51
    print('historical 33 + 11, independent division',len(accepted),'coordinates per own arm',len(hist),'pairs retained',len(allraw))
def matrices(stage,detail):
    labels=[]
    for mode in ('pilot','formal','repeat'):
        rows=read(stage/(mode+'_census.csv'))
        for run in dict.fromkeys(r['run']for r in rows):
            items=[r for r in rows if r['run']==run]
            h=list(items[0])[3:];d={k:sum(int(r[k])for r in items)for k in h}
            assert d['invalid_id']==d['invalid_material']==d['invalid_high']==0
            assert d['written']==d['observed_only']+d['exact']+d['different']
            assert d['written']+d['cpu_only']+d['neither']==len(items)*H*W
            labels.append((run,len(items),*d.values()))
    table('census.csv','run views '+' '.join(h),labels)
    # Shape, integrity, full discrepancy coverage, no silent truncation.
    checks=[];baseline={}
    for label in ('pilot','formal','repeat'):
        reps=read(stage/(label+'_equivalent.csv'))
        assert all(r['key_depth_representative']=='0'for r in reps)
        for r in read(stage/(label+'_diff_index.csv')):
            run=r['run'];s,t=nums(r,'serial rep')
            payload=zlib.decompress((stage/r['file']).read_bytes())
            assert hashlib.sha256(payload).hexdigest()==r['uncompressed_sha256']
            records=np.frombuffer(payload,'<u4').reshape(-1,7)
            assert len(records)==int(r['records'])
            observed=np.memmap(data(run,s,t,'a'),'<u4','r',shape=(H,W,4))[:,:,0]
            model=np.frombuffer(zlib.decompress((stage/f'whole-{s}.z').read_bytes()),'<u4').reshape(-1,4)
            z=np.memmap(data(run,s,t,'mainZ'),'<u4','r',shape=(H*W,))
            x=observed.reshape(-1)
            normalized=x&0x7fffffff
            i=np.flatnonzero((normalized!=model[:,0])|(normalized!=model[:,2]))
            assert np.array_equal(records[:,0],i)and np.array_equal(records[:,1],x[i])
            assert np.array_equal(records[:,2:6],model[i])and np.array_equal(records[:,6],z[i])
            digest0=hashlib.sha256(normalized.tobytes()).hexdigest()
            assert baseline.setdefault(s,digest0)==digest0
            checks.append((run,s,len(i),digest0))
    table('diff_verified.csv','run serial records normalized_ax_sha',checks)
    assert len(checks)==63
    print('complete discrepancy index',len(checks),'planes',sum(k[2]for k in checks),'records')
    assert len(read('variants.csv'))==79 and all(set(list(row.values())[4:])=={'1'}for row in read('variants.csv'))
    assert len(read('actual.csv'))==313
    assert len(read(detail/'quad_words.csv'))==148 and len(read(detail/'quad_cells.csv'))==71
    assert all(r['same_f32']=='1'for r in read(detail/'conditional.csv'))
    assert all(int(r['unique_keys'])>1 for r in read(detail/'align_trace.csv'))
    assert len(read(detail/'align_trace.csv'))==18
    assert len(read(detail/'opacity_summary.csv'))==142
    print('shape, repeat and own-arm checks passed')
def go(source,detail):
    guard();watch()
    root=A/source;data0=A/detail
    compact(root,data0);matrices(root,data0)
    store('proof.sha256')
if __name__=='__main__':go(*sys.argv[1:])
