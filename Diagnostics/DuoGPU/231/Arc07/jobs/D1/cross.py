#!/usr/bin/env python3
"""Optional read-only peer comparison. The D1 run has no dependency on B3/D2."""
import sys
from pathlib import Path
from run import ROOT,require,sha
from summarize import rows,table,select,weights,values
def main():
    out=(ROOT/sys.argv[1]).resolve()
    require(out.parent==ROOT,'child output directory')
    out.mkdir()
    p3=ROOT.parent/'B3/geom_buckets.csv'
    p2=ROOT.parent/'D2/frames-all.csv'
    peers=[p3,p2,p3.with_name('b3_geom_simd_sim.rs'),p2.with_name('oracle.rs')]
    identity={p:sha(p) for p in peers}
    a=rows(ROOT/'data/summary.csv')
    b=rows(ROOT/'data/bins.csv')
    b3=rows(p3); d2=rows(p2)
    res=[]
    for x in b3:
        sn=x['serial']
        me,=select(a,'serial',sn)
        peer,=select(d2,'serial',sn)
        bins=select(select(b,'serial',sn),'face','both')
        d1_n=[int(r['triangles']) for r in bins]
        d1_a=[float(r['area_px2']) for r in bins]
        d3_n=[int(x['area_'+z]) for z in ['lt025','025_1','1_4','4_16','ge16']]
        d3_a=[float(x['w_'+z]) for z in ['lt025','025_1','1_4','4_16','ge16']]
        d3_n[3:]=[sum(d3_n[3:])];d3_a[3:]=[sum(d3_a[3:])]
        require(d1_n==d3_n,'B3 counts '+sn)
        delta=max(abs(q-r) for q,r in zip(d1_a,d3_a))
        area_flag='within_0.02' if delta<0.02 else 'EXCEEDS_0.02'
        for u,v in zip('submitted outside degenerate positive_both cw ccw'.split(),'submitted_tris frustum_culled degenerate_zero surviving_clipped cw_front_facing ccw_back_facing'.split()):
            require(me[u]==x[v],f'B3 {sn} {u}')
        require(peer['tris']==me['submitted'] and peer['draws']==me['draws'],'D2 draws')
        res.append(dict(serial=sn,area_flag=area_flag,submission_and_b3_all_face_bucket_counts='match',b3_rounded_area_max_abs_delta=f'{delta:.10f}',
            d1_center_samples=me['centers'],b3_center_samples=x['pre_hsr_samples'],
            d1_pixel=me['facade_only_pixels'],b3_pixel=x['vis_facade_px'],d2_pixel=peer['city_px'],
            d1_winning_tri=me['facade_only_winning_triangles'],b3_winning_tri=x['vis_unique_tris'],d2_seen=peer['seen'],
            d1_outside=me['outside'],d2_guarded_outside=peer['off']))
    require(len(res)==5 and all(sha(p)==h for p,h in identity.items()),'peer inputs changed')
    table(out/'peer.csv',res)
    (out/'inputs.sha256').write_text(''.join(f'{h}  {p}\n' for p,h in identity.items()))
    print((out/'peer.csv').read_text())
if __name__=='__main__':main()
