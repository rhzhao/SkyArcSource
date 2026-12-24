from audit import *
pairs=list(csv.DictReader(open('pairs.csv')))
groups=defaultdict(list)
for r in pairs:
 groups[tuple(r[k] for k in list(rows[0])[2:])].append(r)
def edge(a):
 y=(a[:,:,0].astype(np.int16)*2+a[:,:,1].astype(np.int16)*5+a[:,:,2]+4)//8
 g=np.zeros_like(y)
 g[:,:-1]=np.abs(np.diff(y,axis=1))
 g[:-1]=np.maximum(g[:-1],np.abs(np.diff(y,axis=0)))
 return g
def near(g):
 mask=g>=16
 pad=np.pad(mask,2)
 h,w=mask.shape
 mid=np.logical_or.reduce([pad[:,i:i+w] for i in range(5)])
 return np.logical_or.reduce([mid[i:i+h] for i in range(5)])
def runs(mask):
 r=np.flatnonzero(np.diff(np.pad(mask,((0,0),(1,1))).ravel()))
 return np.max(r[1::2]-r[::2],initial=0)
def inspect(v):
 hashes=defaultdict(list)
 for r in v:
  for c in 'ab':hashes[r[c+'_rgba_sha256']].append(r['number']+c)
 assert len(hashes)<=2
 meta=dict(first=v[0]['number'],scene=v[0]['scene'],period=v[0]['period'],quality=v[0]['quality'],t=v[0]['t'],count=len(v),classes=len(hashes),members1=' '.join(list(hashes.values())[0]),members2='',pairs_diff=' '.join(r['number'] for r in v if int(r['changed'])))
 if len(hashes)==1:return meta,None
 meta['members2']=' '.join(list(hashes.values())[1])
 r=next(r for r in v if int(r['changed']))
 a,b=[load(r[c+'_file'])[2] for c in 'ab']
 d=np.abs(np.subtract(a,b,dtype=np.int16)).max(axis=2)
 ga,gb=edge(a),edge(b)
 am=(ga>=32)&~near(gb);bm=(gb>=32)&~near(ga)
 return meta,dict(number=r['number'],scene=r['scene'],period=r['period'],same_pair_numbers=meta['pairs_diff'],a_edges=np.count_nonzero(ga>=32),a_unmatched=am.sum(),b_edges=np.count_nonzero(gb>=32),b_unmatched=bm.sum(),gt16_max_run_x=runs(d>16),gt16_max_run_y=runs((d>16).T))
with ThreadPoolExecutor(3) as pool: outs=list(pool.map(inspect,groups.values()))
write('repeats.csv',[o[0] for o in outs])
write('edges.csv',sorted([o[1] for o in outs if o[1]],key=lambda x:int(x['number'])))
print(Counter((len(v),len(set(x[c+'_rgba_sha256'] for x in v for c in 'ab'))) for v in groups.values()))
print(Path('edges.csv').read_text())
