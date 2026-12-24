"""Traceability and post-hoc summaries, never route selection."""
from routes import *
from policy import K
def main():
    reg={r['id']:r for r in rows('registry.csv')}
    ranges=rows('sources.csv')
    ids=defaultdict(list); unknown=[]
    for r in ranges:
        if r['id']=='?': unknown.append(r)
        else: ids[r['id']].append(r)
    assert set(ids)==set(reg) and len(unknown)==341
    posts=[]
    for uid,r in reg.items():
        spans=ids[uid]
        pageset=sorted({int(t['page']) for t in spans})
        tileset=sorted({(int(t['page']),int(t['tile'])) for t in spans})
        posts.append(dict(id=uid,layer=r['layer'],style=r['style'],provenance=r['provenance'],
                  page_list='|'.join(map(str,pageset)),tile_list='|'.join(f'{p}/{t}' for p,t in tileset),
                  crosses_pages=int(len(pageset)>1),source_ranges=len(spans),triangles=r['mapped_triangles'],
                  aabb='|'.join(r[k] for k in ('lo_x','lo_y','lo_z','hi_x','hi_y','hi_z')),
                  scene_operation='none_read_only',texture_writes=0,reflection_writes=0,shadow_writes=0,
                  indirect_writes=0,rt_or_hit_table_writes=0,live_invalidation='unverified'))
    emit('scope.csv',posts)
    emit('unassigned.csv',unknown)
    assert sum(r['crosses_pages'] for r in posts)==13
    # Summary is calculated after a complete proposal and independent audit.
    latest=rows('page_style_materials.csv')
    matrix=[]
    for k in 'OMSFU':
        group=[r for r in reg.values() if r['style']==k]
        records=[r for r in latest if r['style']==k]
        matrix.append(dict(style=k,registered=len(group),triangles=sum(int(r['triangles']) for r in records),
                     direct_glass_key_triangles=sum(int(r['glass_direct']) for r in records),
                     indirect_glass_key_triangles=sum(int(r['glass_indirect_keys']) for r in records),
                     key31=sum(int(r['water31']) for r in records)))
    emit('style_totals.csv',matrix)
    assign={int(r['page']):r['hint'] for r in rows('routes.csv') if r['serial']=='0' and r['level']=='L0'}
    disposition=[]
    for p,r in pages.items():
        reasons=[]
        if int(r['U']): reasons.append('unassigned')
        if int(r['F']): reasons.append('generic_object')
        if int(r['S']): reasons.append('special_object')
        if int(r['O']) and int(r['M']): reasons.append('ordinary_and_modern')
        if not reasons and assign[p]=='F': reasons.append('change_budget')
        if not reasons: reasons.append('homogeneous_hint')
        disposition.append(dict(page=p,layer=r['layer'],**{k:r[k] for k in ['triangles','O','M','S','F','U']},
             homogeneous=r['hint'],budgeted=assign[p],reason='|'.join(reasons),n31=r['n31'],post_proof='F',
             p2_status='no_positive_or_error_bound_or_pipeline'))
    emit('page_disposition.csv',disposition)
    agg=[]
    for name in names:
        for p in pages:
            refs=[(s,a,b) for s in sorted(window[name]) for pp,a,b in parents[s] if pp==p]
            if not refs: continue
            amounts=Counter()
            for s,a,b in refs:
                for t in span(p,a,b):
                    for k in ['triangles','O','M','S','F','U','n31']: amounts[k]+=int(t[k])
            agg.append(dict(window=name,page=p,frames=len({s for s,a,b in refs}),draws=len(refs),
                       **dict(amounts),L0=assign[p]))
    emit('window_pages.csv',agg)
    print('scope',len(posts),len(unknown),len(agg))
if __name__=='__main__': main()
