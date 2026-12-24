"""Summarize matched pairs within one view and thermal group before pooling views."""
from analyze import read,write,base,cams,typical,span,groups
labels={
 'A':'空对照','B':'关间接光','C':'关城市直射阴影','D':'关玻璃反射','E':'关水面反射光追','F':'关树影',
 'G':'建筑光追改用代理','H':'基础材质上界','K':'手写建筑材质','L':'手写阴影查询','M':'手写水面反射',
 'N':'按时段和设备专用化','O':'末段混合精度','P':'缩短变量生命周期'}
codes={'O':'O1','P':'O2'}
stage_keys=['main_f_ms','main_v_ms','mirror_f_ms','mirror_v_ms','gpu_ms']
time_keys=['fps','p95_ms','worst_1s']
def matrix():
    for which,keys in [('stages',stage_keys),('timing',time_keys)]:
        file=base/(which+'-pairs.csv')
        if not file.exists():continue
        pairs=[r for r in read(file) if r['matched']=='1']
        table=[]
        for (id,heat,arm),r in sorted(groups(pairs,lambda r:(r['id'],r['heat'],r['group'])).items()):
            item=dict(id=id,heat=heat,arm=arm,blocks=len(r),runs=span(v['run'] for v in r))
            item['max_drift_pct']=max(float(v['abs_A_drift_pct']) for v in r)
            item['high_drift']=sum(float(v['abs_A_drift_pct'])>10 for v in r)
            for key in keys:
                for prefix in ('A_','X_','X_minus_A_'):
                    item[prefix+key]=typical(float(v[prefix+key]) for v in r)
                delta=[float(v['X_minus_A_'+key]) for v in r]
                item['min_delta_'+key]=min(delta)
                item['max_delta_'+key]=max(delta)
                item['abs_drift_A_'+key]=typical(abs(float(v['drift_A_'+key])) for v in r)
            table.append(item)
        write(which+'-matrix.csv',table)
        slices=[]
        for (heat,arm),rows in sorted(groups(table,lambda r:(r['heat'],r['arm'])).items()):
            for scene,ids in [('sunlit',('07','21','35')),('all',cams)]:
                parts=[r for r in rows if r['id'] in ids]
                if not parts:continue
                line=dict(heat=heat,arm=arm,scene=scene,views=span(r['id'] for r in parts),blocks=sum(r['blocks'] for r in parts))
                for k in keys:
                    for prefix in ['A_','X_','X_minus_A_','abs_drift_A_']:
                        line[prefix+k]=typical(r[prefix+k] for r in parts)
                    line['min_delta_'+k]=min(r['min_delta_'+k] for r in parts)
                    line['max_delta_'+k]=max(r['max_delta_'+k] for r in parts)
                slices.append(line)
        write(which+'-balanced.csv',slices)
if __name__=='__main__':matrix()
