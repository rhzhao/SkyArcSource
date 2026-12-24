"""Offline 231/D3 R2. Historical parent expansion and independent 221 comparison.
Run with python3 -B expect.py. Writes in this directory only, compares prior files."""
import ast, csv, hashlib, io, json, os
from collections import defaultdict, Counter
from pathlib import Path
J = Path(__file__).resolve().parent
D = J.parents[2]
GPU = D.parents[1]
O = GPU / '228/F406'
B = O / 'work/f230/graphics'
A = B / 'src/apple'
OLD = O / 'jobs/D1'
T = GPU / '219/R02'
E = D / 'jobs/E1/v7'
H = Path('/Volumes/SkyArcStorage/SideChat/2026-12-21-GPU230/capture-manifest-spec.csv')
os.environ.update(TMPDIR=str(J), PYTHONDONTWRITEBYTECODE='1')
if not __debug__: raise SystemExit('Assertions must be enabled')
assert D == Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07')
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def pin(path, expected):
    assert digest(path) == expected, path
def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f))
def save(name, data):
    path = J / name
    if path.exists():
        assert path.read_bytes() == data.encode(), name+' differs from frozen result'
    else:
        with path.open('x') as h: h.write(data)
def table(name, header, data):
    buf=io.StringIO()
    w=csv.writer(buf,lineterminator='\n')
    w.writerow(header.split(','))
    w.writerows(data)
    save(name,buf.getvalue())
def sha_seq(seq):
    return hashlib.sha256(json.dumps(seq,separators=(',',':')).encode()).hexdigest()
def compact(seq):
    merged=[]
    for p,a,b in seq:
        assert 1<=p<=22 and a<b and a%3==b%3==0
        if merged:
            q,l,h=merged[-1]
            assert p>q or (p==q and a>=h)
            if p==q and a==h:
                merged[-1]=(p,l,b)
                continue
        merged.append((p,a,b))
    return merged
def phase_manifest():
    pin(H,'b586e2a10d807ae432164d82be0b65f918faf059355782e753c9a762aafcf445')
    pin(E/'guard232.rs','f0513a5bf35f5ac68463336ab16738f7dcfed25128388191face94089779d1db')
    guard=(E/'guard232.rs').read_text()
    assert 'matches!(i, 228..=287 | 459..=518)' in guard and 'Self::Two60 => 123' in guard
    fixed=[211,325,490,565,610]
    m=rows(H)
    serials=[int(x['serial']) for x in m]
    assert serials==sorted({*fixed,*range(289,349),*range(520,580)}) and len(m)==123
    assert [int(x['serial']) for x in m if x['fixed_image']]==fixed
    assert sum(bool(x['motion_image']) for x in m)==120
    for x in m:
        s=int(x['serial'])
        assert int(x['formal_index'])+61==s
        assert x['fixed_image']==(f'Nora-{fixed.index(s)+1:02}.png' if s in fixed else '')
        assert x['motion_image']==(f'Motion/frame-{s-61:04}.png' if 289<=s<=348 or 520<=s<=579 else '')
    return m
def vs_digest(intervals, base, widths):
    # Reconstruct the V1 CPU record (v219.rs 563-568, 624-634). No image evidence.
    hh=0
    by_page=defaultdict(list)
    by_page[0]=base
    for p,a,b in intervals:by_page[p].append((a,b))
    for p in range(23):
        seq=by_page[p]
        for x in (p,widths[p],len(seq),*(x for pair in seq for x in pair)):
            hh=((hh ^ x)*0x100000001b3)&0xffffffffffffffff
    return f'{hh:016x}'
