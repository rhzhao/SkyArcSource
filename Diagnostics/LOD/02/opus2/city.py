import numpy as np,csv,sys
def load(p):
    r=list(csv.reader(open(p))); h=r[0]; return h,r[1:]
for n in sys.argv[1:]:
    h,r=load(f'out/city-{n}.csv'); c={k:i for i,k in enumerate(h)}
    for sun in ('day','dusk'):
        q=[x for x in r if x[c['sun']]==sun]
        px=np.array([float(x[c['false_px']]) for x in q]); m2=np.array([float(x[c['false_m2']]) for x in q]); lo=np.array([float(x[c['lit_loss_px']]) for x in q]); f=np.array([float(x[c['foreign']]) for x in q])
        print(f"{n:5} {sun:4} parts {len(q):6} false m2 {m2.sum():9.0f} px sum {px.sum():9.0f}  parts with >=9px {(px>=9).sum():5} >=25 {(px>=25).sum():5} >=64 {(px>=64).sum():4} >=200 {(px>=200).sum():4} max {px.max():7.0f} | light lost >=9 {(lo>=9).sum():4} >=25 {(lo>=25).sum():4} | of >=25px mainly a removed part's shadow {((px>=25)&(f>.5)).sum()}")
