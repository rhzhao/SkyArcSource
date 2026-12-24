"""Off-device controls for the timing audit and results, using only an in-memory copy of rows."""
from pathlib import Path
import csv,collections,copy,json,sys,hashlib
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import recheck_timing as clock
import results_221 as analyst

def run(root):
    rs=clock.read(root/'runs.csv')
    ids=clock.read(root/'frame-index.csv')
    slow=collections.defaultdict(list)
    for s in clock.read(root/'slowest-second.csv'):slow[s['run']].append(s)
    done=[]
    def fail_if_accepted(label,fn):
        try:fn()
        except (ValueError,ArithmeticError)as e:
            done.append({'control':label,'exception':type(e).__name__,'reason':str(e)[:100]})
        else:raise RuntimeError('Accepted '+label)
    i=next(j for j,x in enumerate(rs) if x['arm']=='F'and x['build']=='221'and x['usable_block']=='True')
    r=rs[i];idx=ids[i];members=slow[r['run']]
    def audit(row=r,d=idx,targets=members):return clock.per_run(root,row,d,targets)
    audit()
    for k,v in {
        'first_visible_from_first_submit_ms':'0','first_command_ms':'0','frames_path':'frames/..','arm':'A',
        'trial_plan':'','rt':'0','heat_run':'-1','power_run':'-1','missing_callbacks':'1','all_worst':'-1',
        'all_start':'-1','all_frames':'1','oldtown_fps':'145','dome_gpu_equal':'500','port_sample_n':'1',
        'dome_sample_n':'0|0|0|0|0|0|0|0|0|0','all_upload_bytes':'-1','all_p95_ms':'0','all_p99_ms':'0',
        'all_longest_ms':'1','all_gpu_ms':'0','all_cpu_p95':'0','all_max_footprint':'0','valid_flight':'False',
        'seal':'wrong','transport':'wireless','selected':'A','lib_sha':'','resources':'','receipt':'dead'
    }.items():
        def f():
            fake=dict(r);fake[k]=v
            audit(fake)
        fail_if_accepted('declared '+k,f)
    fail_if_accepted('missing slow-window member',lambda:audit(targets=members[:-1]))
    fail_if_accepted('different index run',lambda:audit(d=dict(idx,run='other')))
    for name,k,at,v in [('flight.csv','present_s',-1,'0'),('flight.csv','quality',-1,'2'),('flight.csv','weather',-1,'1'),
                        ('flight.csv','gpu_end_s',0,'0'),('flight.csv','thermal',-1,'3'),('flight.csv','low_power',-1,'1'),
                        ('nora.csv','present_seen',-1,'0'),('nora.csv','serial',3,'3'),('nora.csv','gear',-1,'1'),('nora.csv','charged_bytes',0,'999'),
                        ('nora.csv','shot',-1,'1'),('route218.csv','arm',-1,'A'),('route218.csv','library',-1,'99'),('route218.csv','resources',-1,'x')]:
        original=clock.read
        def bad(p):
            vals=original(p)
            if p.name==name:vals[at][k]=v
            return vals
        with patch.object(clock,'read',bad):fail_if_accepted('raw '+name+' '+k,audit)
    for field,new in {'model':'other','content':'x','q':'0','p':'3','stage':'map','rt':'0','dimensions':'0','spatial_fx':'0','selector_count':'2','library':'8','letter':'x','order':'AABB','all_last':'0','first60_frames':'59','city_vs_45':'0','slow_vs_30':'0','origin':'A','selected':'A','candidate':'A','slot':'0','arm':'A','drift':'unknown','missing_callbacks':'1','block_issues':'bad','heat_run':'2|1','trial_plan':'','run':rs[i-1]['run'],'east_sample_n':'0|0|0|0|0|0|0|0|0|0'}.items():
        altered=list(rs);altered[i]={**altered[i],field:new}
        fail_if_accepted('results '+field,lambda:analyst.analyse(altered))
    fail_if_accepted('duplicate take',lambda:analyst.analyse(rs+[r]))
    fail_if_accepted('missing group member',lambda:analyst.analyse(rs[:i]+rs[i+1:]))
    fail_if_accepted('misplaced order',lambda:analyst.analyse([dict(x,slot='1')if x['block']==r['block']else x for x in rs]))
    # Keep a real incomplete group as recorded. A synthetic missing bin can never supply a zero.
    ab=[dict(x)for x in rs if x['block']==r['block']]
    ab[0].update(dome_sample_n='1|1|1|1|0|1|1|1|1|1',dome_gpu_equal='')
    dz=[x for x in analyst.analyse(ab)['sensitivity']if x['metric']=='dome_gpu_equal']
    if len(dz)!=3 or any(x['gain']!=None or x['net']!=None or x['N']!=None or x['target_complete']for x in dz):raise RuntimeError('missing bin treated as 0')
    print('Rejected',len(done),'controls. Missing bin propagated. Originals unchanged.')
    return dict(sample=r['run'],catalog=clock.hashfile(root/'runs.csv'),code={p:clock.hashfile(Path(__file__).with_name(p)) for p in ['recheck_timing.py','results_221.py','control_checks.py']},missing_bin='unavailable',rejected=done)
if __name__=='__main__':
    ret=run(Path(sys.argv[1]))
    if len(sys.argv)>2:
        with Path(sys.argv[2]).open('x')as f:json.dump(ret,f,indent=2)
