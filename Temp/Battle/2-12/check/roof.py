import sys,io,contextlib
sys.argv=['x']
with contextlib.redirect_stdout(io.StringIO()): exec(open('/Volumes/SkyArcStorage/Diagnostics/Battle/2-12/edges.py').read())
top=[(id,round(lo,1),round(hi,1),round(stump(id,0)[1],1)) for id,lo,hi in B if hi>stump(id,0)[1]+.01]
print('boxes above the roof',len(top),'by >1 m',sum(t[2]>t[3]+1 for t in top),'starting above roof-0.5',[t for t in top if t[1]>t[3]-.5]); print(sorted(top,key=lambda t:t[3]-t[2])[:8])
