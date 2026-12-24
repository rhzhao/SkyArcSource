"""Read-only scalar replay for the frozen 01 evidence. Python stdlib only.

The source table, all 17 raw files and the MSL are checked before using a pixel.
No code is shared with the Rust counters, first-round rasterizer, or NumPy audit.
"""
import csv
import gzip
import hashlib
import json
from collections import Counter,defaultdict
from pathlib import Path
import struct

HERE=Path(__file__).resolve().parent
RESULT=HERE.parents[2]/'maclab/x1r2-01'
W,H=128,96
FA=struct.Struct('<4I')
def sha(b): return hashlib.sha256(b).hexdigest()
def fl(bits): return struct.unpack('<f',struct.pack('<I',bits))[0]
def bits(x): return struct.unpack('<I',struct.pack('<f',x))[0]
def round32(x): return fl(bits(x))
def hexword(value): return f'{value:08x}'
def h4(seq): return list(map(hexword,seq))
def signed(value): return value if value<2**31 else value-2**32

def read_inputs():
    blob=(HERE/'source.bin').read_bytes()
    assert sha(blob)=='4aa49b24335d55346c427129b9fc1f403388426d75973678bfe8bb13c63d7c4e'
    assert sha((HERE/'probe.metal').read_bytes())=='e8706718da9f9d88ebe3160656dea1c59a2ceb3266c44d6f8a19fed38b6428ae'
    src=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F/daylight.metal')
    shader=src.read_bytes()
    assert sha(shader)=='d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'
    assert b's_22.paint.w == 33.0' in shader and b'k_2 == 40.0' in shader and b'k_2 == 43.0' in shader
    assert struct.unpack_from('<8s6I',blob)==(b'X1R2-325',87967,43871,7,128,96,24)
    points={}
    for i in range(87967):
        xyz=struct.unpack_from('<3f',blob,240+24*i)
        nx,ny,nz,tag,u,v,w=struct.unpack_from('<4bIhh',blob,240+24*i+12)
        assert (nx,ny,nz)==(0,0,0) and tag in (0,33,40,43,44)
        points[i]=(xyz,(u,bits(v/1024.),bits(w/1024.),bits(tag)))
    table={}
    with gzip.open(HERE.parent/'evidence/source-surfaces.csv.gz','rt') as fp:
        for j,r in enumerate(csv.DictReader(fp)):
            key=struct.unpack_from('<I',blob,2637900+4*j)[0]
            assert key>>24==int(r['page']) and ((key&0xffffff)-1)*3==int(r['first'])
            iv=struct.unpack_from('<III',blob,2111448+12*j)
            a,b,c=[points[i][1] for i in iv]
            assert a==b==c and fl(a[3])==int(r['tag'])
            assert key not in table
            table[key]=(a,iv,[int(r[f'v{i}']) for i in range(3)],int(r['face']))
    assert len(table)==43871
    manifest=json.loads((HERE/'mac01.json').read_text())['raw_sha256']
    assert len(manifest)==17
    raw={}
    for name,pin in manifest.items():
        data=(RESULT/name).read_bytes()
        arm,kind,_=name.split('.')
        assert sha(data)==pin and len(data)==W*H*(4 if kind=='depth' else 16)
        raw[arm,kind]=data
    for t in ('record','detail','depth'):
        assert raw['direct0',t]==raw['direct1',t]
        assert raw['bc2',t]==raw['bc3',t]
    assert raw['retain','record']==raw['record16','record']
    assert raw['retain','detail']==raw['direct0','detail']
    assert len({buf for (_,kind),buf in raw.items() if kind=='depth'})==1
    camera=struct.unpack_from('<24f',blob,32)
    clip_w={}
    for i,(xyz,_) in points.items():
        p=[round32(round32(k-camera[j])-camera[4+j]) for j,k in enumerate(xyz)]
        dot=[round32(camera[16+j]*p[j]) for j in range(3)]
        clip_w[i]=round32(round32(dot[0]+dot[1])+dot[2])
    return table,points,raw,clip_w

