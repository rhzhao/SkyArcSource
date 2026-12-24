"""Four-triangle scalar counterexample. Standard library, no renderer or external data.
Inputs are only exception.json, camera.f32 and the archived local vertices.bin.
Use exact Fractions for perspective division, edges and depth interpolation.
"""
import hashlib, json, struct
from fractions import Fraction as Q
from pathlib import Path
R=Path(__file__).resolve().parent
if not __debug__:raise ValueError('Run without -O')
A,B,C,E='0f0676b3','0f01cb2f','0f0676af','12033d93'

def f32(x):
    # Round a normal finite number to nearest-even at the 24-bit significand.
    x=Q(x)
    if not x:return x
    y=abs(x)
    e=y.numerator.bit_length()-y.denominator.bit_length()
    if Q(2)**e>y:e-=1
    assert -126<=e<=127
    step=Q(2)**(e-23)
    return round(x/step)*step
def as_word(x):
    f=f32(x)
    return struct.unpack('<I',struct.pack('<f',float(f)))[0]
def area(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
def fetch():
    diag=json.loads((R/'exception.json').read_text())['data']
    camera=list(map(Q,struct.unpack('<22f',(R/'camera.f32').read_bytes())))
    vp=camera[6:]
    tri={}
    for key in (A,B,C,E):
        r=diag['originals'][key]
        triplet=list(map(bytes.fromhex,r['packed_24B_hex']))
        assert hashlib.sha256(b''.join(triplet)).hexdigest()==r['sha256_3x24']
        assert key==f"{(r['page']<<24)|(r['first']//3+1):08x}"
        assert r['first']==r['draw_first']+3*r['primitive_id']
        tri[key]=[]
        for i,raw in enumerate(triplet):
            pos=list(map(Q,struct.unpack_from('<3f',raw)))
            assert struct.unpack_from('<4b',raw,12)==(0,0,0,r['tag'])
            rel=[f32(pos[j]-camera[j]) for j in range(3)]
            clip=[]
            for j in range(4):
                t=[f32(vp[j+4*k]*rel[k]) for k in range(3)]
                clip.append(f32(f32(f32(t[0]+t[1])+t[2])+vp[12+j]))
            assert clip==list(map(Q,r['clip'][i]))
            x,y,z,w=clip
            assert w>z>0 and abs(x)<w and abs(y)<w
            tri[key].append(((1+x/w)*768,(1-y/w)*Q(1081,2),z/w))
    ids=set(diag['threshold']['aliased_source_indices'])
    triples=[raw for pg,vertex,raw in struct.iter_unpack('<II24s',(R/'vertices.bin').read_bytes()) if pg==15 and vertex in ids]
    assert len(triples)==3 and len(set(triples))==1
    assert triples[0].hex()==diag['originals'][A]['packed_24B_hex'][0]
    assert tri[A][:2]==tri[C][2:0:-1]
    return diag,tri

def evaluate(tri,mode,z32):
    anchor=tri[A][0]
    def vertex(p):
        x,y,z=p
        if mode in ['xy32','xy32_no_snap','except_y']:x=f32(x)
        if mode in ['xy32','xy32_no_snap'] or (mode=='only_y' and p==anchor) or (mode=='except_y' and p!=anchor):y=f32(y)
        if mode not in ('raw','xy32_no_snap'):
            x=Q(round(x*256),256);y=Q(round(y*256),256)
        return (x,y,f32(z) if z32 else z)
    pt=(Q(1475,2),Q(1349,2))
    depths={}
    for key,points in tri.items():
        a,b,c=map(vertex,points)
        total=area(a,b,c)
        bc=(area(b,c,pt)/total,area(c,a,pt)/total,area(a,b,pt)/total)
        assert sum(bc)==1 and min(bc)>0
        depths[key]=as_word(sum(q*p[2] for q,p in zip(bc,(a,b,c))))
    order=sorted(depths,key=depths.get,reverse=True)
    assert len(set(depths.values()))==4 and order[2:]==[C,E]
    assert order[0]==(B if mode in ('xy32','only_y') else A)
    return {'depth_order':order,'depths':{k:f'{v:08x}' for k,v in depths.items()},'A_minus_B_ULP':depths[A]-depths[B]}

def run():
    diag,tri=fetch()
    cy=tri[A][0][1]
    assert f32(cy)*256==Q(345343,2)
    assert round(cy*256)==172671 and round(f32(cy)*256)==172672
    summary={}
    for mode in ('raw','xy32_no_snap','snap','xy32','only_y','except_y'):
        row=evaluate(tri,mode,False)
        row['vertex_z32_gap_ULP']=evaluate(tri,mode,True)['A_minus_B_ULP']
        match={'raw':'unsnapped','snap':'fp64','xy32':'screen_to_fp32','only_y':'only_shared_endpoint_y'}.get(mode)
        if match:
            stored=diag['model_comparisons'][match]
            assert row['depths']=={v['key']:v['depth'] for v in stored['stack']}
        summary[mode]=row
    return dict(centre=[737.5,674.5],endpoint_y_exact=str(cy),endpoint_y=float(cy),
                endpoint_y32=str(f32(cy)),threshold_gap_px=float(f32(cy)-cy),controls=summary)
if __name__=='__main__':
    print(json.dumps(run(),indent=2))
