"""Check per-parent boundaries and two pre-existing F control receipts. CPU only."""
from expect import J,D,rows,digest,table,save
from hostcheck import locked,fixed,trace
from collections import defaultdict
def grouped(path):
    out=defaultdict(list)
    for r in rows(J/path):
        out[int(r['serial'])].append({k:int(v) for k,v in r.items()})
    return out
def boundaries():
    f=grouped('expected_f.csv')
    tile=grouped('expected_tile.csv')
    widths={int(r['page']):int(r['index_bytes']) for r in rows(J/'replay1/geometry.csv')}
    result=[]
    for n,v in zip(rows(J/'counts.csv'),rows(J/'vs221.csv')):
        s=int(n['serial'])
        assert str(s)==v['serial'] and v['vs_matches_f']=='1'
        assert (v['base_plus_tile_hash']==v['vs_record_hash'])==(s==610)
        parent=f[s]
        assert len(parent)==int(n['f_draws'])
        px=0; pages=set(); net=shift=0; k=-1
        for j,o in enumerate(parent):
            span=o['tile_last0']-o['tile_first0']+1
            assert span>0 and o['draw0']==o['f_draw0']==j
            if span>1:pages.add(o['page'])
            idx=o['first_index']
            for i in range(span):
                k+=1
                d=tile[s][k]
                assert d['tile_first0']==d['tile_last0']==o['tile_first0']+i
                assert d['draw0']==k and d['f_draw0']==j
                assert d['page']==o['page'] and d['first_index']==idx
                assert d['index_bytes']==o['index_bytes']==widths[o['page']]
                assert d['byte_offset']==idx*widths[o['page']]
                assert (idx-o['first_index'])%3==0
                delta=(idx-o['first_index'])//3
                assert (delta==0)==(i==0)
                idx=d['end_index']
                if delta:
                    shift+=d['triangles']
                    net+=1
                px+=d['triangles']
            assert idx==o['end_index']
        assert (k+1,px,net)==(len(tile[s]),int(n['triangles']),int(n['added']))
        assert (len(pages)==0)==(s==610)
        result.append([s,' '.join(str(p) for p in sorted(pages)),net,px,shift,
                      int(any(d['index_bytes']==2 for d in tile[s])),int(n['added_non4'])])
    assert tuple(x[0] for x in result)==locked
    table('boundaries.csv','serial,changed_pages,new_boundaries,triangles,local_ordinal_changed_triangles,has_u16,new_u16_non4',result)
    print('Added boundaries, triangles, triangles with shifted local ordinal',
          sum(x[2] for x in result),sum(x[3] for x in result),sum(x[4] for x in result))
    for x in result:
        if x[0] in fixed:print(x)
def controls():
    files=[]
    first,a=trace('r2c-f','F',locked,0,files)
    second,b=trace('r2c-f2','F',locked,0,files)
    assert a==b
    for one,two in zip(first,second):
        for k in ('serial','t','rep','role','library','origin','sha','rt','planar','eye_x','eye_y','eye_z','px','py','pz'):
            assert one[k]==two[k]
    assert digest(files[0])==digest(files[4])
    save('control_inputs.sha256',''.join(f'{digest(p)}  {p}\n' for p in files))
    print('F/F2 existing control traces match, no timing or new GPU run')
if __name__=='__main__':
    boundaries()
    controls()
