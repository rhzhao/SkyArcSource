from pathlib import Path
import hashlib,sys
assert __debug__ and sys.dont_write_bytecode
w=Path(__file__).resolve().parent
o=(w.parent/'n6final/localize.py').read_text()
assert hashlib.sha256(o.encode()).hexdigest()=='9f1a94e691d09ff7d37e22a7eb0c78bc7be3a0289b8725e6ef5114e13df3697f'
def change(a,b):
 global o
 assert o.count(a)==1,a
 o=o.replace(a,b)
change("A/'n6final-locate'", "A/'loc6v2'")
change('for k in sorted(stream):', '''def reference(keys):
 # A run's main and post must match jointly. No per-channel mixing.
 assert set(keys)==set(range(4))
 counts=collections.Counter(keys.values())
 keep=[k for k,v in keys.items()if counts[v]>len(keys)//2]
 assert len(keep)>=3,'no strict joint majority'
 return min(keep)
assert reference({3:'x',1:'y',2:'x',0:'x'})==0
assert reference({3:'y',1:'y',2:'y',0:'x'})==1
for bad in [('x','x','y','y'),('a','b','c','d'),('a','a','a'),((1,1),(1,2),(1,2),(2,2))]:
 try: reference(dict(enumerate(bad)))
 except AssertionError: pass
 else: raise AssertionError('invalid majority accepted')
anchors={sn:reference({rep:tuple(stream['n61-F',sn,rep][t]for t in ('main','post'))for rep in range(4)})for sn in (322,575)}
assert anchors=={322:0,575:1}
for k in sorted(stream):''')
change("u=stream[k];ref=stream['n61-F',sn,1];m=meta[k]", "u=stream[k];anchor=('n61-F',sn,anchors[sn]);ref=stream[anchor];m=meta[k]")
change("meta['n61-F',sn,1]['draws']", "meta[anchor]['draws']")
change("images[('n61-F',sn,1),t]", "images[anchor,t]")
change("row=dict(run=r,serial=sn,rep=rep,", "row=dict(run=r,serial=sn,rep=rep,ref_run=anchor[0],ref_rep=anchor[2],")
change("for t in ('main','post'):\n  first=", "assert k1==anchors[sn]\n for t in ('main','post'):\n  first=")
change("dest.mkdir()", """def fit(row):return tuple(row[k]for k in ('main','main_peak','post','post_peak'))
assert len(frames)==20
for row in frames:
 k=key(row)
 assert fit(row)=={('n61-F',322,1):(1,54,9,20),('obs1-F',322,2):(2,1,4,1),('n61-F',575,0):(333,132,1216,113),('i03',575,0):(4,1,12,6)}.get(k,(0,0,0,0)), k
dest.mkdir()""")
with (w/'localize.py').open('x')as f:f.write(o)
