from equal import *
root=D/'raw/159/balanced/sunset2/timing'
meta=json.loads((root/'valid.json').read_text())
assert meta['ids']==ids[28:42] and meta['sha256']==hashlib.sha256((root/'data/flight.csv').read_bytes()).hexdigest()
def process():
  rec=[]
  for label in ['run1','sunset2']:
    rs=flight(root.parent.parent/label/'timing/data')
    rs=[r for r in rs if r['t']>=0 and r['period']==2]
    assert list(group(rs))==ids[28:42] and route_errors(rs)['p_gt_4m']==0
    for i,g in group(rs).items():
        rec.append(dict(**fields(159,'balanced',i),run=label,**reduce(g)))
    rec.append(dict(**fields(159,'balanced'),id='29-42',slot=3,period='落日',route='all',run=label,**reduce(rs)))
  save('sunset-retest',sorted(rec,key=lambda r:(r['id']=='29-42',r['id'],r['run'])))
  for r in rec:
    if r['id'] in ['39','29-42']: print(*(r[k] for k in ('id','run','fps','worst_1s','p95','longest','gt100','thermal_min','thermal_max')))
if __name__=='__main__':process()
