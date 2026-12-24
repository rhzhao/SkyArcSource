#!/usr/bin/env python3
"""Independent conservation checks and tabulations over a pinned run."""
import collections, csv, hashlib, math, os, sys
from pathlib import Path
from run import ROOT, OLD, sha, require
W,H=1536,1081
BINS=['lt025','025to1','1to4','ge4']
SMALL=BINS[:2]
FACES=['cw','ccw']
def rows(path):
    with open(path,encoding='utf8') as f: return list(csv.DictReader(f))
def table(path,rr):
    with open(path,'x',newline='') as fout:
        out=csv.DictWriter(fout,list(rr[0]),lineterminator='\n')
        out.writeheader()
        out.writerows(rr)
def ratio(a,b): return f'{100*a/b:.8f}' if b else ''
def area(a):return f'{a:.9f}'
def select(rr,field,key):return [r for r in rr if r[field]==key]
def values(rr,field='triangles'):return sum(int(r[field]) for r in rr)
def weights(rr,field='area_px2'):return math.fsum(float(r[field]) for r in rr)
def classified(rr):
    return {k:select(rr,'face',k) for k in ['outside','degenerate']+FACES}
def summary(rr,dd):
    s=classified(rr);cw,ccw=s['cw'],s['ccw'];both=cw+ccw
    n=values(rr); valid=values(both)
    small=[r for r in both if r['bin'] in SMALL];ns=values(small)
    ar=weights(both);a=weights(small)
    samples=values(rr,'center_samples');wins=values(rr,'facade_only_pixels')
    small_wins=values(small,'facade_only_pixels')
    require(n==valid+values(s['outside'])+values(s['degenerate'])==values(dd),'class counts')
    require(values(s['outside'])==values(rr,'common_reject')+values(rr,'compound_reject'),'reject counts')
    return dict(draws=len(dd),submitted=n,outside=values(s['outside']),common_reject=values(rr,'common_reject'),
        compound_reject=values(rr,'compound_reject'),degenerate=values(s['degenerate']),
        cw=values(cw),ccw=values(ccw),positive_both=valid,outside_pct_submitted=ratio(values(s['outside']),n),
        area_cw=area(weights(cw)),area_ccw=area(weights(ccw)),area_both=area(ar),
        clipped=values(rr,'clipped'),clipped_area=area(weights(rr,'clipped_area_px2')),
        side=values(rr,'side_clipped'),near=values(rr,'near_clipped'),far=values(rr,'far_clipped'),
        lt1_triangles=ns,lt1_area=area(a),lt1_pct_submitted=ratio(ns,n),lt1_pct_positive_both=ratio(ns,valid),lt1_pct_area=ratio(a,ar),
        centers=samples,positive_no_center=values(both,'zero_center_triangles'),
        facade_only_pixels=wins,facade_only_winning_triangles=values(rr,'facade_only_winning_triangles'),
        cw_pixels=values(cw,'facade_only_pixels'),ccw_pixels=values(ccw,'facade_only_pixels'),
        lt1_pixels=small_wins,lt1_pct_pixels=ratio(small_wins,wins),
        equal_depth_writes=values(rr,'depth_equal_writes'),index_payload_bytes=values(dd,'index_payload_bytes'),
        distinct_vertices=values(dd,'additional_distinct_vertices'),distinct_vertex_payload_bytes=values(dd,'additional_vertex_payload_bytes'))
