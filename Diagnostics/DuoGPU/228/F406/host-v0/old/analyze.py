"""Resolve route-local display loss, queue overlap, and upload telemetry, off device."""
from score3 import *
def detail(name):
    m,f,n,path=data(name)
    fs=build(f,n)
    log=(path.parent/'launch.log').read_text()
    require(log.count('SkyArc A1 Metal hardware RT • 5038538 triangles')==1 and 'Metal submission error' not in log,'changed RT scene')
    zones=[]
    for z,lo,hi in [('full',0,2100),('stable',100,2100),('town',737,960),('dome',860,960),('east',1630,1730)]:
        s=[r for r in fs if lo*10**6<=r[1]<hi*10**6]
        pairs=list(zip(s,s[1:]))
        peak_left,peak_right=max(pairs,key=lambda ab:ab[1][2]-ab[0][2])
        gaps=[(b[2]-a[2])/1e5 for a,b in pairs]
        overlapping=sum(a[6]>b[5] for a,b in pairs)
        zones.append(dict(name=name,zone=z,frames=len(s),display_fps=len(pairs)*sw.HZ/(s[-1][2]-s[0][2]),p50_display=st.median(gaps),maximum=max(gaps),long_serial=peak_left[0],long_t=peak_left[1]/sw.HZ,long_uploads=peak_right[3],long_bytes=peak_right[4],uploads=sum(a[3] for a in s),charged=sum(a[4]for a in s),planar_frames=sum(int(n[a[0]-1]['planar']) for a in s),stream_frames=sum(int(f[a[0]-1]['streaming']) for a in s),overlapping=overlapping,pairs=len(pairs),peak_in_flight=max(int(n[a[0]-1]['in_flight'])for a in s),median_gpu=st.median((a[6]-a[5])/1e5 for a in s),overlap_ms=st.median(max(0,a[6]-b[5])/1e5 for a,b in pairs)))
    return zones
if __name__=='__main__':
    output(P/'results/detailed.csv',(z for name in names for z in detail(name)))
