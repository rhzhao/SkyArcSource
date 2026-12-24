import csv,sys,glob,os,statistics as S
P='/Volumes/SkyArcStorage/Diagnostics/Sprint217/phone217'
def load(f): return list(csv.DictReader(open(f)))
def win(rows,a,b):
    r=[x for x in rows if a<=float(x['t'])<b]
    d=[(float(r[i+1]['present_s'])-float(r[i]['present_s']))*1000 for i in range(len(r)-1)]
    return len(r),d
def worst(rows):
    p=[float(x['present_s']) for x in rows if float(x['t'])>=0]
    best=None
    for i,a in enumerate(p):
        if a+1>p[-1]: break
        n=sum(1 for q in p[i+1:] if q<=a+1)
        best=n if best is None else min(best,n)
    return best
print('# shock slots: dir mode/mist heat-set formalFPS shockFPS gpu_med_shock worst')
for d in sorted(glob.glob(P+'/shock-217-*')):
    rows=load(d+'/data/flight.csv'); f=[x for x in rows if float(x['t'])>=0]
    n,dd=win(rows,0,99); n2,ds=win(rows,7.8,9.1)
    g=[ (float(x['gpu_end_s'])-float(x['gpu_start_s']))*1000 for x in rows if 7.8<=float(x['t'])<9.1]
    print(os.path.basename(d)[10:], rows[0]['id'], rows[0]['period'], 'mist=%s'%sorted({x['mist_test'] for x in f}), 'heat=%s'%sorted({x['thermal'] for x in rows}),
      '%.3f'%(len(dd)/sum(dd)*1000), '%.3f'%(len(ds)/sum(ds)*1000), '%.2f'%S.median(g), worst(rows), 'stream%%=%.1f'%(100*sum(x['streaming']=='1' for x in rows if 7.8<=float(x['t'])<9.1)/n2))
