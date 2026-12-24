"""Gate CPU rows against the archived device VO ledger and D1 archive, frame by frame."""
import csv
R='/Volumes/SkyArcStorage/Diagnostics/DuoGPU/'
f={int(r['serial']):r for r in csv.DictReader(open('frames-all.csv'))}
for run in('01-VO-d0q1','02-VO-d1q1'):
    bad=[];n=[0]*4
    for r in csv.DictReader(open(R+f'219/R02/frames/b221/images/voProof/{run}/data/v1.frames.csv')):
        m=f[int(r['serial'])]
        a=[int(r[k])for k in('batches','candidates','tris','candidate_tris')];b=[int(m[k])for k in('vo_batches','vo_candidates','vo_tris','vo_candidate_tris')]
        n=[x+y for x,y in zip(n,a)]
        if a!=b: bad.append((r['serial'],a,b))
    print(run,'device totals',n,'mismatched frames',len(bad),bad[:3])
D=R+'228/F406/jobs/D1/'
bad=[r['serial']for r in csv.DictReader(open(D+'whole.csv')) if r['serial']!='0' and (int(r['triangles']),int(r['draws']))!=(int(f[int(r['serial'])]['tris']),int(f[int(r['serial'])]['draws']))]
print('D1 whole.csv mismatched frames',len(bad))
d1={};
for r in csv.DictReader(open(D+'parent.csv')):
    if r['serial']!='0': d1.setdefault(int(r['serial']),[]).append((r['page'],r['first_index'],r['end_index']))
mine={}
for r in csv.DictReader(open('draws-all.csv')): mine.setdefault(int(r['serial']),[]).append((r['page'],r['first'],r['end']))
print('D1 draw list identical',d1==mine,sum(map(len,mine.values())))