def bin_rows(key,rr):
    s=classified(rr);both=s['cw']+s['ccw']
    submitted=values(rr);total_area=weights(both);total_pixels=values(rr,'facade_only_pixels')
    for face in ['outside','degenerate','cw','ccw','both']:
        cohort=s[face] if face!='both' else both
        has_area=face in ('cw','ccw','both')
        for b in BINS if has_area else ['none' if face=='outside' else 'zero']:
            items=select(cohort,'bin',b)
            n=values(items);a=weights(items);den=values(cohort) if has_area else 0
            pixels=values(items,'facade_only_pixels')
            yield dict(**key,face=face,bin=b,triangles=n,den_submitted=submitted,
                pct_submitted=ratio(n,submitted),den_face=den if has_area else '',pct_face=ratio(n,den),
                area_px2=area(a),area_den_all=area(total_area),pct_area_all=ratio(a,total_area),
                area_den_face=area(weights(cohort)) if has_area else '',pct_area_face=ratio(a,weights(cohort)) if has_area else '',
                clipped=values(items,'clipped'),clipped_area=area(weights(items,'clipped_area_px2')),
                centers=values(items,'center_samples'),zero_centers=values(items,'zero_center_triangles'),
                facade_only_pixels=pixels,pct_pixels=ratio(pixels,total_pixels),facade_only_winning_triangles=values(items,'facade_only_winning_triangles'),
                **{f'mask{j}':values(items,f'mask{j}') for j in range(1,5)})
def check_draws(sn,rr,dd,pp,view):
    require(len(dd)==int(view['draws']) and values(dd)==int(view['triangles']),'view ledger')
    require([(r['page'],r['first_index'],r['end_index']) for r in dd]==[(r['page'],r['first_index'],r['end_index']) for r in pp],'order')
    for j,d in enumerate(dd,1):
        require(int(d['draw'])==j and int(d['first_index'])*int(d['index_width'])==int(d['offset_bytes']),'index offset')
        require(int(d['end_index'])-int(d['first_index'])==3*int(d['triangles']),'index count')
        q=select(rr,'draw',str(j))
        require(values(q)==int(d['triangles']) and all(r['page']==d['page'] for r in q),'parent conservation')
def quad_check(sn,rr,gg,qq):
    require(len(gg)==48*34 and values(qq,'quads')==768*541,'grid')
    def count(field):return sum(int(r['quads'])*int(r[field]) for r in qq)
    def masks(sub):return sum(values(sub,f'mask{i}') for i in range(1,5))
    def weighted(sub):return sum(i*values(sub,f'mask{i}') for i in range(1,5))
    nm=masks(rr)
    pixels=values(gg,'pixels')
    require(pixels==values(rr,'facade_only_pixels')==count('occupied_pixels')==weighted(gg)==weighted(rr),'sample agreement')
    require(nm==masks(gg)==count('distinct_primitives'),'mask agreement')
    occ=values(gg,'occupied_quads');mp=values(gg,'multi_primitive_quads');mm=values(gg,'multi_material_quads')
    for k,v in [('distinct_primitives',mp),('distinct_materials',mm)]:
        require(v==sum(int(row['quads']) for row in qq if int(row[k])>1),'quad attribute')
    require(occ==values([r for r in qq if r['occupied_pixels']!='0'],'quads'),'occupied quads')
    small=[r for r in rr if r['bin'] in SMALL]
    one=values(rr,'mask1');two=values(rr,'mask2');three=values(rr,'mask3');four=values(rr,'mask4')
    require(mm<=mp<=occ and four==sum(int(r['quads']) for r in qq if r['occupied_pixels']=='4' and r['distinct_primitives']=='1'),'single owner checks')
    return dict(serial=sn,facade_only_pixels=pixels,occupied_2x2=occ,last_row_occupied=values(gg,'last_row_quads'),
        mixed_occupancy=values(gg,'mixed_coverage_quads'),multi_primitive=mp,multi_primitive_pct=ratio(mp,occ),
        multi_primitive_same_source_tag=mp-mm,same_tag_multi_primitive_pct=ratio(mp-mm,occ),
        multi_source_tag=mm,multi_tag_pct=ratio(mm,occ),primitive_masks=nm,mask1=one,mask2=two,mask3=three,mask4=four,
        unfilled_slots=4*nm-pixels,unfilled_pct=ratio(4*nm-pixels,4*nm),
        lt1_masks=masks(small),lt1_mask_pct=ratio(masks(small),nm),lt1_unfilled_slots=4*masks(small)-weighted(small),
        lt1_pct_unfilled=ratio(4*masks(small)-weighted(small),4*nm-pixels))
