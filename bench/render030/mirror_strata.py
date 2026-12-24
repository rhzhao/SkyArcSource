"""Separate the true plane-mirror draw flag from two primary-view diagnostic cuts.
No file in the capture tree is overwritten.
"""
from package_217 import D,R,save_csv
import csv
from collections import defaultdict
from statistics import median
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
def summarize(tag):
    folder=D/'stock/coupling'/tag
    poses=defaultdict(list)
    for row in read(folder/'frames.csv'): poses[int(row['frame'])].append(row)
    n=8 if tag=='fact' else 6
    assert set(poses)==set(range(630))
    for pack in poses.values():
        assert [int(r['slot']) for r in pack]==list(range(n))
        assert all(r['heat']=='1' and r['proof']=='1' and int(r['mirror'])+int(r['skip'])==1 for r in pack)
    def matched(rows):
        return all(r['pending']==r['uploads']=='0' for r in rows) and all(len({r[k] for r in rows})==1 for k in ['mirror','resident','charged'])
    main=[x for x in read(folder/'windows.csv') if x['metric']=='main_ms' and x['filter']=='matched' and x['agg']=='median']
    out=[]
    for row in main:
        keep=[poses[j] for j in range(int(row['start']),int(row['end'])+1) if matched(poses[j])]
        assert len(keep)==int(row['n'])
        for mirror in ['any','1','0']:
            subset=[pack for pack in keep if mirror=='any' or pack[0]['mirror']==mirror]
            if not subset:continue
            result=dict(series=tag,window=row['window'],mirror=mirror,n=len(subset),first=int(subset[0][0]['frame']),last=int(subset[-1][0]['frame']))
            def diff(i,j):
                return round(median(float(pack[i]['main_ms'])-float(pack[j]['main_ms']) for pack in subset),6)
            result['repeat']=diff(0,n-1)
            for direct,index in [('forward',list(range(n))),('reverse',list(reversed(range(n))))]:
                pairs=[('glass',0,1),('lake',0,3),('both',0,2)] if tag=='fact' else [('split',0,1),('reuse',0,2),('net',1,2)]
                for name,i,j in pairs:result[direct+'_'+name]=diff(index[i],index[j])
            if mirror=='any':
                for k,v in list(result.items())[6:]:assert abs(float(row[k])-v)<1.1e-6
            out.append(result)
            if row['window'] in ['whole','04'] and mirror!='any':print(tag,*list(result.values())[1:])
    save_csv(R/'Evidence/Track'/('Mirror-'+tag+'.csv'),out)
if __name__=='__main__':
    summarize('fact')
    summarize('dup')
