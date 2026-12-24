"""Collect timings, sealed fixed-trajectory comparisons and numbered originals for the local report."""
from assessment import *
from gallery import frames
from routeprofile import profile
import html, contextlib,io
def export(keys,stage,final=False):
    import evidence,group,audit_gaps,image_review,disposition
    require(len(keys)==len(set(keys))>0,'duplicate block')
    d=OUT if final else P/'tmp'/f'preview-{stage}'
    d.mkdir(parents=True,exist_ok=True)
    if final:audit_gaps.closed_events()
    allgaps=audit_gaps.history(keys)
    counts=[];aliases={};overlaps=[]
    for x in range(4,stage+1):
        with contextlib.redirect_stdout(io.StringIO()):
            evidence.freeze(x)
    pairs=[]
    for t in keys:
        with contextlib.redirect_stdout(io.StringIO()):group.score_group(t)
        block=oneblock(t)
        check_pictures(block)
        block['first_idle']=next(x['gap_sec'] for x in allgaps if x['group']==t and x['take']==1)
        block['required']=next(x['required_sec'] for x in allgaps if x['group']==t)
        pairs.append(block)
    unmatched={}
    for t in range(4,stage+1):
        if any(b['stage']==t for b in pairs):continue
        decision=load(P/f'R{t}/no-score.json')
        docs=sorted(P.glob(f'R{t}/rejected/*-group.json'))
        require(decision['round']==t and decision['build']==224+t and decision['why'] and docs and decision['attempts']=={f.name:sha(f)for f in docs},'missing or invalid decision')
        require(not any(load(m)['valid'] for m in (P/'results').glob('*-summary.json') if load(m)['plan']['build']==t+224),'cannot hide valid group')
        unmatched[str(t)]=decision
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
        counts+=image_review.check(k)
        for csvpath in sorted((P/f'R{k}').glob('overlap-*.csv')):
            overlaps.append(dict(file=str(csvpath),rows=rows(csvpath)))
        for q in frames(k,final):
            q['identical_to']=aliases.get(q['sha256'])
            aliases.setdefault(q['sha256'],q['file'])
            if not final:
                import subprocess
                copy=d/'originals'/q['file']
                copy.parent.mkdir(parents=True,exist_ok=True)
                if not copy.exists():subprocess.run(['cp','-c',q['original'],str(copy)],check=True)
                require(sha(copy)==q['sha256'],'preview originals')
            pics.append(q)
        audit.append(dict(build=b,ver=info['version'],at=info['at'],old=info['old'],signed=info['signed_exe'],exe=info['input_exe'],review=info['review'],source=r['source'],ios=sum(l['found']for l in r['ios']['libs'].values()),mac=sum(l['found']for l in r['mac']['libs'].values())))
        for name,arms in spec['libs'].items():
            for arm,sig in arms.items():
                resources.append(dict(build=b,arm=arm,lib=name,sha256=sig,msl=arm in ['A','F'] or name in ['daylight','clear_dusk'],packaged=r['ios']['libs'][arm+'/'+name]['found']))
        for j in ['G1','G2','G3']:
            if final:assert (P/'review'/j/f'R{k}'/'report.md').is_file()
    for pair in pairs:
        x,samples=profile(pair)
        pair['timeline']=x
        timeline.extend(samples)
        for r in pair['records']:
            src=load(P/'runs'/r['name']/'data/nora219.json')
            for c in r['cuts']:
                flight.append(dict(tag=pair['tag'],stage=pair['stage'],build=pair['build'],arm=r['arm'],name=r['name'],period=pair['period'],quality=1,aircraft='Arc07',connection=pair['link'],heat=pair['heat'],power=pair['battery'],pre=r['preroll'],**c,town_gpu_ms=r['town_gpu'],town_fps=r['town_fps'],dome_equal_ms=r['dome_equal'],east_equal_ms=r['east_equal'],startup_ms=src['startup_ms'],peak_bytes=src['process_peak_bytes'],source=r['record']))
        for name,v in pair['metrics'].items():
            window,measure=name.split('.')
            graph.append(dict(tag=pair['tag'],kind=pair['kind'],round=pair['stage'],period=pair['period'],build=pair['build'],window=window,measure=measure,control=pair['ref'],candidate=pair['new'],values_control=' '.join(map(str,v['left'])),values_candidate=' '.join(map(str,v['right'])),**{x:y for x,y in v.items()if x not in ('left','right')}))
        q=load(P/'results'/(pair['tag']+'-summary.json'))
        for part in q['pre']['times']:
            start,end=q['pre']['times'][part],q['post']['times'][part]
            conditions.append(dict(tag=pair['tag'],build=pair['build'],test=part,pre_ms=start,post_ms=end,warning=part in q['meter_drift'],pre_noise=part in q['pre']['inner'],post_noise=part in q['post']['inner'],pre_heat=q['pre']['heat'],post_heat=q['post']['heat'],first_idle_s=pair['first_idle'],min_idle_s=min([pair['first_idle']]+pair['gaps']),required_s=pair['required']))
    excluded=disposition.excluded(stage)
    keep,skip=disposition.coverage(stage,keys,excluded)
    from earlier import history_card
    from flight_profile import zones
    subzones=[r for tag in keys for r in zones(tag)]
    data=dict(subzones=subzones,unmatched=unmatched,historical=history_card() if stage>=5 else None,excluded=excluded,kept_captures=keep,excluded_captures=skip,gaps=allgaps,unique_pictures=len(aliases),pixels=counts,overlaps=overlaps,blocks=pairs,fixed=raw,photos=pics,team=load(P/'team-notes.json'),installs=audit)
    for name,records in [('subzones',subzones),('excluded',excluded),('cooldowns',allgaps),('sameness',counts),('evidence',audit),('windows',flight),('meters',conditions),('zones',[i for a in pairs for i in a['detail']]),('comparisons',graph),('fixed',raw),('photos',pics),('library',resources),('profile',timeline)]:
        dest=d/(name+'.csv')
        buf=io.StringIO(newline='')
        w=csv.DictWriter(buf,fieldnames=list(records[0]),lineterminator='\n')
        w.writeheader();w.writerows(records)
        content=buf.getvalue().encode('utf-8-sig')
        if final and dest.exists():require(dest.read_bytes()==content,'changed table '+name)
        else:dest.write_bytes(content)
    if final: assert stage==6
    for source in [P/'brief.txt']:
        target=d/source.name
        if final and target.exists():require(target.read_bytes()==source.read_bytes(),'changed brief')
        else:target.write_bytes(source.read_bytes())
    (d/'data.json').write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2))
    print('build data complete',stage,len(pairs),len(pics),len(flight),sum(len(x['records'])for x in pairs))
    return data
if __name__=='__main__':
    final=sys.argv[1]=='final'
    export(sys.argv[2:],6 if final else int(sys.argv[1]),final)
