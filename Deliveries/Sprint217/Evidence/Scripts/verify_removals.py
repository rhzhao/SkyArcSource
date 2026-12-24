"""Read four independent raw flights per block and label the *removed* work.
Do not infer what changed from the label of the remaining variant.
"""
from package_217 import D,R,save_csv,digest
import json,csv
from collections import defaultdict
from statistics import mean,median
from math import isclose
from pathlib import Path
root=D/'jobs/FX03'
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
def near(a,b):assert isclose(float(a),float(b),abs_tol=1e-6),(a,b)
def check():
    by=defaultdict(list)
    table=root/'reports/removed4'
    runs=root/'runs'
    arms={'BXvsXB':('M03stable','11','none'),'BXvsXSEA':('AA','11','terrain'),'BXvsXM03stable':('M03stable','10','sea_cull')}
    rows=[]
    for key in sorted({r['block'] for r in read(table/'blocks.csv')}):
        folder=runs/key
        assert (folder/'ok').is_file()
        cfg=json.loads((folder/'inputs.json').read_text())
        shader,sea,removed=arms[cfg['pair']]
        assert cfg['base']=='M03stable' and cfg['src']==shader and cfg['sea']==sea
        assert cfg['aircraft']=='Arc07' and int(cfg['build'])==217
        for field,lib in [('control','M03stable'),('sources',shader)]:
            defs=cfg[field];assert len(defs)==7
            assert all(digest(D/'stock/proof'/lib/n)==h for n,h in defs.items())
        slots={}
        for i,arm in enumerate(cfg['order']):
            values=read(folder/(str(i)+arm)/'raw.csv')
            assert len(values)==840 and all(x['arm']==arm and x['sea']==sea[arm=='B'] and x['lib']=='hardware' and x['quality']=='2' for x in values)
            assert len({(x['id'],x['ms']) for x in values})==840
            slots[i]=values
        for item in read(table/'blocks.csv'):
            if item['block']!=key or item['phase']!='measured':continue
            label=item['id']
            groups=[[x for x in slot if int(x['ms'])>=0 and int(x['id'])==int(label)] for slot in slots.values()]
            assert all(len(g)==int(item['n']) for g in groups)
            assert len({tuple(r['ms'] for r in g) for g in groups})==1
            row=dict(block=key,id=label,remove=removed,order=cfg['order'],heat=item['heat'],valid=item['valid'],n=int(item['n']),sea=sea,shader_left=cfg['base'],shader_right=shader)
            for arm,who in [('A','full'),('B','other')]:
                seq=[g for k,g in zip(cfg['order'],groups) if k==arm]
                assert len(seq)==2
                row[who+'_ms']=mean(float(r['gpu_ms']) for g in seq for r in g)
                row[who+'_skips']=sum(int(r['skip']) for g in seq for r in g)
                near(row[who+'_ms'],item[arm.lower()+'_ms'])
            change=row['other_ms']-row['full_ms']
            near(change,-float(item['gain_ms']))
            row['ms_after_removal_minus_full']=change
            rows.append(row)
            if item['valid']=='1':by[(cfg['pair'],label,item['heat'])].append((cfg['order'],change))
    result=[]
    for r in read(table/'summary.csv'):
        if r['phase']!='measured':continue
        pairs=by[(r['pair'],r['id'],r['heat'])]
        assert len(pairs)==int(r['n'])
        per=[median(x for k,x in pairs if k==o) for o in ('ABBA','BAAB')]
        pooled=median(x for k,x in pairs)
        near(pooled,-float(r['gain_ms']))
        result.append(dict(remove=arms[r['pair']][2],id=r['id'],heat=r['heat'],blocks=len(pairs),ABBA_ms=per[0],BAAB_ms=per[1],orders_equal_ms=mean(per),median_ms=pooled,minimum_ms=min(x for k,x in pairs),maximum_ms=max(x for k,x in pairs),BB_noise_ms=r['noise_max'],threshold_ms=r['threshold_ms']))
    assert len(result)==12
    for row in result:
        if abs(row['orders_equal_ms'])>.5:
            print(row['remove'],row['id'],*[round(row[q],3) for q in ['ABBA_ms','BAAB_ms','median_ms','orders_equal_ms']])
    save_csv(R/'Evidence/Track/RemovalSlots.csv',rows)
    save_csv(R/'Evidence/Track/RemovalCheck.csv',result)
if __name__=='__main__':check()
