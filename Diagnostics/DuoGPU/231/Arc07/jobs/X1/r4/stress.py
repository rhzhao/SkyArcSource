"""Counterexamples for unresolved continuous bounds. Synthetic, fixed z/w."""
from envelope import Q, cut_side, det, rows, unpack, publish, u32
from verify_local import triangle, xyz

def exact_hit(v,q):
    a,b,c=v
    area=det(a,b,c)
    if area==0:return None
    if area<0:b,c=c,b;area=-area
    weights=[]
    for i,j in ((b,c),(c,a),(a,b)):
        e=det(i,j,q)
        if e<0 or (e==0 and not (j[1]<i[1] or (j[1]==i[1] and j[0]>i[0]))):return None
        weights.append(e)
    z=sum(t*r[2] for t,r in zip(weights,(a,b,c)))/area
    return u32(float(z))

def exercise(prefix,name):
    bounds=rows(prefix+'-bounds.csv')
    sources=unpack(prefix,name)
    faces={(r['serial'],r['key']):r['face1'] for r in rows(prefix+'-sources.csv')}
    bad=[r for r in bounds if not int(r['guaranteed_in_model'])]
    events=[]
    for sn in sorted({int(r['serial']) for r in bad}):
        pool=[(k,tag,q,cut_side(q)) for k,tag,q,_ in sources[sn]]
        for r in bad:
            if int(r['serial'])!=sn:continue
            x,y,d=(int(r[t]) for t in ('x','y','denominator'))
            key=r['front']
            winner_changed=False
            for dx,dy in ((1,1),(1,-1),(-1,1),(-1,-1)):
                q=(Q(x)+Q(1,2)+Q(dx,d),Q(y)+Q(1,2)+Q(dy,d))
                # Keep only the first witness for each pixel and radius. One
                # globally shifted query equals the opposite vertex translation.
                hits=[]
                for k,tag,base,shapes in pool:
                    for v in shapes:
                        z=exact_hit(v,q)
                        if z is None:continue
                        assert triangle([xyz(u,'raw64') for u in base],tuple(map(float,q)))==z
                        hits.append((z,k,tag))
                hits.sort(reverse=True)
                if hits[0][1]==key:continue
                winner_changed=True
                z,k,tag=hits[0]
                face=faces[str(sn),key]
                assert k[:2]==key[:2] and face==faces[str(sn),k] and tag==int(r['tag'])
                events.append(dict(cohort=prefix,serial=sn,x=x,y=y,changed=r['changed'],
                          translated_sample_dx=dx,translated_sample_dy=dy,denominator=d,
                          old_key=key,new_key=k,tag=tag,face1=face,new_z=f'{z:08x}',
                          new_runner=hits[1][1],gap=z-hits[1][0]))
                break
            assert winner_changed
    return events
if __name__=='__main__':
    a=exercise('x550','cohort')
    b=exercise('same','same-cohort')
    assert len(a)==2 and len(b)==7
    publish('stress.csv',a+b)
    print('Synthetic diagonal shifts at unresolved bounds:',len(a),len(b))
