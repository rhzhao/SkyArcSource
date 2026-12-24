"""CPU-only reconstruction of the confounding relation. No Metal calls."""
from common import *
import math
def page():
    packed=L/'graphics/assets/atlas152/04.z'
    assert sha(packed.read_bytes())=='e646221ff2cb3c0fc541119a8e9abba20f51ab53e25bc3f6cb925fa5ba84ff9a'
    raw=zlib.decompress(packed.read_bytes());assert raw[:8]==b'KOVIK005'
    n=struct.unpack_from('<I',raw,8)[0];o=20;page=5;v0=0;bins=defaultdict(bytearray)
    for face in range(n):
        if v0>=1000000:v0=0;page+=1
        if page>7:break
        sz,detail,k=raw[o:o+3];assert sz in (3,4) and detail<=3
        if page==7:
            x,_,z=struct.unpack_from('<3f',raw,o+6)
            f32=lambda v:struct.unpack('<f',struct.pack('<f',v))[0]
            key=(detail,math.floor(f32(x/448.)),math.floor(f32(z/448.)))
            bins[key]+=struct.pack('<III',v0,v0+1,v0+2)
            if sz==4:bins[key]+=struct.pack('<III',v0,v0+2,v0+3)
        v0+=sz;o+=6+sz*12+12*int(24<=k<=27)
    ordered=[bins[k] for k in sorted(bins)]
    assert len(ordered)==15
    spans=[];start=0
    for z in ordered:
        end=start+len(z)//4;spans.append((start,end));start=end
    assert spans==[(int(r['first']),int(r['end'])) for r in rows(R/'cut_tiles.csv')]
    ib=b''.join(ordered);assert len(ib)==N and zlib.crc32(ib)==IV
    return ib,spans
def run():
    ps=[*check_inputs(),J/'study.py',J/'common.py',L/'graphics/assets/atlas152/04.z',R/'cut_tiles.csv',R/'cut_context.csv',R/'cut_points.csv',R/'D3CUT.csv']
    ib,spans=page();rot=ib[OFFSET:]+ib[:OFFSET]
    parts=[('full',ib),('prefix',ib[:OFFSET]),('suffix',ib[OFFSET:]),('rotated',rot)]
    part=[]
    for n,b in parts:
        assert len(b)%12==0
        part.append([n,len(b),len(b)//12,zlib.crc32(b),sha(b),*struct.unpack_from('<III',b),*struct.unpack_from('<III',b,len(b)-12)])
    table('bytes.csv','section,nbytes,triangles,crc32,sha256,first_a,first_b,first_c,last_a,last_b,last_c',part)
    assert rot[:BODY]==ib[OFFSET:] and rot[BODY:]==ib[:OFFSET]
    assert ib[:BODY]!=ib[OFFSET:] and rot[OFFSET:]!=ib[OFFSET:]
    for i in range(0,BODY,12):
        assert (OFFSET+i)%12==0 and rot[i:i+12]==ib[OFFSET+i:OFFSET+i+12]
    a=cmds(M/'d3cut01-f1/draws.csv');b=cmds(M/'d3cut01-split/draws.csv');c=cmds(M/'r2b-tile/draws.csv')
    assert a==cmds(M/'d3cut01-f2/draws.csv') and (len(a),len(b),len(c))==(21,22,92)
    assert a[7]==(7,0,END) and b==a[:7]+[(7,0,FIRST),(7,FIRST,END)]+a[8:]
    assert all(sum(v-u for p,u,v in z)//3==2020203 for z in (a,b,c))
    for q in ['d3cut01-f1','d3cut01-split','d3cut01-f2','r2b-tile']:
        ps.append(M/q/'draws.csv')
    links=[]
    for name,src,dst in [('F-C',a,b),('F-T',a,c),('C-T',b,c)]:
        k=0;total=changed=0
        for i,(p,start,end) in enumerate(src):
            at=start
            while at<end:
                q,u,v=dst[k]
                assert p==q and at==u<v<=end and v%3==u%3==start%3==0
                dp=(start-u)//3;db=(u-start)*4
                assert dp*12+db==0 and (dp==0)==(db==0)
                assert all((w//3-(w-start)//3)*12==4*start and (w//3-(w-u)//3)*12==4*u for w in (u,v-3))
                links.append((name,p,i,k,u,v,(v-u)//3,dp,db,12*dp+db))
                total+=(v-u)//3;changed+=int(dp!=0)*(v-u)//3
                at=v;k+=1
        assert total==2020203 and k==len(dst)
        print(name,'triangles',total,'co-changed',changed,'independent variation 0')
    table('pairs.csv','pair,page,from_draw,to_draw,first,end,ntri,delta_local,delta_offset,delta_effective',links)
    z=rows(R/'cut_context.csv')
    selected=[r for r in z if r['class_']!='tile_only']
    by=Counter()
    details=[]
    for r in selected:
        assert int(r['page'])==7
        off=lambda k:4*int(r['first'])-12*int(r[k+'_local'])
        x,y=int(r['x']),int(r['y'])
        dl=int(r['C_local'])-int(r['F_local']);db=off('C')-off('F')
        assert 12*dl+db==0 and off('F')==0 and off('C') in (0,OFFSET)
        assert off('C')==4*b[int(r['Cdraw'])][1] and off('T')==4*c[int(r['Tdraw'])][1]
        by[r['region'],int(dl!=0),int(db!=0),int(off('T')==off('C'))]+=1
        details.append([x,y,r['region'],r['first'],r['F_local'],r['C_local'],r['T_local'],off('F'),off('C'),off('T'),dl,db,dl*12+db])
    assert len(selected)==614 and by=={('head',0,0,0):3,('focus',1,1,1):516,('tail',1,1,0):95},by
    table('centers.csv','x,y,region,first,F_local,C_local,T_local,F_offset,C_offset,T_offset,delta_local_FC,delta_offset_FC,delta_effective_FC',details)
    # For a fixed rear triangle compare F->C and S->Z. The latter's changed buffer-relative address is intentional.
    matrix=[['F_to_C',-FIRST//3,OFFSET,0],['O_to_S',0,0,0],['S_to_Z',0,-OFFSET,-OFFSET]]
    assert (-FIRST//3)*(-OFFSET)==191926825068
    table('design.csv','contrast,delta_local,delta_arg_B,delta_buffer_relative_B',matrix)
    print('C support',dict(by),'det',FIRST//3*OFFSET)
    print((J/'bytes.csv').read_text())
    listed(ps,'study_inputs.sha256')
if __name__=='__main__':run()
