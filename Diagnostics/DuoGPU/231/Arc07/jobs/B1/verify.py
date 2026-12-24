"""Cross-check final tables and links, no archive writes, compilation, app, or device calls."""
from evidence import *
from control import writecsv
TC=ROOT/'toolchain2'
def check():
    counts={}
    links=0
    for doc in (ROOT/'report.md',TC/'README.md'):
        for ref in re.findall(r'\]\(([^)]+)\)',doc.read_text()):
            need((doc.parent/ref).exists(),('missing link',str(doc),ref))
            links+=1
    counts['links']=links
    historical=js(ROOT/'result/checks.json')
    need(historical['source']==digest(ROOT/'evidence.py'),'old replay script drift')
    for name,h in historical['hashes'].items():
        for d in ('result','replay'):digest(ROOT/d/name,h)
    parents=manifest(ROOT/'result/archive.sha256')
    for p,h in parents.items():digest(p,h)
    counts['archive_files']=len(parents)
    for x,y in [('control','replay_control'),('mirror_checked','replay_mirror')]:
        checks=js(ROOT/x/'checks.json')
        for f,h in checks['outputs'].items():
            digest(ROOT/x/f,h);digest(ROOT/y/f,h)
        counts[x+'_identical_outputs']=len(checks['outputs'])
    for source in rows(ROOT/'result/host_230_comparison.csv'):
        need(source['b225']==source['b230'],'host mismatch')
    a=js(TC/'analysis/checks.json')
    for f,h in a['outputs'].items():digest(TC/'analysis'/f,h)
    digest(TC/'inspect_air.py',a['source'])
    for f,k in [('inputs.json','inputs'),('compile.json','compile'),('ios24/compile.json','ios24')]:
        digest(TC/'batch'/f,a[k])
    pins=js(TC/'batch/inputs.json')
    for r in pins:digest(TC/'batch'/r['copy'],r['sha256'])
    # Retain the host and input provenance as frozen. Later f231 edits never replace an archive.
    counts['input_pins']=len(pins)
    profiles=rows(TC/'analysis/profiles.csv')
    for record in profiles:
        base=TC/'batch'/record['profile']
        name=record['arm']+'.'+record['season']
        digest(base/(name+'.air'),record['sha_air'])
        digest(base/(name+'.ll'),record['sha_text'])
        digest(TC/'batch/input'/(name+'.metal'),record['sha_msl'])
    counts['profiles']=len(profiles)
    r=rows(TC/'verify/verify.csv')
    need(len(r)==9 and all(u['canonical_equal']==u['definitions'] for u in r),'canonical AIR mismatch')
    counts['direct_definitions']=sum(int(u['definitions']) for u in r)
    need(counts['direct_definitions']==1866 and len(js(TC/'verify/selftest.json'))==9,'AIR selftest')
    need(len(rows(TC/'paths/paths.csv'))==808,'path cases')
    r=rows(TC/'groups/groups.csv')
    need(len(r)==6 and all(u['sample_local_plus_two_noise_helpers']=='50' and u['tonemap_calls_plus_copies']=='16' for u in r),'local comparison')
    entry={(r['arm'],r['season']):r for r in rows(TC/'analysis/entry.csv') if r['entry']=='facade_fs'}
    need([int(entry[a,'daylight']['ops']) for a in ('A','FS','F','FK','FTW','FRQ')]==[12882,12990,13067,1,12712,11745],'IR table')
    need([int(entry[a,'clear_dusk']['ops']) for a in ('A','FS','F')]==[12649,12757,12828],'IR table dusk')
    print(json.dumps(counts))
def grid():
    bins=rows(ROOT/'result/timing_bins.csv')
    result=[]
    for window in ('old','pre_dome','dome','east','away'):
        xs=[u for u in bins if u['window']==window]
        for stratum,sel in [('all',xs),('complete_100ms',[r for r in xs if r['bin_ms']=='100']),('quiet',[r for r in xs if r['all_quiet']=='True'])]:
            if not sel:continue
            r=dict(window=window,stratum=stratum,n=len(sel),upload_equivalent=sum(r['upload_equivalent']=='True' for r in sel))
            for key in ('a_minus_f_ms','pair1_ms','pair2_ms'):
                values=[float(q[key]) for q in sel]
                r[key]=round(MED(values),9)
                r[key+'_positive']=sum(v>0 for v in values)
            result.append(r)
    return result
if __name__=='__main__':
    out=ROOT/'flight_grid.csv'
    check()
    items=grid()
    if not out.exists():writecsv(out,items)
    need(rows(out)==[{k:str(v) for k,v in r.items()} for r in items],'grid drift')
    print('OK')
