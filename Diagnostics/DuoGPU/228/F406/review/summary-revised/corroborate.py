"""Review the offline deliverable against raw observations. Zero external connections."""
from render import *
from statistics import mean,median
import math,re
def close(x,y):
    require(math.isclose(x,y,abs_tol=.00002),f'different {x} and {y}')
def verify(folder,final):
    from PIL import Image
    from audit_gaps import history
    from thermal_record import audit
    import csv
    def csv_in(part):
        with (folder/(part+'.csv')).open(encoding='utf-8-sig')as f:return list(csv.DictReader(f))
    data=load(folder/'data.json')
    scripts=(folder/'index.html').read_text()
    payload=json.loads(re.search(r'<script id="payload" type="application/json">(.*?)</script>',scripts,re.S)[1])
    require(all(data[k]==payload[k]for k in data),'embedded data')
    path=folder/'report.md'
    texts=path.read_text()
    links=re.findall(r'\]\((/Volumes/[^)]+)\)',texts)
    if final:
        for y in links:require(Path(y).is_file(),y)
        require(payload['ordinary'] and len(data['installs'])==3,'closure')
    gaps=history([x['tag']for x in data['blocks']])
    require(len(gaps)==len(data['blocks'])*4,'gap count')
    shots=csv_in('photos')
    require([x['file']for x in shots]==[p['file']for p in data['photos']],'image key order')
    require(len(shots)==len(set(x['file']for x in shots)),'duplicate files')
    require([str(Path(q).name) for q in links if q.endswith('.png')]==[x['file']for x in shots],'md preview order')
    if final:require(set(x['file']for x in shots)=={p.name for p in (folder/'originals').glob('*.png')},'image set')
    for t in shots:
        f=OUT/'originals'/t['file'];src=Path(t['original'])
        require(t['file']==t['number']+'-'+t['arm']+'.png' and sha(f)==t['sha256']==sha(src),'original')
        if final:
            with Image.open(f)as im:
                require(im.size==(2853,2007)and im.mode=='RGBA','format')
                im.verify()
    for entry in data['installs']:audit(entry['build']-224)
    counts=0; windows=csv_in('windows')
    comps=csv_in('comparisons')
    require(len(windows)==len(gaps)*4,'cut count')
    for block in data['blocks']:
        tag=block['tag']
        seq=block['order']
        require(seq==seq[::-1] and len(seq)==4,'order')
        ref=[0,3] if block['ref']==seq[0] else [1,2]
        new=sorted(set(range(4))-set(ref))
        for i,t in enumerate(block['records']):
            name=t['name']
            require(seq[i]==t['arm'] and t['heat']==[block['heat']] and t['battery']==[block['battery']],'temperature or battery')
            flight=rows(P/'runs'/name/'data/flight.csv')
            route=rows(P/'runs'/name/'data/route218.csv')
            nora=rows(P/'runs'/name/'data/nora.csv')
            require(len(flight)==len(route)==len(nora)==t['rows'],'frames')
            require(all(q['aircraft']=='Arc07' and q['shot']=='0' for q in nora),'aircraft')
            require(all(q['actual']==q['requested']==q['library_origin']==seq[i] and q['library_sha256']==t['sha'] for q in route),'route binding')
            old=[r for r in flight if 7.37<=float(r['t'])<9.60]
            local=median((float(r['gpu_end_s'])-float(r['gpu_start_s']))*1000 for r in old)
            close(local,t['town_gpu'])
            for cut in [0,500,1000,2000]:
                w,=[x for x in windows if x['name']==name and int(x['cut_ms'])==cut]
                group=[r for r in flight if float(r['t'])>=cut/1000]
                pts=[int(r['present_s'].replace('.','').ljust(len(r['present_s'].split('.')[0])+8,'0')) for r in group]
                assert all(q>0 for q in pts)
                require(len(group)==int(w['frames']),'cut size')
                close((len(pts)-1)*10**8/(pts[-1]-pts[0]),float(w['fps']))
                gaps_ms=sorted((b-a)/10**5 for a,b in zip(pts,pts[1:]))
                assert min(gaps_ms)>0
                for key,p in [('p95_ms',.95),('p99_ms',.99)]:
                    theta=(len(gaps_ms)-1)*p;idx=int(theta)
                    close(gaps_ms[idx]+(theta-idx)*(gaps_ms[idx+1]-gaps_ms[idx]),float(w[key]))
                j=0;bucket=[]
                for k,start in enumerate(pts):
                    if start+10**8>pts[-1]:break
                    while j+1<len(pts)and pts[j+1]<=start+10**8:j+=1
                    bucket.append(j-k)
                require(min(bucket)==int(w['worst']),'worst full second')
                counts+=1
        for key,val in block['metrics'].items():
            area,k=key.split('.')
            def value(i):
                r=block['records'][i]
                if area=='zones':return r[k]
                return next(t[k]for t in r['cuts']if t['cut_ms']==int(area))
            x,y=mean(value(i) for i in ref),mean(value(i)for i in new)
            close(x,val['ref']);close(y,val['new']);close(y-x,val['delta'])
            q,=[r for r in comps if r['tag']==tag and r['window']==area and r['measure']==k]
            require(q['control']==block['ref']and q['candidate']==block['new'],'arm label')
            for v in ['ref','new','delta','better','relative','abs_delta','abs_relative']:
                if val[v] is None:require(q[v]=='','empty metric')
                else:close(val[v],float(q[v]))
            if k in ['uploads','charged_bytes']or block['kind']=='same_code':require(val['better'] is None and val['relative']is None,'interpretation')
    print('PASS',len(links),'links',len(shots),'originals',len(gaps),'rests',counts,'cuts',len(comps),'pairs')
if __name__=='__main__':
    a=sys.argv[1]
    verify(OUT if a=='final' else P/'tmp'/('preview-'+a),a=='final')
