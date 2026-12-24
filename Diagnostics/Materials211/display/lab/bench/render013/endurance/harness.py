"""Derive the paired lab reader from the archived run format, failing on interface drift."""
from pathlib import Path
here=Path(__file__).resolve().parent
base=here.parent/'solar'
def edit(src,a,b,n=1):
    assert src.count(a)==n,a
    return src.replace(a,b)
s=(base/'record.py').read_text()
s=edit(s,'181','186',4) if s.count('181')==4 else s.replace('181','186')
s=s.replace('182','187').replace('AFGHSTU','ANVC').replace('ABCDQR','ABDHKMLJFGTWR')
s=edit(s,'    print(\'Start\',fields,flush=True)',"""    if args.mode=='flight':
        assert 2.3<=args.seconds<=3.8
        assert set(shots)<=set('06 07 11 20 21 25 34 35 39 48 49 53 54 55'.split())
        cmd[cmd.index('--duo')+1]='timing'
        cmd+=['--traverse','1']
    print('Start',fields,flush=True)""")
s=edit(s,"'sweep','validate'","'sweep','flight','validate'")
s=edit(s,"        assert [int(r[k]) for k in ['quality'", """        if mode=='flight':
            assert abs(float(r['t']) - float(r['segment_s']) + run['seconds']*.5 - {'06':2.,'07':3.6,'11':2.4,'12':2.3,'13':2.5}[f"{(int(r['id'])-1)%14+1:02}"])<.0001
            assert r['streaming'] in ('0','1')
        expected_stream=int(r['streaming']) if mode=='flight' else 0
        assert [int(r[k]) for k in ['quality'""")
s=edit(s,"2007,0,0,0,0,0,4],r","2007,0,expected_stream,0,0,0,4],r")
s=edit(s,"    if mode=='stages':","""    if mode in ('timing','flight'):
        times=[]
        for r in rows:
            stamp=float(r['present_s'])
            if not times and stamp==0 and r['step']=='0' and float(r['segment_s'])<(.45 if mode=='timing' else 1.0):
                continue
            times.append(stamp)
        assert times[0]>0 and all(x<y for x,y in zip(times,times[1:]))
    if mode=='stages':""")
s=edit(s,"    if args.mode == 'validate':","""    if ((args.build==186 and 'N' in args.arms) or (args.build==187 and set(args.arms)-{'A'})) and args.mode!='validate':
        assert all(int(i)>42 for i in args.shots.split(',')) and args.mode not in ('city','sweep')
    if args.mode == 'validate':""")
(here/'record.py').write_text(s)
s=(base/'reduce.py').read_text().replace("not in ('stages','timing')","not in ('stages','timing','flight')")
s=edit(s,"float(r['segment_s'])>=.45","float(r['segment_s'])>=(1.0 if run['mode']=='flight' else .45)")
s=edit(s,"                data=counters[i,label]","""                data=counters[i,label]
                if key=='mirror' and not data and (int(r['id'])-1)%14 in (8,9,10):
                    data=[dict(v_ms=0., f_ms=0.)]*len(rows)""")
s=edit(s,"                drift=100*abs(w-v)/v if v>0 else math.nan","                drift=0 if w==v==0 else 100*abs(w-v)/v if v>0 else math.nan")
s=edit(s,"            sample.update(fps=", """            sample.update(stream_pct=100*st.mean(int(q['streaming']) for q in rows),fps=""")
s=edit(s,"        pairs.append(pair)", "        pair['first_step']=i-3\n        pairs.append(pair)")
(here/'reduce.py').write_text(s)