def history():
    ev=T/'images/b221'
    meta=json.loads((ev/'evV1/verify.json').read_text())
    assert meta['build']==221 and meta['source']=='0bd916d503e48ef5eb2ad9d4164f5606e6b528a26c8319cd251f1edb428a5ca2'
    p=T/'packages/dev221c/proof'
    assert json.loads((p/'valid.json').read_text())['source']==meta['source']
    code=p/'src/graphics/src/apple'
    sc=(code/'scene.rs').read_text()
    assert all(k in sc for k in ('Arm::VS => Some(CityMode::Split)', 'let cull = mode == CityMode::Cull;', 'edges219 = cull && plan219.is_some();', 'if edges219 {'))
    assert 'Self::A | Self::VS | Self::VO | Self::V => None' in (code/'lab218.rs').read_text()
    assert 'if merged != expected.as_slice()' in (code/'v219.rs').read_text()
    for name,n in [('vsFixed',28), ('VS01',10)]:
        f=ev/(name+'.csv')
        pin(f,meta['evidence'][name])
        data=[x for x in rows(f) if x['arm']=='VS']
        assert len(data)==n and all(int(x['beyond'])==0 for x in data)
        if name=='vsFixed':
            assert all(x['sha256']==x['base_sha'] and int(x['changed'])==0 for x in data)
    day=T/'frames/b221/images/VS01/02-VS-d0q1'
    pin(day/'complete.json',meta['evidence']['VS01/02-VS-d0q1'])
    origin=json.loads((day/'complete.json').read_text())
    raw=day/'data/v1.frames.csv'
    pin(raw,origin['hashes']['data/v1.frames.csv'])
    rec=rows(raw)
    assert len(rec)==690 and all(x['arm']=='VS' and x['valid']=='1' and int(x['serial'])==i and x['a_hash']==x['merged_hash'] and int(x['candidates'])==0 for i,x in enumerate(rec,1))
    path=E/'samples/alpha/base_cpu.jsonl'
    pin(path,'278dcc10a177f465dd30a403fccfe946a22323a1b6cace6ea1015236a45d9c22')
    base=list(map(json.loads,path.read_text().splitlines()))
    assert len(base)==691 and base[0]==[140194460,3664489262,51513336,2818784430]
    return rec,base
