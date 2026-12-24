"""Link sealed offline visibility predictions to independently measured contrast, without rendering."""
from common import *
from statistics import median
def main(label,seal=False):
 source=D/'jobs/05/Pole221/C04/evidence'; samples=D/'images/b221/tierReview1/pole.csv'
 require(sha(samples)==load(samples.parent/'proof.json')['outputs'][samples.name],'measured data changed')
 tracks=rows(samples);table=[]; summaries=[]
 for period in ('Day','Dusk'):
  geo=load(source/f'pole_{period.lower()}.json')
  require(len(geo['rows'])==24,'geometry rows')
  for r in geo['rows']:
   i=int(r['frame']);k=r['mode']
   arr=[a for a in tracks if a['period']==period and int(a['idx'])==i and a['side']==k]
   require(len(arr)==1 and 0<=float(r['eye_err_m'])<float('inf') and abs(float(r['t'])-i/30)<.00001,'pose')
   a=arr[0];expected={'K':(1,[1536,1081]),'L':(2,[2853,2007])}
   require((int(a['q']),r['grid'])==expected[k]and a['same_load']=='True','profile or streaming')
   require(r['covered_centres']>=r['visible_centres']>=0,'coverage')
   table.append(dict(period=period,index=i,serial=i+61,light='04/pole464461-464465',side=k,tier=a['q'],grid='x'.join(map(str,r['grid'])),
    projected_width=r['pole_width_grid_px'],centres=r['covered_centres'],visible=r['visible_centres'],eye_error=r['eye_err_m'],within_reported_1mm=float(r['eye_err_m'])<=.001,contrast=float(a['contrast']),run=a['run'],file=a['file']))
 for x in table:
  if x['index'] in (491,495,501,504):require(x['within_reported_1mm'],'flagged camera out of range')
 require(len({(g['index'],g['side'],g['period'])for g in table})==len(table)==48,'duplicate')
 anchors=(491,495,501,504)
 for p in ('Day','Dusk'):
  for side in ('K','L'):
   for group,frames in [('flagged',anchors),('adjacent',tuple(k+j for k in anchors for j in (-1,1)))]:
    arr=[r for r in table if r['period']==p and r['side']==side and r['index']in frames]
    require(len(arr)==len(frames),'completeness')
    item=dict(period=p,side=side,group=group,frames=len(arr))
    for key in ('centres','visible','contrast'):
     a=[x[key]for x in arr]
     for name,fn in [('min',min),('median',median),('max',max)]:item[key+'_'+name]=round(fn(a),4)
    summaries.append(item)
 print([(a['index'],a['centres'],a['visible'],a['contrast']) for a in table if a['period']=='Day' and a['side']=='K'])
 print([(a['side'],a['group'],a['contrast_median'],a['centres_min'],a['centres_max'])for a in summaries])
 if seal:
  d=D/'images/b221'/slug(label);d.mkdir()
  output(d/'joint.csv',table);output(d/'summary.csv',summaries)
  put(d/'proof.json',dict(at=now(),inputs={str(v.relative_to(D)):sha(v)for v in [source/'pole_day.json',source/'pole_dusk.json',samples,source.parent/'report.md',D/'reviews/Q4-disclose.md']},results=tree(d),script=sha(Path(__file__))))
if __name__=='__main__':main(sys.argv[1],sys.argv[2:]==['--seal'])
