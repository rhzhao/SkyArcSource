"""Every stored post image of the same F route, by run: which frames leave the majority picture, and who does it.
Reads files only. python3 -B history.py -> history.csv, history.json"""
import collections, csv, hashlib, json, re
from math import comb
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
H = Path(__file__).resolve().parent; M = H.parents[2]/'maclab'
SKIP = re.compile(r'(-hlp|-copy|-true|-fc|-tile|-p1a|-p1b|-split|-N)$|^x1r|^x2-|^x3|^xscene|^blind|^test01|^fmobile')
NAME = re.compile(r'^(\d{3})-(\d{4})\.bgra$'); rows = []
for r in sorted(M.iterdir()):
    if not r.is_dir() or SKIP.search(r.name) or not (r/'platform.txt').exists(): continue
    kind = r.name[-1] if re.search(r'-[BCD]$', r.name) else 'F'
    for p in sorted(r.glob('*.bgra')):
        m = NAME.match(p.name)
        if m: rows.append([r.name, kind, int(m[1]), int(m[2]), p])
with ThreadPoolExecutor(6) as ex:
    for r, h in zip(rows, ex.map(lambda r: hashlib.sha256(r[4].read_bytes()).hexdigest(), rows)): r[4] = h
by = collections.defaultdict(collections.Counter)
for r in rows: by[r[2]][r[4]] += 1
out = []
for r in rows:
    top, n = by[r[2]].most_common(1)[0]; r += [int(r[4] != top), n, sum(by[r[2]].values())]
    if r[5]: out.append(r)
csv.writer(open(H/'history.csv','w')).writerows([['run','kind','frame','rep','sha256','leaves_majority','majority_count','images_of_frame']]+rows)
tot, bad = collections.Counter(r[1] for r in rows), collections.Counter(r[1] for r in out)
sig = collections.Counter((r[2], r[4]) for r in out)
def fisher(a, n, b, m):                                   # one-sided: at least a of n when a+b events fall on n+m images
    k = a+b; return sum(comb(n,i)*comb(m,k-i) for i in range(a, min(n,k)+1))/comb(n+m,k)
nd = tot['D']; rest = sum(tot[k] for k in 'FBC'); br = sum(bad[k] for k in 'FBC')
runs = {k: sorted({r[0] for r in rows if r[1]==k}) for k in tot}
j = dict(images=dict(tot), left_majority=dict(bad), rate={k: round(bad[k]/tot[k],5) for k in tot}, p_D_not_worse_than_FBC=round(fisher(bad['D'],nd,br,rest),4),
    p_after_first_seen_run_removed=None, same_deviant_picture_twice=[k for k, v in sig.items() if v > 1], runs=runs, events=[r[:4]+[r[4][:12]] for r in out])
rest_rows = [r for r in rows if r[0] != 'xmotion01-D']     # 550 prompted the inquiry, so also count without that run
a = sum(r[5] for r in rest_rows if r[1]=='D'); n = sum(r[1]=='D' for r in rest_rows); j['p_after_first_seen_run_removed'] = round(fisher(a,n,br,rest),4)
ln = collections.Counter(r[0] for r in rows); L = lambda k, lo, hi: [sum(r[1] in k and lo <= ln[r[0]] < hi for r in rows), sum(r[5] for r in rows if r[1] in k and lo <= ln[r[0]] < hi)]
j['long_sequences_90_or_more'] = dict(FBC=L('FBC',90,999), D=L('D',90,999)); j['short_sequences'] = dict(FBC=L('FBC',0,90), D=L('D',0,90))
(q, e), (n9, a9) = j['long_sequences_90_or_more']['FBC'], j['long_sequences_90_or_more']['D']; j['p_long_only'] = round(fisher(a9, n9, e, q), 4)
j['frames_needed_for_95pct_chance_of_one_event'] = {k: next(n for n in range(1,9999) if 1-(1-bad[k]/tot[k])**n >= .95) for k in ('F','D')}
(H/'history.json').write_text(json.dumps(j, indent=1)+'\n'); print(json.dumps({k:v for k,v in j.items() if k!='runs'}, indent=None)); print({k: v for k, v in runs.items()})