def expected():
    m=phase_manifest()
    pin(OLD/'parent.csv','487df615ffb8325f0319de6c548534b0c6e0a158b0641925ab12da3eba0d580b')
    pin(OLD/'tiles.csv','105a13d8c6d7cd3d569ebbb281abba852d717ec7de36eaac543f31fc01fba894')
    pin(OLD/'pages.csv','5fe20ae70513a7d65f61edda38daf13e2beadb222c71adef9246b66a577cb473')
    pin(E/'parent232.inc','cb0a80d7188d810b07f5a55377395d6609edf3a81d513231c8ed3ed52d98577f')
    parent_pins=ast.literal_eval((E/'parent232.inc').read_text().split('PARENTS232 = ')[1].strip())
    assert sorted(parent_pins)==[int(x['formal_index']) for x in m]
    groups=defaultdict(list)
    for x in rows(OLD/'parent.csv'):
        groups[int(x['serial'])].append(tuple(int(x[k]) for k in ('page','first_index','end_index')))
    widths={0:4};limits={};count={}
    for row in rows(OLD/'pages.csv'):
        if row['mode']!='Mono':continue
        p=int(row['page'])
        assert p not in widths
        widths[p]=int(row['width'])
        limits[p]=int(row['triangles'])*3
        count[p]=int(row['tiles'])
        assert widths[p]==(2 if int(row['vertices'])<=65536 else 4)
    assert len(widths)==23 and [p for p,w in widths.items() if w==2]==[3]
    tilemap={}; at=defaultdict(int); ids=Counter()
    for x in rows(OLD/'tiles.csv'):
        p,i,l,h=[int(x[k]) for k in ('page','tile','first_index','end_index')]
        assert 1<=p<=22 and i==ids[p] and at[p]==l<h<=limits[p] and l%3==h%3==0
        tilemap[p,l]=(i,h)
        at[p]=h
        ids[p]+=1
    assert at==limits and ids==count and len(tilemap)==455
    assert groups[0]==[(p,0,limits[p]) for p in range(1,23)]
    legacy,base=history()
    full_rows=[];tile_rows=[];summary=[];per_page=[];history_rows=[];odd=[];base_rows=[]
    for position in m:
        s=int(position['serial'])
        raw=groups[s]
        assert raw and compact(raw)==raw
        assert sha_seq(raw)==parent_pins[s-61]
        tile=[]
        ordinal=0
        for order,(p,lo,hi) in enumerate(raw):
            last=lo
            width=widths[p]
            first=tilemap[p,lo][0]
            while last<hi:
                i,end=tilemap[p,last]
                assert end<=hi
                tile.append((p,last,end))
                tile_rows.append([s,p,last,end,width,last*width,end-last,(end-last)//3,ordinal,order,i,i])
                ordinal+=1
                last=end
            assert last==hi
            full_rows.append([s,p,lo,hi,width,lo*width,hi-lo,(hi-lo)//3,order,order,first,i])
        assert compact(tile)==raw
        full_starts={(p,l) for p,l,_ in raw}
        f_non4=t_non4=0
        for p,l,h in tile:
            if l*widths[p]%4:
                assert widths[p]==2 and (l*2)%2==0 and p==3 and l in (44313,48639)
                tag='in_F' if (p,l) in full_starts else 'new'
                f_non4+=int(tag=='in_F'); t_non4+=1
                odd.append((s,p,l,h,l*2,tag))
        tris=sum(b-a for p,a,b in raw)//3
        assert tris==sum(b-a for p,a,b in tile)//3
        summary.append([s,s-61,position['nominal_seconds'],position['fixed_image'],position['motion_image'],len(raw),len(tile),len(tile)-len(raw),tris,f_non4,t_non4,t_non4-f_non4,sha_seq(raw),sha_seq(tile)])
        for p in range(1,23):
            a=[ix for ix in raw if ix[0]==p]
            b=[ix for ix in tile if ix[0]==p]
            per_page.append([s,p,widths[p],len(a),len(b),len(b)-len(a),sum((hi-lo)//3 for _,lo,hi in a),sha_seq(a),sha_seq(b)])
        old=legacy[s-1]
        baseline=base[s][0]
        expected_hash=vs_digest(raw,baseline,widths)
        new_hash=vs_digest(tile,baseline,widths)
        assert int(old['tris'])==tris
        matched=expected_hash==old['a_hash'] and len(raw)+len(baseline)==int(old['draws'])
        history_rows.append([s,int(old['draws']),len(baseline),len(raw),len(tile),int(old['batches']),old['a_hash'],expected_hash,new_hash,int(matched)])
        for i,(lo,hi) in enumerate(baseline):
            base_rows.append([s,0,lo,hi,4,4*lo,i])
    header='serial,page,first_index,end_index,index_bytes,byte_offset,index_count,triangles,draw0,f_draw0,tile_first0,tile_last0'
    table('expected_f.csv',header,full_rows)
    table('expected_tile.csv',header,tile_rows)
    table('counts.csv','serial,formal_index,seconds,fixed,motion,f_draws,tile_draws,added,triangles,f_non4,tile_non4,added_non4,f_sha256,tile_sha256',summary)
    table('pages.csv','serial,page,index_bytes,f_draws,tile_draws,added,triangles,f_sha256,tile_sha256',per_page)
    table('uint16_non4.csv','serial,page,first_index,end_index,byte_offset,status',odd)
    table('vs221.csv','serial,vs_total_draws,e1_ios_base_draws,f_facade_draws,tile_facade_draws,vs_logical_batches,vs_record_hash,base_plus_f_hash,base_plus_tile_hash,vs_matches_f',history_rows)
    table('ios_base_for_vs_only.csv','serial,page,first_index,end_index,index_bytes,byte_offset,draw0',base_rows)
    print('123 positions:',len(full_rows),'F draws,',len(tile_rows),'tile draws,',sum(x[8] for x in summary),'triangles per arm')
    print('Non4 UInt16:',Counter((x[2],x[5]) for x in odd))
    print('VS221 folded matches:',sum(x[-1] for x in history_rows),'of 123')
    for row in summary:
        if row[3]:print('fixed',row[:12])
    return summary
if __name__=='__main__':expected()
