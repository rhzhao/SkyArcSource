from equal import *
raw=read(B/'data/repeat.csv');assign=[]
assert len(raw)==112
for m in ('native','balanced'):
 for group_name,ns in list(banks())[:6]:
    a=[r for r in raw if r['mode']==m and r['id'] in ns]
    t={k:sum(int(r[k]) for r in a) for k in ('first_gt8','second_gt8','self188_gt8','self192_gt8','both_gt8','stable_gt8','stable_gt32')}
    assign.append(dict(mode=m,subset=group_name,shots=len(a),pixels=len(a)*2853*2007,**t))
    if group_name=='same-sun':print(m,t)
save('repeat-summary',assign)
same=read(B/'data/self.csv')
for v,m in itertools.product(vers,modes):
 p=[r for r in same if r['build']==str(v) and r['mode']==m]
 print(v,m,'self equal frames',sum(r['changed']=='0' for r in p),'gt8',sum(int(r['gt8']) for r in p),'peak',max(int(r['peak']) for r in p))
