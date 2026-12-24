"""Paired medians. times.py run [key] ; key = arm or rays"""
import csv,sys,collections,random,statistics as st
rows=list(csv.DictReader(open(f'runs/{sys.argv[1]}/time.csv'))); key=sys.argv[2] if len(sys.argv)>2 else 'arm'
g=collections.defaultdict(dict)
for r in rows: g[(r['serial'],r[key])][int(r['rep'])]=r
random.seed(1)
print('serial',key,'gpu_ms','diff_ms','[95%]','ratio','encode_ms','tris','mirror')
base='today'
for (s,a),v in g.items():
    x=[float(r['gpu_ms']) for r in v.values()]; b=g[(s,base)]
    d=[float(v[i]['gpu_ms'])-float(b[i]['gpu_ms']) for i in v]
    bs=sorted(st.median(random.choices(d,k=len(d))) for _ in range(2000))
    r=next(iter(v.values()))
    print(s,a,f"{st.median(x):.2f}",f"{st.median(d):+.2f}",f"[{bs[50]:+.2f},{bs[1949]:+.2f}]",f"{st.median(x)/st.median([float(q['gpu_ms']) for q in b.values()]):.3f}",f"{st.median(float(q['encode_ms']) for q in v.values()):.2f}",r['ray_triangles'] if key=='rays' else r['main_tris'],r['mirror_tris'])
