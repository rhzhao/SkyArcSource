"""Retest and group-specific consistency counts. The main pass is always separate."""
from pathlib import Path
import equal as e, csv,json
B=e.B;D=e.D
def run():
    tables={name:[] for name in ['runs','legs','tracks','poses','passes','performance','stages','switches','mach']}
    for m in ('native','balanced'):
        tag='closing2' if m=='native' else 'closing'
        if not (D/'raw/192'/m/tag/'timing/valid.json').is_file():continue
        e.control('closing',192,m,{'photos':'repeat','stages':'closing','timing':tag})
        for name in tables:
            src=B/'data'/('closing-'+name+'.csv')
            if src.exists():tables[name].extend(e.read(src))
    for name,data in tables.items():e.save('closing-'+name,data)
    first=e.read(B/'data/performance.csv')
    changes=[]
    labels=['all','same-sun','1','2','3','4','city']
    for m in ('native','balanced'):
        for group in labels:
            records=[x for x in first if x['mode']==m and x['subset']==group]
            ref={int(x['build']):float(x['fps']) for x in records}
            close=next((float(x['fps']) for x in tables['performance'] if x['mode']==m and x['subset']==group),None)
            if close is None:continue
            changes.append(dict(mode=m,subset=group,first=ref[192],closing=close,repeat_delta_pct=(close/ref[192]-1)*100,
                v188=ref[188],v159=ref[159],vs188_low_pct=(min(close,ref[192])/ref[188]-1)*100,vs188_high_pct=(max(close,ref[192])/ref[188]-1)*100,
                vs159_low_pct=(min(close,ref[192])/ref[159]-1)*100,vs159_high_pct=(max(close,ref[192])/ref[159]-1)*100))
    e.save('closing-check',changes)
if __name__=='__main__':run()
