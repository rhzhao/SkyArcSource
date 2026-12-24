"""Collect timings, sealed fixed-trajectory comparisons and numbered originals for the local report."""
from assessment import *
from gallery import frames
from routeprofile import profile
import html, contextlib,io
def export(keys,stage,final=False):
    import evidence,group
    for x in range(4,stage+1):
        with contextlib.redirect_stdout(io.StringIO()):
            evidence.freeze(x)
    pairs=[]
    for t in keys:
        with contextlib.redirect_stdout(io.StringIO()):group.score_group(t)
        pairs.append(oneblock(t))
    assert set(i['stage']for i in pairs)==set(range(4,stage+1))
    timeline=[];pics=[];resources=[];graph=[];flight=[];conditions=[];audit=[];raw=[]
    for k in range(4,stage+1):
        b=k+224
        docs=P/'snapshots'/f'b{b}'
        info=load(P/'device'/f'installed-{b}.json')
        assert info['verified'] and info['build']==b
        spec=load(docs/'spec.json')
        r=load(docs/'audit.json')
        assert spec['build']==b and spec['version']==info['version']
        assert all(sha(P/rel)==sig for rel,sig in load(docs/'allow.json')['reviews'].items())
        raw+=snapshot(k)
        pics+=list(frames(k,True))
        audit.append(dict(build=b,ver=info['version'],at=info['at'],old=info['old'],signed=info['signed_exe'],exe=info['input_exe'],review=info['review'],source=r['source'],ios=sum(l['found']for l in r['ios']['libs'].values()),mac=sum(l['found']for l in r['mac']['libs'].values())))
        for name,arms in spec['libs'].items():
            for arm,sig in arms.items():
                resources.append(dict(build=b,arm=arm,lib=name,sha256=sig,msl=arm in ['A','F'] or name in ['daylight','clear_dusk'],packaged=r['ios']['libs'][arm+'/'+name]['found']))
        for j in ['G1','G2','G3']:
            if final:assert (P/'review'/j/f'R{k}'/'report.md').is_file()
    for d in pairs:
        x,samples=profile(d)
        d['timeline']=x
        timeline.extend(samples)
        for r in d['records']:
            src=load(P/'runs'/r['name']/'data/nora219.json')
            for c in r['cuts']:
                flight.append(dict(tag=d['tag'],stage=d['stage'],build=d['build'],arm=r['arm'],name=r['name'],period=d['period'],quality=1,aircraft='Arc07',heat=d['heat'],power=d['battery'],pre=r['preroll'],**c,town_gpu_ms=r['town_gpu'],town_fps=r['town_fps'],dome_equal_ms=r['dome_equal'],east_equal_ms=r['east_equal'],startup_ms=src['startup_ms'],peak_bytes=src['process_peak_bytes'],source=r['record']))
        for name,v in d['metrics'].items():
            window,measure=name.split('.')
            graph.append(dict(tag=d['tag'],round=d['stage'],period=d['period'],build=d['build'],window=window,measure=measure,control=d['ref'],candidate=d['new'],values_control=' '.join(map(str,v['left'])),values_candidate=' '.join(map(str,v['right'])),**{x:y for x,y in v.items()if x not in ('left','right')}))
        q=load(P/'results'/(d['tag']+'-summary.json'))
        for part in q['pre']['times']:
            start,end=q['pre']['times'][part],q['post']['times'][part]
            conditions.append(dict(tag=d['tag'],build=d['build'],test=part,pre_ms=start,post_ms=end,warning=part in q['meter_drift'],pre_noise=part in q['pre']['inner'],post_noise=part in q['post']['inner'],pre_heat=q['pre']['heat'],post_heat=q['post']['heat'],min_idle_s=min(d['gaps'])))
    data=dict(blocks=pairs,fixed=raw,photos=pics,team=load(P/'team-notes.json'),installs=audit)
    d=OUT if final else P/'tmp'/f'preview-{stage}'
    d.mkdir(exist_ok=True)
    for name,records in [('evidence',audit),('windows',flight),('meters',conditions),('zones',[i for a in pairs for i in a['detail']]),('comparisons',graph),('fixed',raw),('photos',pics),('library',resources),('profile',timeline)]:
        dest=d/(name+'.csv')
        buf=io.StringIO(newline='')
        w=csv.DictWriter(buf,fieldnames=list(records[0]),lineterminator='\n')
        w.writeheader();w.writerows(records)
        content=buf.getvalue().encode('utf-8-sig')
        if final and dest.exists():require(dest.read_bytes()==content,'changed table '+name)
        else:dest.write_bytes(content)
    if final: assert stage==6
    (d/'data.json').write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2))
    print('build data complete',stage,len(pairs),len(pics),len(flight),sum(len(x['records'])for x in pairs))
    return data
if __name__=='__main__': export(sys.argv[2:],int(sys.argv[1]),False)
