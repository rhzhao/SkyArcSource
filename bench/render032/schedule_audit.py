"""Audit actual start/finish intervals of delivered work without reading task bodies."""
from common import *
from collections import defaultdict,Counter
TZ=datetime.timezone(datetime.timedelta(hours=-8))
def clock(v):
 return datetime.datetime.fromisoformat(v.replace('Z','+00:00')).astimezone(TZ)
def stats(final=False):
 root=D/'reviews'; roster=rows(root/'roster.csv')
 history=[r for p in sorted((root/'scheduling').glob('*-clock.csv'))for r in rows(p)]
 # Earlier harvests are retained as receipts; merge identical rows only.
 unique={}
 for v in history:
  key=v['row'],v['ordinal']
  require(key not in unique or unique[key]==v,'inconsistent history')
  unique[key]=v
 history=list(unique.values())
 seen=set();group=defaultdict(list);ev=[];track=defaultdict(set);quota={r['task'] for r in rows(root/'neon-quota.csv')}
 events=[]
 for v in history:
  n=int(v['row']);o=int(v['ordinal'])
  require(1<=n<=len(roster)and(n,o)not in seen,'bad row or duplicate history')
  seen.add((n,o));group[n].append(o)
  z=roster[n-1]
  require((v['round'],v['track'],v['owner'],v['model'])==(z['round'],z['track'],z['id'],z['model']),'link')
  model=v['executedModel']or v['model']
  require(z['speed']=='Standard' and 'carbon'not in model.lower(),'model')
  require(z['model']==model or model==z['model']+'-high','model fallback')
  l,h=clock(v['startedAt']),clock(v['completedAt'])
  require(l<h and clock(v['requestedAt'])<=l,'backwards')
  for t,delta in [(l,1),(h,-1)]:ev.append((t,delta,n,o,model))
  track[v['model']].add(n)
  events.append(dict(**v,scope='blind' if z['track']=='Q' else 'review' if z['model']=='gemini-4-neon' or z['id'].startswith(('N','J')) or z['id'] in ('C06','M4') else 'implementation',
   speed=z['speed'],effort=z['effort'],quota_stop=z['task'] in quota,duration_seconds=round((h-l).total_seconds(),3)))
 require(all(sorted(x)==list(range(1,len(x)+1))for x in group.values()),'partial invocation history')
 missing=[i for i in range(1,len(roster)+1)if i not in group]
 if final:require(not missing,'Missing final work')
 active={};timeline=[];peaks=[]
 for t,delta,n,o,model in sorted(ev):
  if delta<0:require(active.pop(n,None)==(o,model),'unmatched finish')
  else:
   require(n not in active,'overlap on same worker')
   active[n]=(o,model)
  allactive=sorted(active)
  c=Counter(m for _,m in active.values())
  line=dict(pst=t.isoformat(),roster_row=n,ordinal=o,change=delta,active_children=len(active),with_main=len(active)+1,astra=c['gpt-6.3-astra'],fable=c['claude-fable-5-2'],opus=c['claude-opus-5-5'],neon=c['gemini-4-neon-high']+c['gemini-4-neon'])
  timeline.append(line)
  if not peaks or len(active)>peaks[-1]['active_children']:
   peaks.append(dict(**line,active_rows=allactive))
 require(not active,'unfinished')
 report=dict(at=now(),sources={f.name:sha(f)for f in sorted((root/'scheduling').glob('*-clock.csv'))},registered=len(roster),included=len(group),missing_rows=missing,run_count=len(history),
             starts_by_model=Counter(v['model']for v in history),unique_by_model={m:len(o) for m,o in track.items()},
             statuses=Counter(v['status']for v in history),quota_stops=sum(v['quota_stop']for v in events),
             max_child=peaks[-1]['active_children'],max_including_main=peaks[-1]['with_main'],peak=peaks[-1],roles=len({(x['track'],x['id'])for x in roster}))
 return report,events,timeline
if __name__=='__main__':
 final=sys.argv[1]=='final'
 report,events,timeline=stats(final)
 dst=R/'scheduling' if final else D/'rolls'/slug(sys.argv[1]);dst.mkdir()
 output(dst/'work.csv',sorted(events,key=lambda e:e['startedAt']));output(dst/'concurrency.csv',timeline)
 put(dst/'summary.json',report)
 print({k:v for k,v in report.items() if k not in ('sources','peak')},report['peak']['pst'])
