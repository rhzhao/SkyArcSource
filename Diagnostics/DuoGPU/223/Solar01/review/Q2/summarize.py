import csv,collections,math
a=list(csv.DictReader(open('records.csv')))
assert len(a)==278 and all(r['a_verified']==r['b_verified']=='1' and r['alpha_changed']=='0' and (int(r['rgb_changed'])==0)==(r['same_file']=='1') for r in a)
def pair(r):return (r['a_sha256'],r['b_sha256'])
for i in [97,98,99,100,101,*range(139,167)]:
 r=a[i-1];print(i, [t['number'] for t in a if pair(t)==pair(r)], [t['number'] for t in a if pair(t)==pair(r)[::-1]],r['bbox'],r['a_peak'],r['b_peak'])
for start,end in [(1,278),(97,100),(101,101),(139,152),(153,166),(195,208),(209,222)]:
 g=a[start-1:end];su=lambda name:sum(int(r[name]) for r in g)
 print(start,end,len(g)-su('same_file'),su('pixels'),su('rgba_changed'),100*su('rgba_changed')/su('pixels'),su('ge2'),su('ge8'),su('ge32'),su('sumAbsRGB')/(3*su('pixels')),math.sqrt(su('sumSqRGB')/(3*su('pixels'))))
print('q2',[r['number'] for r in a if r['quality']=='2'])
print('period 1', [r['number'] for r in a if r['period']=='1'][:24])
print('distinct',len(set(pair(r) for r in a if r['same_file']=='0')))
