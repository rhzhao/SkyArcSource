"""Make the local chart from the same per-condition estimates as the report."""
from pathlib import Path
from collections import Counter
import os,sys,json,math
from score225 import L,run,rows,require,Z,H,stamp
def normalize(table):
    records=[]
    bins=Counter((x['quality'],x['period'],x['cut_ms']) for x in table)
    for row in table:
        q,p,cut=[int(row[k])for k in ('quality','period','cut_ms')]
        ref=dict(cut=cut,q=q,p=p,tests=int(row['tests']),nulls=int(row['nulls']),warnings=int(row['warning_blocks']))
        if bins[(row['quality'],row['period'],row['cut_ms'])]>1:ref.update(variant='热'+str(row['heat'])+' 电'+str(row['power']))
        for k in ['fps','p99_ms','p95_ms','worst']:
            a,b,n=[row[f'{tag}_{k}'] for tag in ('A','S','N')]
            a,b=float(a),float(b)
            n=None if n is None or n=='' or str(row['noise_orders'])!='True' else float(n)
            require(a>0 and b>0 and (n==None or n>=0),'chart values')
            require(abs((b-a if k in ['fps','worst'] else a-b)-float(row['improve_'+k]))<1e-8,'chart sign')
            ref[k]=[a,b,n]
        records.append(ref)
    return records
def markup(table):
    body=(Z/'flights-template.html').read_text()
    require(body.count('@@RESULTS@@')==1 and all(s not in body for s in ['src=','http:','https:','fetch(','eval(']),'template')
    data=normalize(table)
    require(sorted({z['cut']for z in data})==[0,500,1000,2000],'chart scope')
    blob=json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    content=body.replace('@@RESULTS@@',blob)
    result='<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>iPhone Duo · 太阳阴影 07</title></head><body>'+content+'</body></html>'
    require(len(result.encode())<10**6 and '<' not in blob and '\\n'not in result and '\\"'not in result,'embedded data')
    return result
if __name__=='__main__':
    if 'export' in sys.argv:
        table=rows(L/'overview.csv')
        document=markup(table)
        require(document==markup(run()['overview']),'different data')
        require({(int(v['quality']),int(v['period'])) for v in table}=={(1,0),(1,1),(2,0),(2,1)},'missing conditions')
        path=L/'summary.html'
    else:
        path=H/'tests'/('flight-display-'+stamp()+'.html')
        document=markup(run()['overview'])
    with path.open('x')as f:f.write(document)
    print(path)
