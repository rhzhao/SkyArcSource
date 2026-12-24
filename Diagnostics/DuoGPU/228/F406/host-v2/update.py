from pathlib import Path
p=Path('group.py')
s=p.read_text()
s=s.replace('from steady_windows import CUTS','''from steady_windows import CUTS
import evidence
from validate228 import source_for
def receipt(name):
    root=P/'runs'/slug(name)
    d=load(root/'spec.json')
    build=d['build']
    snap=prov.snap(build)
    require(sha(snap/'source.sha256')==load(snap/'audit.json')['source'],'certificate manifest')
    p=load(root/'data/nora219.json')
    lib=['daylight','clear_dusk'][d['period']]
    expected=certified(build)['libs'][lib][d['arm']]
    require(p['lab']['resources']=='b7223c8befd5f07a' and p['lab']['libs'][lib]['sha256']==expected,'SHA & world')
    if d['arm']=='F':require(expected==runpy.run_path(str(P/'jobs/E2/independent.py'))['F227'][d['period']+2],'F changed')
    if d['arm'] not in ('A','F'):require(expected!=certified(build)['libs'][lib]['F'],'unmodified new arm')
def last_stamp():
    return max([when(f)for base in ['runs','device'] for f in (P/base).glob('*/after.json')],default=0)
def meter_meta(tag,mode,build,link=None):
    folder,=(P/'device').glob(slug(tag)+'-*')
    m=load(folder/'checked.json')
    v=m['proof']
    require(m['tag']==tag and m['mode']==mode and m['heat'] in (0,1) and v['expected'] and int(v['build'])==build,'meter identity')
    require(all(sha(folder/p)==h for p,h in m['files'].items()),'meter contents')
    x,y=[load(folder/f'{e}.json')for e in ('before','after')]
    require(x['connection']==y['connection'] and x['build']==y['build']==build and (link is None or link==x['connection']),'meter connection')
    begin,end=[when(folder/f'{e}.json')for e in ('before','after')]
    require(begin<=end,'meter order')
    return begin,end,folder
def check_gaps(tag,plan,xs):
    b=plan['build']
    link=xs[0]['connection']
    start,end,begdir=meter_meta(tag+'-begin','quick',b,link)
    start2,end2,enddir=meter_meta(tag+'-end','quick',b,link)
    included={begdir,enddir}
    gaps=[]
    for i,n in enumerate(plan['names']):
        t0,t1,folder=meter_meta('pre-'+n,'cancel',b,link)
        included.update((folder,P/'runs'/n))
        require(t0>=end and t1<=timestamp(n,'before')<=timestamp(n,'after'),'flight order')
        if i:gaps.append(t0-end)
        end=timestamp(n,'after')
    require(end<=start2 and all(g>=180 for g in gaps),'rest or meter sequence')
    prior=0
    for base in ('runs','device'):
        for f in (P/base).glob('*/before.json'):
            if f.parent in included:continue
            if when(f)>end2:continue
            require((f.parent/'after.json').exists() or when(f)<start-180,'unfinished')
            if (f.parent/'after.json').exists():
                t=when(f.parent/'after.json')
                require(t<=start,'other work during flight')
                prior=max(prior,t)
    require(start-prior>=180,'pre-group rest')
    return gaps
def plan_check(plan):
    tag=plan['tag']; path=P/'results'/(slug(tag)+'-intent.json')
    require(sha(path)==load(path.with_suffix('.pin'))['sha'] and plan==load(path),'plan mismatch')
    require(plan['runner']==sha(Path(__file__)) and plan['cert']==sha(prov.snap(plan['build'])/'audit.json'),'version')
''')
s=s.replace("    require(len(e['cuts'])","""    require(int(e['build'])==x['build'] and all(e[k]==x[k] for k in ('rows','period','battery','heat')) and abs(e['town_fps']-x['town_fps'])<0.000001,'E2 metadata')
    require(len(e['cuts'])""")
s=s.replace("    return dict(cuts=cuts","""        else:warn.append('coverage '+k)
    direction=1 if group[0]['arm']=='F' else -1
    for v in [*cuts.values(),zones]:
        for item in v.values():
            item['candidate_minus_F']=item['delta']*direction if len(set(x['arm']for x in group))>1 and all(x['arm']!='A' for x in group) else None
    return dict(cuts=cuts""")
s=s.replace("    for a in set(arms)|{'A','F'}:","""    require(set(arms) in ({'F'},{'A'}) or 'F' in arms,'anchor')
    evidence.snapcheck(build)
    for a in set(arms)|{'A','F'}:
        deltas=[]""")
s=s.replace("            require(y['same'],'image hold')", """            require(y['same'],'image hold')
            require(left['battery'] in ([1],[2],[3]),'power')
            deltas.extend(y['delta'][k]for k in ('town','dome','east','route'))""")
s=s.replace("    names=[slug", """        if a!='A':
            require(not all(d<0 for d in deltas),'all conditions slower')
            if (P/f'R{k}/hold.json').is_file():require(a not in load(P/f'R{k}/hold.json')['held'],'held')
    names=[slug""")
s=s.replace("    names,arms=plan","    plan_check(plan)\n    names,arms=plan")
s=s.replace("        r=flight.one(n)","        receipt(n)\n        r=flight.one(n)")
s=s.replace("    a=summarize(xs)","    gaps=check_gaps(tag,plan,xs)\n    a=summarize(xs)")
s=s.replace("        put(P/'results'/(tag+'-intent.json'),plan)","""        ip=P/'results'/(tag+'-intent.json')
        put(ip,plan)
        put(ip.with_suffix('.pin'),dict(sha=sha(ip)))
        plan_check(plan)""")
s=s.replace("            prior=max([when(f)for f in (P/'runs').glob('*/after.json') if load(f.parent/'spec.json')['kind']=='nora'],default=0)","            prior=last_stamp()")
s=s.replace("            x=flight.one(name)","            receipt(name)\n            x=flight.one(name)")
p.write_text(s)
