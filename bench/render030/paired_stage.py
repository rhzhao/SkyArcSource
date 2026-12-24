"""Secondary pairwise check, not a substitute for the prespecified joint overlap."""
from joint_stats import D, specs, read, save, ranges
from statistics import median,mean
from collections import Counter
def pair(tag):
 root=D/'coupling'/tag
 allrows=read(root/'frames.csv')
 vs=[allrows[i*630:i*630+630] for i in range(len(specs[tag]))]
 pairs={'joint':[(0,1),(7,6),(0,3),(7,4),(0,2),(7,5),(3,2),(4,5),(1,2),(6,5)],
        't12':[(0,1),(3,2),(1,2)],'g3':[(0,1),(3,1),(4,6),(7,6),(0,2),(3,2),(4,5),(7,5),(0,3),(4,7)],
        'dup':[(0,1),(5,4),(0,2),(5,3),(1,2),(4,3)]}['joint' if tag=='fact' else tag]+[(0,len(vs)-1)]
 result=[]
 for i,j in pairs:
  a,b=vs[i],vs[j]
  for win,lo,hi in ranges:
   reasons=Counter(); keep=[]
   for t in range(lo,hi):
    l,r=a[t],b[t]
    assert int(l['frame'])==int(r['frame'])==t
    if l['heat']!=r['heat'] or l['heat'] not in ['0','1']:reasons['thermal']+=1
    elif any(y[x]!='0' for y in (l,r) for x in ['uploads','pending']):reasons['unstable']+=1
    elif any(l[x]!=r[x] for x in ['resident','charged','mirror','skip']):reasons['unequal']+=1
    else:keep.append(t)
   assert sum(reasons.values())+len(keep)==hi-lo
   for m in ['main_ms','gpu_ms']:
    values=[float(a[t][m])-float(b[t][m]) for t in keep]
    result.append(dict(window=win,comparison=tag,a=i,b=j,ref=a[0]['key'],test=b[0]['key'],metric=m,total=hi-lo,n=len(keep),heat_mismatch=reasons['thermal'],streaming=reasons['unstable'],unequal=reasons['unequal'],median_ms=round(median(values),6) if values else '',mean_ms=round(mean(values),6) if values else ''))
 save(root/'pairwise.csv',result)
if __name__=='__main__':
 for tag in specs:
  if (D/'coupling'/tag/'windows.csv').is_file() and not (D/'coupling'/tag/'pairwise.csv').exists():pair(tag)