def branch(w):
    if w==0.: return 0
    if w==33.: return 33
    if w in (40.,43.,44.): return int(w)
    if 38.<=w<=45.: return 100
    if round(w)==33: return -1
    raise ValueError(w)

def main():
    table,points,raw,clip_w=read_inputs()
    def read(name,kind,i):
        if kind=='depth': return struct.unpack_from('<I',raw[name,kind],4*i)[0]
        return FA.unpack_from(raw[name,kind],16*i)
    count=Counter()
    per_tag=defaultdict(Counter)
    effects=Counter()
    page=defaultdict(Counter)
    surfaces=defaultdict(set)
    raw_ulp=Counter()
    rgb_ulp=Counter()
    z_ulp=Counter()
    selected={}
    controls=Counter()
    pixels=[]
    for i in range(W*H):
        direct=read('direct0','record',i);dd=read('direct0','detail',i)
        result=read('bc3','record',i);rd=read('bc3','detail',i)
        depth=read('direct0','depth',i)
        record=read('record16','record',i)
        key=direct[0]
        assert key==result[0]==record[0]
        if not key:
            assert not (any(direct) or any(dd) or any(result) or any(rd) or depth or any(record))
            count['empty']+=1
            pixels.append((0,0))
            continue
        count['covered']+=1
        c,iv,orig,face=table[key]
        assert direct[1:]+dd[:1]==c
        assert dd[3]==depth and 0.<fl(depth)<=1.
        for a in (dd,rd):
            assert round(fl(a[0]))==a[1] and signed(a[2])==branch(fl(a[0]))
        assert rd[1]==dd[1]
        tag=dd[1]
        assert tag==signed(dd[2])
        mismatch=[a-b for a,b in zip(result[1:],direct[1:])]
        dw=rd[0]-dd[0]
        dz=rd[3]-depth
        assert bool(dw)==(rd[2]!=dd[2])
        flags=(bool(dw),any(mismatch),bool(dz))
        effects[''.join('1' if v else '0' for v in flags)]+=1
        surfaces[key].add(signed(rd[2]))
        pixels.append((key,signed(rd[2])))
        mask=dict(covered=1,raw_and_branch=bool(dw),rgb=any(mismatch),z_estimate=bool(dz),
                  any_paint=bool(dw) or any(mismatch),
                  only_raw_and_branch=bool(dw) and not any(mismatch) and not dz,
                  raw_and_branch_same_rgb=bool(dw) and not any(mismatch))
        for k,v in mask.items():
            if k!='covered': count[k]+=v
            per_tag[tag][k]+=v
            page[key>>24][k]+=v
        raw_ulp[dw]+=1
        z_ulp[dz]+=1
        for k,v in zip(('r','g','b'),mismatch):
            rgb_ulp[v]+=1
            count[k+'_changed']+=bool(v)
        b0,b1,b2=map(fl,record[1:])
        left=bits(round32(1.-b0)-b1)
        right=bits(1.-round32(b0+b1))
        count['bc_z_diff_left_cpu']+=left!=record[3]
        count['bc_z_diff_right_cpu']+=right!=record[3]
        controls['changed_even_when_left_and_right_match_record']+=bool(dw) and left==right==record[3]
        # CPU sensitivity check with recorded weights, approximate clip.w and
        # explicitly rounded scalar arithmetic. Do not infer GPU instructions.
        def quotient(third):
            q=[round32(w/clip_w[idx]) for w,idx in zip((b0,b1,third),iv)]
            a,b,c=[round32(w*tag) for w in q]
            return bits(round32(round32(a+b)+c)/round32(round32(q[0]+q[1])+q[2]))
        cpu3=quotient(b2);cpu2=quotient(fl(left))
        controls['cpu3_raw_not_direct']+=cpu3!=dd[0]
        controls['cpu2_raw_not_direct']+=cpu2!=dd[0]
        controls['cpu2_raw_not_cpu3']+=cpu2!=cpu3
        controls['cpu3_and_mac3_same_changed_raw']+=bool(dw) and cpu3==rd[0]
        if dw:
            # Prefer a witness where only the non-rounded material path differs.
            priority=(any(mismatch),bool(dz),abs(dw),i)
            if tag not in selected or priority<selected[tag][0]:
                sample=dict(x=i%W+704,y=i//W+640,source_key=hexword(key),page=key>>24,
                    first_index=((key&0xffffff)-1)*3,face=face,original_vertex_ids=orig,
                    compact_vertex_ids=iv,world_xyz=[points[v][0] for v in iv],
                    three_equal_vertex_paint_bits=h4(c),d32_bits=hexword(depth),
                    barycentric_bits=h4(record[1:]),barycentric=[b0,b1,b2],
                    left_third_bits=hexword(left),right_third_bits=hexword(right),
                    cpu3_diagnostic_raw=hexword(cpu3),cpu2_diagnostic_raw=hexword(cpu2),
                    rint=tag,direct_branch=signed(dd[2]),bc3_branch=signed(rd[2]),
                    direct_raw=fl(dd[0]),bc3_raw=fl(rd[0]),direct_paint_bits=h4(direct[1:]+dd[:1]),
                    bc3_paint_bits=h4(result[1:]+rd[:1]),z_estimate_bits=hexword(rd[3]),
                    no_other_diagnostic_difference=mask['only_raw_and_branch'])
                selected[tag]=(priority,sample)
    adjacent=Counter()
    for i,(key,value) in enumerate(pixels):
        if key==0: continue
        for label,step,inside in [('horizontal',1,i%W<W-1),('vertical',W,i//W<H-1)]:
            if inside and pixels[i+step][0]==key and pixels[i+step][1]!=value:
                adjacent[label]+=1
    # Two adjacent pixels at the same source, with no other diagnostic discrepancy.
    isolated=[]
    for x,y in ((806,650),(807,650)):
        i=(y-640)*W+(x-704)
        direct=read('direct0','record',i);dd=read('direct0','detail',i)
        candidate=read('bc3','record',i);cd=read('bc3','detail',i)
        assert direct==candidate and direct[0]==0x10019491
        assert dd[1]==cd[1]==40 and dd[2]==40 and cd[2]==(100 if x==806 else 40)
        assert dd[3]==cd[3]==read('direct0','depth',i)
        b0,b1,b2=map(fl,read('record16','record',i)[1:])
        assert bits(round32(1.-b0)-b1)==bits(1.-round32(b0+b1))==bits(b2)
        isolated.append(dict(x=x,y=y,page=16,first_index=310704,record_bits=h4(direct),
            bary_bits=h4(read('record16','record',i)[1:]),direct_raw=hexword(dd[0]),bc3_raw=hexword(cd[0]),
            direct_branch=dd[2],bc3_branch=cd[2],rint=dd[1],d32_bits=hexword(dd[3])))
    count['visible_source_triangles']=len(surfaces)
    count['split_branch_source_triangles']=sum(len(k)>1 for k in surfaces.values())
    count['source_triangles_with_any_branch_change']=sum(any(v!=int(fl(table[k][0][3])) for v in values) for k,values in surfaces.items())
    assert count['covered']==9781 and count['raw_and_branch']==1287
    assert count['only_raw_and_branch']==69 and count['any_paint']==7445
    assert (selected[40][1]['x'],selected[40][1]['y'])==(748,642)
    assert (selected[33][1]['x'],selected[33][1]['y'])==(800,644)
    print(json.dumps(dict(role='scalar_cpu_read_of_maclab_x1r2_01_only',counts=count,
        recorded_weight_controls=controls,isolated_neighbor_pair=isolated,
        effect_keys='bits 2,1,0 = raw/branch, any RGB, estimated z. D32 is always unchanged',
        effect_masks=effects,changed_branch_neighbors_same_triangle=adjacent,
        by_tag=per_tag,by_page=page,raw_ulp=raw_ulp,rgb_channel_ulp=rgb_ulp,z_estimate_ulp=z_ulp,
        minimal_witness_by_tag={tag:sample for tag,(_,sample) in selected.items()}),sort_keys=True,indent=2))
if __name__=='__main__': main()
