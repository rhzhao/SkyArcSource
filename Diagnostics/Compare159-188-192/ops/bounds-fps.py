"""If an experimental full-resolution run drops presentation callbacks, bracket rather than fill them in."""
from equal import *
def extract():
 main=[]
 for label in ('full','full2'):
    raw=D/'raw/159/native'/label/'timing/data'
    if not (raw/'flight.csv').exists():continue
    rs=[r for r in flight(raw) if r['t']>=0]
    assert all(r['interrupted']==0 and r['quality']==2 and r['fx']==0 and r['rt']==1 and r['w']==2853 and r['h']==2007 and r['status']==4 for r in rs)
    gr=group(rs)
    assert list(gr)==ids
    for tag,ns in list(banks())[:7]+[('leg-'+i,[i]) for i in ids]:
      gaps=absent=uncertain=0;dt=0.;skip=False
      for i in ns:
        rows=gr[i];times=[r['present_s'] for r in rows if r['present_s']>0]
        if rows[0]['present_s']<=0 or rows[-1]['present_s']<=0:skip=True;break
        assert all(x<y for x,y in zip(times,times[1:]))
        gaps+=len(times)-1;absent+=len(rows)-len(times)
        dt+=times[-1]-times[0]
      if skip:continue
      main.append(dict(run=label,subset=tag,shots=len(ns),seconds=dt,presented_intervals=gaps,missing=absent,gap_lower_fps=gaps/dt,gap_upper_fps=(gaps+absent)/dt,raw_sha256=hashlib.sha256((raw/'flight.csv').read_bytes()).hexdigest()))
 save('matched-bound',main)
 for i in main:
    if i['subset'] in ['all','same-sun']:print(i['run'],i['subset'],i['missing'],round(i['gap_lower_fps'],3),round(i['gap_upper_fps'],3))
extract()