def main():
    d=(ROOT/sys.argv[1]).resolve()
    require(d.parent==ROOT,'directory')
    os.chdir(d)
    for line in Path('outputs.sha256').read_text().splitlines():
        h,name=line.split('  ',1);require(sha(Path(name))==h,name)
    raw=rows('raw.csv');draws=rows('draws.csv');pages=rows('pages.csv');grid=rows('grid32.csv');quads=rows('quads.csv')
    clip=rows('clipping.csv');parents=rows(OLD/'parent.csv')
    all_s=[];all_b=[];page_s=[];page_b=[];mat_b=[];quad_s=[];region=[];clip_s=[]
    for v in rows('views.csv'):
        sn=v['serial'];rr,dd,gg,qq,pp,cc=[select(t,'serial',sn) for t in (raw,draws,grid,quads,parents,clip)]
        check_draws(sn,rr,dd,pp,v)
        s=summary(rr,dd)
        all_s.append(dict(serial=sn,t=v['t'],formal_frame=v['formal_frame'],**s))
        bs=list(bin_rows(dict(serial=sn),rr))
        require(values([r for r in bs if r['face']!='both'])==s['submitted'],'all bins')
        require(values(select(bs,'face','both'))==s['positive_both'],'double sided')
        all_b.extend(bs)
        for p in pages:
            pg=p['page'];r=select(rr,'page',pg);ddp=select(dd,'page',pg)
            ps=summary(r,ddp)
            page_s.append(dict(serial=sn,page=pg,**ps))
            page_b.extend(bin_rows(dict(serial=sn,page=pg),r))
        for tag in sorted({r['material'] for r in rr},key=int):
            mat_b.extend(bin_rows(dict(serial=sn,material=tag,cull_mode='none'),select(rr,'material',tag)))
        quad_s.append(quad_check(sn,rr,gg,qq))
        # The shared-halfspace reject, compound-empty reject and nonempty classes are disjoint.
        # Near crossings count mixed-side input triangles, even if out by another plane.
        def cnt(pred):
            return values([r for r in cc if pred(int(r['outcode_or']),int(r['outcode_and']),int(r['polygon_vertices']))])
        require(values(cc)==s['submitted'] and cnt(lambda a,b,n:n==0)==s['outside'],'clipping ledger')
        require(cnt(lambda a,b,n:a!=0 and n>0)==s['clipped'],'clipped')
        clip_s.append(dict(serial=sn,submitted=s['submitted'],common_reject=s['common_reject'],compound_reject=s['compound_reject'],
            inside_all=cnt(lambda a,b,n:a==0),clipped_nonempty=s['clipped'],out_near_all=cnt(lambda a,b,n:b&1),
            crosses_near_input=cnt(lambda a,b,n:a&1 and not b&1),crosses_near_nonempty=s['near'],
            **{f'clipped_to_{i}':cnt(lambda a,b,n:n==i and a>0) for i in range(1,10)}))
        for measure in ['same_tag_multi','multi_material_quads','lt1_pixels']:
            def score(r):
                return int(r['multi_primitive_quads'])-int(r['multi_material_quads']) if measure=='same_tag_multi' else int(r[measure])
            for rank,r in enumerate(sorted(gg,key=lambda r:(-score(r),int(r['y0']),int(r['x0'])))[:5],1):
                if score(r)>0: region.append(dict(measure=measure,rank=rank,score=score(r),**r))
    out={'summary.csv':all_s,'bins.csv':all_b,'per_page.csv':page_s,'page_bins.csv':page_b,'material_bins.csv':mat_b,'simd.csv':quad_s,'regions.csv':region,'clip_summary.csv':clip_s}
    for name,rr in out.items():table(name,rr)
    Path('tables.sha256').write_text(''.join(f'{sha(Path(name))}  {name}\n' for name in sorted(out)))
    print(f'PASS {len(all_s)} frames, {len(draws)} ordered parents, {len(page_s)} page rows, {len(raw)} source groups, all counts and mask sums.')
if __name__=='__main__':main()
