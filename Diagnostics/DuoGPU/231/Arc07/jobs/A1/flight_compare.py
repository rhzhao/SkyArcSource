"""Additional, separately named 231 nonuniform poses. Read only the first
sealed F reference, preserving every archived comparison and preregistration."""
from routes import *
import verify231 as log
import json
def main():
    directory=log.D/'runs/02-f'
    log.prep();log.archive()
    raw=(directory/'data/nora.csv').read_bytes()
    log.require(log.sha(raw)=='9ed5cd761a02149f241f97ac27e5a6eab26ad7032d2019e0b32e1d2094edb584','reference mismatch')
    time=log.predict(log.decode(raw))
    # Obtain the masks and runs solely from the host equations and pose.
    chosen=[log.counts(r['tick'])[0] for r in time]
    seal=log.verify(directory)
    log.require(seal['record']=='sealed' and not seal['discrepancies'] and seal['arm']=='f','new flight is not admissible')
    static={a:[v[4] for v in proposal(a,'L0',0)[0][3]] for a in ('A1','B2')}
    plan=[];frame=[];bindings=[];summary=[];rawrows=[]
    for rec,ps in zip(time,chosen):
        s=rec['serial'];t=float(rec['t']);tick=rec['tick']
        for i,(p,a,b) in enumerate(ps):
            rawrows.append(dict(serial=s,t=t,tick=tick,parent=i,page=p,first_index=a,end_index=b))
        total=sum(b-a for p,a,b in ps)//3
        for level in levels:
            for arm in ('A1','B2'):
                seq=units(arm,level,ps)
                cap=len(ps)//10 if level=='L1-10' else 0
                count,ch,cut,out=optimize(seq,cap)
                assert (count,ch,cut)==validate(arm,level,ps,out)
                delta=0
                for i,p,a,b,h in out:
                    if level=='L0': delta+=int(static[arm][p-1]!=h)
                    assert audit(arm,level,p,a,b,h)=='F'
                frame.append(dict(run='02-f',arm=arm,level=level,serial=s,t=t,tick=tick,parents=len(ps),
                       planned_draws=len(out),extra_draws=cut,hint_draws=sum(x[4]!='F' for x in out),
                       triangles=total,hint_triangles=count,hint_pct=ratio(count,total),hint_changes=ch,
                       route_draws=0,route_triangles=0,route_changes=0,
                       static_table_label_deltas=delta if level=='L0' else '',visible_samples='',actual_P1='',actual_P2=''))
                assert total==rec['face_tris'] and len(ps)==rec['face_draws']
    for level in levels:
        for name in ('all_flight','route','old','east','low','away'):
            for arm in ('A1','B2'):
                filtered=[r for r in frame if r['arm']==arm and r['level']==level and
                           (name=='all_flight' or name in windows(r['serial'],r['t'],False))]
                add=lambda k:sum(r[k] for r in filtered)
                stats=dict(run='02-f',arm=arm,level=level,window=name,frames=len(filtered),empty_frames=sum(not r['parents'] for r in filtered),
                          parents=add('parents'),planned_draws=add('planned_draws'),extra_draws=add('extra_draws'),
                          hint_draws=add('hint_draws'),triangles=add('triangles'),hint_triangles=add('hint_triangles'),
                          hint_pct=ratio(add('hint_triangles'),add('triangles')),hint_changes=add('hint_changes'),
                          hint_changes_max=max(r['hint_changes'] for r in filtered),proved_draws=0,proved_triangles=0,
                          static_table_label_deltas=add('static_table_label_deltas') if level=='L0' else '',
                          visible_samples='',actual_P1='',actual_P2='')
                summary.append(stats)
                print(level,name,arm,len(filtered),stats['hint_draws'],stats['parents'],stats['hint_pct'],stats['extra_draws'],stats['static_table_label_deltas'])
    emit('new_parent.csv',rawrows);emit('new_frames.csv',frame);emit('new_summary.csv',summary)
    emit('new_audit.csv',checked)
    assert {a['route'] for a in checked}=={'F'}
if __name__=='__main__': main()
