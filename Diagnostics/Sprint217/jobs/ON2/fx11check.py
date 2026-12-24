# ON2 read-only audit of FX11 out/ (stdout only)
import csv, collections, statistics as st
F='/Volumes/SkyArcStorage/Diagnostics/Sprint217/jobs/FX11/out/'
rows=list(csv.DictReader(open(F+'decisions.csv')))
print('decisions',len(rows))
g=collections.Counter(r['group'] for r in rows); print(dict(g))
mis=[r for r in rows if not (r['stock_hidden']==r['mode0']==r['mode1']==r['mode2'])]
print('mismatch stock/mode0/1/2',len(mis)); [print(' ',r) for r in mis[:5]]
print('hidden stock',sum(r['stock_hidden']=='1' for r in rows))
hs=[r for r in rows if r['host_skip_if_recorded']!='-1']
print('host recorded',len(hs),'host!=stock',sum(r['host_skip_if_recorded']!=r['stock_hidden'] for r in hs))
for r in [r for r in hs if r['host_skip_if_recorded']!=r['stock_hidden']][:5]: print('  host diff',r)
print('cutoff inf rows',sum(r['cutoff']=='inf' for r in rows))
b=list(csv.DictReader(open(F+'blocks.csv')))
by=collections.defaultdict(list)
for r in b: by[(r['set'],r['pair'])].append(r)
for k,v in sorted(by.items()):
    d=[(float(x['left_ns'])-float(x['right_ns']))/1e3 for x in v]
    print(k,'n',len(v),'valid',sum(x['valid']=='1' for x in v),'heat',sorted({x['heat'] for x in v}),'L-R us',[round(x,1) for x in d])
