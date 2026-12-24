"""Whole flight. tour.py run..."""
import csv,os,sys,statistics as st,collections
L=os.environ['L']
def q(v,p): v=sorted(v); return v[min(len(v)-1,int(p*len(v)))]
for run in sys.argv[1:]:
    g=collections.defaultdict(list)
    for r in csv.DictReader(open(f'{L}/runs/{run}/tour.csv')): g[(r['cond'],r['arm'])].append(r)
    for (c,a),v in g.items():
        b=g[(c,'today')]; f=lambda k,x=v:[float(i[k]) for i in x]
        d=[float(x['gpu_ms'])-float(y['gpu_ms']) for x,y in zip(v,b)]
        t=f('main_tris'); step=[abs(y/x-1) for x,y in zip(f('tolerance'),f('tolerance')[1:]) if x]
        print(f"{run} {c:16s} {a:6s} n={len(v)} gpu p50 {st.median(f('gpu_ms')):.2f} p95 {q(f('gpu_ms'),.95):.2f} p99 {q(f('gpu_ms'),.99):.2f} | diff p50 {st.median(d):+.2f} mean {st.mean(d):+.2f} | main M p50 {st.median(t)/1e6:.2f} p95 {q(t,.95)/1e6:.2f} max {max(t)/1e6:.2f} mirror p50 {st.median(f('mirror_tris'))/1e6:.2f} | tol {min(f('tolerance')):.2f}-{max(f('tolerance')):.2f}")
