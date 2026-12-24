from pathlib import Path
p=Path(__file__).resolve().parent
def rewrite(old,new,parts):
 t=(p.parent/'archive/review-E'/old).read_text()
 for a,b in parts:
  assert t.count(a)==1,a
  t=t.replace(a,b)
 (p/(new+'.next')).write_text(t)
 (p/(new+'.next')).replace(p/new)
rewrite('quiescent.py','quiet5.py',[
 ("def now():",'''def test_pcpu():
 a=subprocess.check_output(['/bin/ps','-axo','pcpu=,args='],text=True,errors='replace',env={'LC_ALL':'C'}).splitlines()
 return round(sum(float(x.split(None,1)[0]) for x in a if re.match(r'^\\s*[0-9.]+\\s+\\S*/xcodebuild test-without-building(?: |$)',x)),2)
def now():'''),("time.sleep(1.7 if b else min(1.2,","time.sleep(1.5 if b else min(0.37,"),
 (' p=subprocess.Popen(cmd,',''' rec['load_start']=os.getloadavg()
 rec['testonly_pcpu_start']=test_pcpu()
 rec['sample_period_target']=0.32
 rec['guard_version']='v5'
 rec['max_sample_interval']=0
 rec['timeout_seconds']=720 if rec.get("read") and rec.get("seq") else 300
 p=subprocess.Popen(cmd,'''),
 ("start=time.monotonic();rec", "start=prev=time.monotonic();rec"),
 ('p.wait(timeout=0.85)','p.wait(timeout=rec["sample_period_target"])'),
 ("b=busy();rec['samples']+=1","b=busy();rec['samples']+=1; t=time.monotonic(); rec['max_sample_interval']=max(rec['max_sample_interval'],t-prev); prev=t"),
 ("if time.monotonic()-start>240:","if time.monotonic()-start>rec['timeout_seconds']:"),
 (" rec['nocmp_test_only_end']", " rec['load_end']=os.getloadavg(); rec['testonly_pcpu_end']=test_pcpu()\n rec['nocmp_test_only_end']")
])
rewrite('run4.py','run5.py',[
 ('import quiescent as qc','import quiet5 as qc'),
 (" if 'MAC_RULE' in v:assert v['MAC_RULE'] in ('set','cleanfb')", """ assert tag not in ('Bc','Bcn','Wc','Wcn','e_Bc','e_Bcn','e_Wc','e_Wcn','DW')
 if 'MAC_RULE' in v:assert v['MAC_RULE']=='set'"""),
 ("  assert all((k in src)==(period==0) for k in ('g.sun.w','g.climate.x','g.atmosphere.x')),(period,str(p))", """  import runpy
  chain=runpy.run_path(str(M/'jobs/E1/r3/chain.py'))
  failure=chain['fault'](src,period,chain['L'].load())
  assert not failure,(p,period,failure)"""),
 (" and x['planar']=='true' for x in a)", """ and (x['planar']=='true' or (seq and x['planar']=='false' and not binary.startswith('x'))) for x in a)
 rec['without_planar']=[int(x['serial']) for x in o if x['planar']=='false']"""),
 ("  assert manifest.read_bytes()", """  mm=rows(r/'multi.csv')
  assert len(mm)==22*len(a)
  keys={int(h['slot']) for h in mm if int(h['slot'])}
  active={int(h['slot']) for h in mm if int(h['slot']) and h['role']!='warm' and int(h['indices']) and int(h['draws'])}
  assert keys==set(range(1,1+len(manifest.read_text().splitlines()))) and active==keys,(name,keys,active)
  rec['active_slots']=sorted(active)
  assert manifest.read_bytes()"""),
 ("  assert sum(int(x['active_draws']) for x in b)>0 or 'east' in name","  assert sum(int(x['active_draws']) for x in b if x['role']!='warm')>0,name"),
 (" if rec['peak_heat']>=2:raise RuntimeError('thermal')",""),
 (" rec.update(complete=True);save()", """ if rec['peak_heat']>=2:
  rec.update(complete=False,rejected='thermal'); save()
  raise RuntimeError('thermal')
 rec.update(complete=True);save()"""),
 ("  for i,tag in enumerate(args.tags,args.start):","""  plan=M/'logs'/(args.batch+'-plan.json')
  items=dict(tags=args.tags,binary=args.binary,read=args.read,period=args.period,sequence=args.seq,points=pts,executable=sha(M/'archive'/args.binary),driver=sha(__file__),guard=sha(qc.__file__))
  if not plan.exists():
   assert args.start==1
   with plan.open('x') as f:json.dump(items,f)
  else:
   copy=json.loads(plan.read_text())
   assert copy==dict(items,tags=copy['tags']) and args.tags==copy['tags'][args.start-1:]
  for i,tag in enumerate(args.tags,args.start):""")
])
for name,driver in (('seq.sh','run3'),('seqx.sh','run4')):
 rewrite(name,name,[(driver+'.py','run5.py')])
rewrite('seqcheck.py','seqcheck.py',[("str(M/'jobs/E2/r1/check_sequence.py')","str(M/('jobs/E1/x2/check.py' if v['binary'].startswith('x') else 'jobs/E2/r1/check_sequence.py'))")])
rewrite('audit.py','audit.py',[
 (" b=[]\n for p", " b=[];attempts=collections.defaultdict(list)\n for p"),
 ("  if not d.get('complete'):continue", """  attempts[int(m.group(2))].append((m.group(3),d.get('complete',False),bool(d.get('overlap'))))
  if not d.get('complete'):continue"""),
 (" if not b:return []", """ plan=M/'logs'/(name+'-plan.json')
 if not b:
  assert not attempts and not plan.exists(),(name,'no successful result')
  return []
 assert sorted(attempts)==list(range(1,len(b)+1)),(name,'missing arm',list(attempts))
 assert [d['i'] for d in b]==list(range(1,len(b)+1)),(name,'duplicate or absent arm')
 if plan.exists():
  req=json.loads(plan.read_text())
  assert req['tags']==[d['tag'] for d in b]
  assert all((d['exe_sha'],d['driver'],d['guard'],d['period'],d['read'],d['seq'],d['poses'])==(req['executable'],req['driver'],req['guard'],req['period'],req['read'],req['sequence'],req['points']) for d in b),name
 for d in b:
  assert all(t==d['tag'] and (complete or overlap) for t,complete,overlap in attempts[d['i']]),(name,d['i'],'unaccounted attempt',attempts[d['i']])
  assert d['peak_heat']==max(max(int(x['heat']),int(x.get('heat_before',0))) for x in d['o']),d['name']
  if d['env'].get('MAC_MULTI'):
   slots=rows(d['root']/'multi.csv')
   all_slots=set(range(1,1+len((d['root']/'multi-plan.tsv').read_text().splitlines())))
   active={int(x['slot']) for x in slots if int(x['slot']) and x['role']!='warm' and int(x['draws']) and int(x['indices'])}
   assert active and (active==all_slots or (d['seq'] and d['read'])),(d['name'],active,all_slots)""")
])
rewrite('comparisons.sh','comparisons.sh',[('t2x[01]) cmp=(XD:X1','t2x[01]) cmp=(XC:XD XD:X1')])
