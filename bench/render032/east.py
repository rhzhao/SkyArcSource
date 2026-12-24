"""Orig event instrument. Fixed real images plus off-clock East window, no timings."""
from common import *
import argparse,collections
def rollup(input_paths,output_file):
 rr=[]
 keys='visible emitted city_issued city_first_hit rechecked changed_id valid_surface accepted_city terrain_issued aircraft_hit city_displaced winner_miss winner_aircraft winner_city winner_terrain positive zero_on_ray nested_sky'.split()
 for p in input_paths:
  data=rows(p);require(data,'empty ledger')
  times=sorted(set(int(r['serial']) for r in data))
  tag='east' if len(times)==30 else ('nora' if len(times)==5 else 'survey')
  require(len(times) in (30,5,1) and(len(times)!=30 or times==list(range(550,580))) and len(set(r['run'] for r in data))==1,'serial coverage')
  for name,selected in ([(tag,data),('e085',[r for r in data if r['serial']=='565'])] if tag=='east' else ([(tag+'-'+str(k), [r for r in data if int(r['serial'])==k]) for k in times])):
   lane=collections.defaultdict(list)
   for r in selected:
    require(int(r['emitted'])==sum(int(r['winner_'+w]) for w in ['city','terrain','aircraft','miss']),'sum does not close')
    lane[(r['group'],r['code'])].append(r)
   for (g,c),group in lane.items():
    require(len(group)==len(set(r['serial'] for r in selected)),'duplicate lane')
    counts={k:sum(int(r[k]) for r in group) for k in keys}
    meta=group[0]
    rr.append(dict(period=meta['period'],quality=meta['quality'],run=meta['run'],library=meta['library_sha256'],window=name,group=g,code=c,frames=len(group),**counts,terrain_pct=round(100*counts['winner_terrain']/counts['emitted'],5) if counts['emitted'] else None,source=str(p),sha=sha(p)))
  for t in times:
   sub=[r for r in data if int(r['serial'])==t and r['code']!='all']
   require(sum(int(r['visible']) for r in sub)==int(sub[0]['w'])*int(sub[0]['h']),'visible count')
 output(output_file,rr)
 for r in rr:
  if r['group']=='curtain' and r['code']=='all' and r['window'] in ('e085','east','survey-1'):print(*[r[k] for k in 'period window emitted city_first_hit changed_id city_displaced winner_city winner_terrain terrain_pct'.split()])
if __name__=='__main__':
 base=D/'images/b219'
 rollup([base/'east/full1-match1.csv',base/'east/full0-match1.csv',base/'surveyGP-1.csv',base/'surveyGP-d0-02.csv'],base/'east-219.csv')
