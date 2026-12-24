"""Portable CPU reader. Only the Python standard library and the exported local tables are used."""
from pathlib import Path
from collections import Counter
import argparse, csv, gzip, hashlib, json, struct
R=Path(__file__).resolve().parent

def lines(name):
    op=gzip.open if name.endswith('.gz') else open
    with op(R/name,'rt',encoding='ascii',newline='') as f:
        yield from csv.DictReader(f)

def sha(b):return hashlib.sha256(b).hexdigest()
def key(p,first):
    assert 1<=p<=22 and 0<=first and first%3==0
    return f'{(p<<24)|(first//3+1):08x}'
def read_vertices():
    raw=(R/'vertices.bin').read_bytes()
    assert len(raw)==87967*32
    records=list(struct.iter_unpack('<II24s',raw))
    lookup={(p,v):j for j,(p,v,_) in enumerate(records)}
    assert len(lookup)==len(records) and list(lookup)==sorted(lookup)
    return records,lookup

def get_face(p,first):
    k=key(p,first)
    row=next((r for r in lines('faces.csv.gz') if r['key_hex']==k),None)
    if row is None:
        other=next((r for r in lines('sources.csv.gz') if r['key_hex']==k),None)
        return {'key_hex':k,'selected':False,'other_contributing_source':other}
    records,lookup=read_vertices()
    selected=[records[lookup[(p,int(row['i'+str(i)]))]][2] for i in range(3)]
    assert sha(b''.join(selected))==row['sha256_3x24']
    return {'selected':True,'identity':row,'raw_24B_hex':[r.hex() for r in selected]}
def get_pixel(x,y):
    assert 704<=x<832 and 640<=y<736
    find=lambda n:(r for r in lines(n) if int(r['x'])==x and int(r['y'])==y)
    pixel=next(find('pixels.csv.gz'))
    stack=list(find('stack.csv.gz'))
    keys={r['key_hex'] for r in stack}
    sources={r['key_hex']:r for r in lines('sources.csv.gz') if r['key_hex'] in keys}
    return {'pixel':pixel,'unsnapped_stack':[{**r,**sources[r['key_hex']]} for r in stack]}

