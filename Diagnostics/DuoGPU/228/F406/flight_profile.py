"""Secondary analysis only. Keep every flight row in every official result."""
from collect import *
from pairs import oneblock
from statistics import median
import score
def zones(tag):
    b=oneblock(tag)
    for t in b['records']:
        folder=P/'runs'/t['name']/'data'
        ns=rows(folder/'nora.csv')
        fs=rows(folder/'flight.csv')
        require(len(ns)==len(fs)==t['rows'],'rows')
        for window,start,end in [('approach',7.37,8.60),('dome',8.60,9.60),('east',16.30,17.30)]:
            obs=[(u,r)for u,r in zip(ns,fs) if start<=float(r['t'])<end]
            times=[score.tick(r['present_s'])for u,r in obs]
            gpu=[(score.tick(r['gpu_end_s'])-score.tick(r['gpu_start_s']))/1e5 for u,r in obs]
            assert len(gpu)>=2 and all(y>x>0 for x,y in zip(times,times[1:]))
            up=[r['t']+'s × '+u['uploads'] for u,r in obs if int(u['uploads'])]
            yield dict(tag=tag,build=t['build'],name=t['name'],arm=t['arm'],zone=window,start=start,end=end,frames=len(obs),fps=(len(times)-1)*score.HZ/(times[-1]-times[0]),gpu_p50_ms=median(gpu),uploads=sum(int(u['uploads']) for u,r in obs),bytes=sum(int(u['charged_bytes'])for u,r in obs),instants=' / '.join(up))
if __name__=='__main__':
    for tag in sys.argv[1:]:
        for r in zones(tag):print(r['name'],r['zone'],round(r['fps'],3),round(r['gpu_p50_ms'],3),r['uploads'],r['bytes'],r['instants'])
