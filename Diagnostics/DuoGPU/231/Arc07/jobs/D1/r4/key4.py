"""Join normalized color deltas, geometry, neighborhood alternatives and distinct-plane controls."""
from layers4 import *
from audit4 import lookup
import micro4
def main():
    guard()
    primary={xy(r):r for r in read('xpositions.csv') if r['layer']=='main'}
    supplement=lookup('repeat_raw')
    old=defaultdict(set)
    for r in read(Y/'stage1/points.csv'):
        if r['layer']!='main':continue
        q=xy(r);sign=-1 if q[0]==523 and r['left']=='stage1-b' else 1
        old[q].add(tuple(sign*k for k in nums(r,'dR dG dB dA')))
    assert sorted(old)==PRIOR and all(len(t)==1 for t in old.values())
    allpts=lookup('centers');oc=lookup('occlusion');dense=lookup('micro')
    ns={(*xy(t),int(t['side'])):t for t in read('neighbors.csv')}
    tris={}
    for r in b.load_z('facade-tris.csv.z'):
        tid,s=nums(r,'id serial')
        t=g.Triangle('facade',tid,s,r['kind'],*nums(r,'page draw0 first tag'),nums(r,'i0 i1 i2'),g.unpack(r),r['winding'],float(r['area']),int(r['clip_mask']))
        tris[s,f'facade/{t.page}/{t.draw}/{t.first}@{t.tag}']=t
    summary=defaultdict(list);wall=Counter()
    for q,r in sorted(allpts.items()):
        s,x,y=q;f=r['family'];a=oc[q];m=dense[q];n=ns[(*q,3)]
        if q in primary:
            key='x550_main';p=primary[q]
            delta=nums(p,'dR dG dB dA');exception=p['group']+'-'+p['exception']
        elif q in supplement:
            key='repeat_main';p=supplement[q]
            delta=nums(p,'dR dG dB dA');exception='i02_3'
        else:
            key='prior_main';exception='stage1-b'if s==523 else'stage1-c'
            delta=next(iter(old[q]));ref=[]
            for label0 in 'abc':
                p=M/('stage1-'+label0)/'main'/f'{s}-0000.bgra';digest(p)
                color=np.memmap(p,'u1','r',shape=(H,W,4))[y,x,[2,1,0,3]].astype('i2')
                if exception.endswith(label0):unusual=color
                else:ref.append(color)
            assert np.array_equal(ref[0],ref[1])and tuple(unusual-ref[0])==delta
        side=a['other_facade'];normal=''
        if side:
            t=tris[s,side]
            normal=slope(t);wall[t.tag,round(normal,4)]+=1
        summary[key].append((*q,f,exception,*delta,a['first'],r['area_px2'],r['margin_px'],r['tilt_from_horizontal_deg'],r['axial_m'],
                             r['stored_minus_model_ulp'],side,normal,a['delta_other_facade_m'],a['terrain'],a['delta_terrain_m'],
                             a['tree_pre_alpha'],a['delta_tree_m'],a['page0'],a['delta_page0_m'],n['tag32_first'],n['tag0_first'],
                             n['metal33_first'],n['other_facade_first'],n['vertical_non_glass'],n['terrain_first'],m['other_count'],m['min_other_linf_px']))
    fields='serial x y family exception dR dG dB dA first area_px2 edge_px tilt_deg axial_m stored_minus_model_ulp other_facade other_tilt_deg delta_other_m fine delta_fine_m pre_alpha_tree delta_tree_m page0 delta_page0_m near3_tag32 near3_tag0 near3_tag33 near3_other_facade near3_vertical_other near3_terrain pixel_square_other_facade first_other_linf_px'
    for name,size in [('x550_main',22),('repeat_main',7),('prior_main',4)]:
        assert len(summary[name])==size
        table(name+'.csv',fields,summary[name])
    assert wall=={(0,90.):24,(33,90.):6,(33,0.):2}
    # Verify dense boundary witnesses against stored point identifiers. Coordinate uses a pixel center as zero.
    labels=lookup('micro_keys');grid=micro4.unpack();result=[]
    for q,r in sorted(dense.items()):
        tile=grid[int(labels[q]['position0'])]
        other=(tile['page']>0)&~np.isin(tile['tag'],(32,37,63))
        if not other.any():continue
        yy,xx=np.where(other)
        order=np.lexsort((xx,yy,(xx-128)**2+(yy-128)**2,np.maximum(abs(xx-128),abs(yy-128))))
        i=int(order[0]);x=xx[i];y=yy[i];dx=x-128;dy=y-128
        item=tile[y,x];u=max(abs(dx),abs(dy))
        assert u/256==float(r['min_other_linf_px'])
        result.append((*q,r['family'],r['center'],int(u),u/256,dx,dy,micro4.ident(item),int(item['tied'])))
    assert len(result)==12
    table('transition.csv','serial x y family original radius_steps linf_px dx_steps dy_steps sampled_other front_ties',result)
    store('join.sha256')
    print('joined 22 primary, 7 supplemental and 4 historical. Other facade orientations',wall)
if __name__=='__main__':main()
