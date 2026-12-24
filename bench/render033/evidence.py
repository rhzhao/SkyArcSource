"""Independent accounting of 225 library choices, host capacity and 64-word GPU control cases."""
from verify import *
from collections import defaultdict
L=Path(os.environ['L'])
mib=2**20
def capacity(info,log):
    ar,p=info['arm'],info['p']
    if ar in ('L','A'):
        require('S07Budget debit=' not in log,'unexpected debit')
        return {}
    start,remainder=log_one(log,r'SkyArc 07 admitted (.*?) PeakSplit \{ (.*?) \}$')
    split,items=remainder.split(', items: PeakItems { ')
    def nums(row):
        pairs=re.findall(r'\b(\w+): (\d+)',row)
        require(len(dict(pairs))==len(pairs),'duplicate counter')
        return {k:int(v) for k,v in pairs}
    a,i=nums(split),nums(items)
    direction=1-p if ar=='X' else p
    require(start==str(1<<direction)+' triangles=3720158','input count')
    require(set(a)=={'resident','workspace','exclusive','build'},'budget split')
    debit=3720158*36+sum(a.values())
    require(debit==info['debit'] and debit+8*mib<=768*mib,'incorrect reservation')
    raw=log_one(log,r'SkyArc 07 receipt Some\(BuildCharge \{ (.*) \}\)$')
    t=nums(raw)
    for exp in ('direction_day: Some('+str(not direction).lower()+')','frozen: '+str(not direction).lower(),'projection_actual: 0','over: false','complete: true','snapshot: 1, epoch: 1','direct: false','unmeasured: 0'):
        require(exp in raw,'budget receipt '+exp)
    require(i['claimed']==t['claims_actual']==2048 and i['plain_workers']>=t['plain_actual']>0 and t['projection_actual']==t['projection_held']==t['projection_transient']==0,'writer claim')
    require(t['planes_actual']+t['gather_actual']+t['csr_held']==t['scratch_actual'],'scratch total')
    require(t['csr_held']==t['day_held']<=t['day_peak']<=a['exclusive'] and t['csr_held']<=t['csr_peak']<=i['bins'],'bins')
    planes=max(t['planes_peak'],t['planes_actual'])
    gather=max(t['gather_peak'],t['gather_actual'])
    require(planes<=i['planes'] and gather<=i['gather'] and t['dusk_peak']<=i['dusk'],'component overrun')
    peak=planes+gather+t['day_peak']+t['dusk_peak']+t['claims_actual']+t['plain_actual']
    require(peak==t['total_peak']==info['scratch'] and peak<=a['workspace']+a['exclusive']+a['build'],'peak reassembly')
    return dict(built_period=direction,debit_bytes=debit,allowance_bytes=768*mib,headroom_bytes=8*mib,as_input_bytes=3720158*36,**{'reserved_'+k:v for k,v in a.items()},**{'actual_'+k:v for k,v in t.items()},writer_inline_bytes=2048,writer_list_bytes=65536)
def extra(info):
    case=nr/info['folder'];meta=load(case/'run.json')
    log=(case/'launch.log').read_text(errors='replace').split('Duo done rows=')[0]
    require(log_one(log,r'SkyArc A1 Metal hardware RT • (\d+) triangles$')=='5038538','unexpected scene RT')
    require(log_one(log,r'A1 RT detail levels (.*?) · target \d+$')=='[3486334, 142482, 91342, 0, 0] · relief 1318380','detail selection')
    elapsed,units=log_one(log,r'SkyArc A1 • 23 city pages, 12659018 city triangles, 4315648 land triangles, ([0-9.]+)(ms|s) build$')
    scene=float(elapsed)*(1000 if units=='s' else 1)
    ar,p,kind=info['arm'],info['p'],info['mode']
    args=meta['args']
    require(args[:10]==['--quality',str(info['q']),'--duo',kind,'--run',info['run'],'--only-period',str(p),'--experiment219','A'],'wrong argument prefix')
    if ar!='A':require(args[10:14]==['--solar07',['day','dusk'][1-p if ar=='X' else p],'--solar07-budget-mib','10' if ar=='L' else '768'],'solar flags')
    if kind in ('nora','nora-stages'):
        require(len(args)==(10 if ar=='A'else 14) and 'S07GPU' not in log and 'S07Bind' not in log and 'S07Tiles' not in log,'diagnostic timed case')
    rt=rows(case/'data/route218.csv')
    actual=rt[0]['library_origin']
    expected='A' if ar in ('A','L') or (ar=='X' and p==1) else 'S07P' if ar in ('P','C','N','I') else 'S07'
    require(all(v['library_origin']==expected for v in rt),'selected library')
    return dict(folder=info['folder'],run=info['run'],q=info['q'],period=p,arm=ar,mode=kind,heat='|'.join(map(str,info['heat'])),library=rt[0]['library'],selected=actual,source=rt[0]['library_sha256'],selected_flags=info.get('flags',0),rows=info['rows'],scene_ms=scene,solar_ms=info.get('construction_ms'),nora_start_ms=info.get('startup_ms'),gpu_alloc_peak=info['alloc'],process_peak=info.get('process_peak'),end_footprint=info.get('end_footprint'),**capacity(info,log))
def evidence():
    infos=[load(x)for x in sorted(outdir.glob('*.json'))]
    rows_=[extra(i)for i in infos]
    answers=[]
    totals=[]
    for info in infos:
        if 'answers'not in info:continue
        series=info['answers']
        for a in series:answers.append(dict(folder=info['folder'],p=info['p'],arm=info['arm'],**a))
        totals.append(dict(folder=info['folder'],p=info['p'],arm=info['arm'],answer_frames=sum(a['compared']>0 for a in series),**{k:sum(a[k]for a in series)for k in series[0]if k not in ('id','serial')}))
    for p in range(2):
        by={a['arm']:a for a in totals if a['p']==p}
        require(by['C']['any_diff']==by['C']['major_diff']==by['C']['compared']>0,'canary coverage')
        require(by['I']['compared']==by['N']['compared']==0 and by['N']['unavailable']>0,'negative probe')
        cold=[x for x in answers if x['p']==p and x['arm']=='P' and int(x['id'])==[6,20][p]][0]
        require(cold['compared']==by['C']['compared'] and cold['light']+cold['dark']+cold['undecided']+cold['unavailable']==by['N']['unavailable'],'sample denominator')
        require(by['P']['compared']>0 and by['P']['any_diff']==by['P']['major_diff']==by['P']['bad_replay']==0,'answer correctness')
        print(p,by['P']['compared'],by['P']['any_diff'],by['C']['any_diff'],by['P']['answer_frames'],'frames with answers')
    print('accounted',len(rows_),'receipts',sum('debit_bytes'in x for x in rows_))
    return {'device-runs':rows_,'probe-frames':answers,'probe-summary':totals}
if __name__=='__main__':
    outputs=evidence()
    if 'export' in sys.argv:
        for k,v in outputs.items():c.output(L/(k+'.csv'),v)