def verify():
    if not __debug__:raise ValueError('Run without -O')
    for name in ('proof','coverage','payload','exception'):
        manifest=json.loads((R/(name+'.json')).read_text())
        for artifact,m in manifest['outputs'].items():
            assert Path(artifact).name==artifact
            data=(R/artifact).read_bytes()
            assert len(data)==m['bytes'] and sha(data)==m['sha256'],artifact
    proof=json.loads((R/'proof.json').read_text())['data']
    records,lookup=read_vertices()
    assert sha(b''.join(r[2] for r in records))==proof['selected_vertices_sha256']
    commands=list(lines('draws.csv'))
    logs=list(lines('draw_indices.csv'))
    assert len(commands)==len(logs)==36
    for j,(r,t) in enumerate(zip(commands,logs)):
        assert all(r[k]==t[k] for k in ('page','first_index','end_index','index_bytes','draw0','triangles','layer'))
        assert int(r['draw0'])==j
        assert int(r['index_bytes'])==(2 if int(r['page_vertex_count'])<=65536 else 4)
        assert int(r['byte_offset'])==int(r['first_index'])*int(r['index_bytes'])==int(t['first_byte'])
        assert int(r['end_index'])-int(r['first_index'])==int(r['index_count'])==3*int(r['triangles'])
    data=(R/'faces.bin').read_bytes()
    assert len(data)==43871*32
    seen=set()
    per_draw=Counter()
    per_packed=[hashlib.sha256() for _ in commands]
    per_indices=[hashlib.sha256() for _ in commands]
    all_packed=hashlib.sha256()
    all_indices=hashlib.sha256()
    same_bytes=[]
    for i,r in enumerate(lines('faces.csv.gz')):
        p,f,a,b,c,j,t,tag=struct.unpack_from('<8I',data,i*32)
        assert i+1==int(r['tid1'])
        attributes=('page','first_index','i0','i1','i2','draw0','primitive_id','tag')
        assert (p,f,a,b,c,j,t,tag)==tuple(int(r[k]) for k in attributes)
        assert p==int(commands[j]['page'])
        start=int(commands[j]['first_index'])
        end=int(commands[j]['end_index'])
        assert int(r['draw_first_index'])==start and int(r['draw_end_index'])==end
        assert f==start+3*t and f+3<=end
        assert f==int(r['face_first_index'])+int(r['half0'])*3
        assert (a,b,c)==((a,a+2,a+3) if int(r['half0']) else (a,a+1,a+2))
        assert int(r['index_bytes'])==int(commands[j]['index_bytes'])==4
        assert int(r['first_byte'])==4*f and int(r['draw_first_byte'])==4*start
        k=key(p,f)
        assert r['key_hex']==k and k not in seen
        seen.add(k)
        packed=[]
        for v,n in enumerate((a,b,c)):
            slot=lookup[(p,n)]
            assert slot==int(r['compact'+str(v)])
            payload=records[slot][2]
            assert struct.unpack_from('<4b',payload,12)==(0,0,0,tag)
            packed.append(payload)
        if packed[1]==packed[2]:same_bytes.append([p,f,b,c])
        block=b''.join(packed)
        assert sha(block)==r['sha256_3x24']
        index=struct.pack('<3I',a,b,c)
        per_packed[j].update(block);per_indices[j].update(index)
        all_packed.update(block);all_indices.update(index)
        per_draw[j]+=1
    assert len(seen)==43871 and len(per_draw)==7
    assert all_packed.hexdigest()==proof['selected_fetch_3x24_sha256']
    assert all_indices.hexdigest()==proof['selected_indices_sha256']
    for j,r in enumerate(commands):
        assert per_draw[j]==int(r['selected_triangles'])
        if per_draw[j]:
            assert per_packed[j].hexdigest()==r['selected_fetch_3x24_sha256']
            assert per_indices[j].hexdigest()==r['selected_indices_sha256']
    assert same_bytes==[[16,352236,131091,131092]]
    sources={r['key_hex']:r for r in lines('sources.csv.gz')}
    for k,r in sources.items():
        assert key(int(r['page']),int(r['first_index']))==k
        assert int(r['selected'])==(k in seen)
        cmd=commands[int(r['draw0'])]
        assert r['page']==cmd['page'] and int(cmd['first_index'])<=int(r['first_index'])<int(cmd['end_index'])
    pixels=list(lines('pixels.csv.gz'))
    assert len(pixels)==128*96
    hits=[0]*len(pixels);prev_z=[0xffffffff]*len(pixels)
    first=['00000000']*len(pixels)
    kept=['00000000']*len(pixels)
    total=Counter()
    for r in lines('stack.csv.gz'):
        x,y=int(r['x']),int(r['y'])
        j=(y-640)*128+x-704
        assert 0<=j<len(pixels) and pixels[j]['x']==r['x'] and pixels[j]['y']==r['y']
        k=r['key_hex']
        assert r['selected']==sources[k]['selected']
        z=int(r['depth_hex'],16)
        assert z<=prev_z[j] and int(r['rank0'])==hits[j]
        if not hits[j]:first[j]=k
        if kept[j]=='00000000' and k in seen:kept[j]=k
        prev_z[j]=z
        hits[j]+=1
        total[k]+=1
    assert sum(hits)==71799
    assert all(total[k]==int(r['hits']) for k,r in sources.items())
    classes=Counter()
    same_draw=0
    for j,r in enumerate(pixels):
        assert int(r['hits'])==hits[j] and r['all_key_hex']==first[j] and r['selected_key_hex']==kept[j]
        for prefix in ('','snap_'):
            a,b=r[prefix+'all_key_hex'],r[prefix+'selected_key_hex']
            status=0 if a==b else 1 if b=='00000000' else 2 if a[:2]==b[:2] else 3
            assert status==int(r[prefix+'status'])==int(r['status'])
        classes[status]+=1
        if status==2:same_draw+=int(sources[first[j]]['draw0']==sources[kept[j]]['draw0'])
    assert classes=={0:8897,1:2507,2:714,3:170} and same_draw==650
    return {'draws':len(commands),'selected_draws':len(per_draw),'triangles':len(seen),'unique_vertices':len(records),
            'identical_24B_pairs_different_indices':same_bytes,'pixel_status':dict(classes),'same_draw_wrong_foreground':same_draw,'coverage_rows':sum(hits)}

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='task',required=True)
    sub.add_parser('check')
    f=sub.add_parser('face')
    f.add_argument('page',type=int)
    f.add_argument('first',type=int)
    p=sub.add_parser('pixel')
    p.add_argument('x',type=int)
    p.add_argument('y',type=int)
    a=parser.parse_args()
    result=verify() if a.task=='check' else get_face(a.page,a.first) if a.task=='face' else get_pixel(a.x,a.y)
    print(json.dumps(result,indent=2))
