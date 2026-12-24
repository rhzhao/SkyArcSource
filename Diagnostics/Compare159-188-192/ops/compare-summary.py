from draft import *
data=[]
for k in primary+retest:
 branch=[]
 for g in ('all','same-sun','1','2','3','4','city'):
  t=getrow(k,g)
  branch.append([round(float(t[kk]),8) for kk in ('fps','p95','worst_1s','gpu_gap_med_ms')]+[t['low_shots']])
 data.append([int(k[0]),k[1],k[2],branch])
if finish:assert closing and len(data)==8
template=(D/'ops/show.html').read_text()
page=template.replace('/*METRICS*/[]',json.dumps(data,separators=(',',':')))
out=(B/'chart.html' if finish else D/'tmp/chart-draft.html')
out.write_text(page)
print(out)
