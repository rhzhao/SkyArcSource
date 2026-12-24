import os,csv,hashlib,shutil,json
from pathlib import Path
from statistics import median
d=Path(os.environ['D']); t=d.parents[1]/'Deliveries'/'0.10.23'; data=t/'Data'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def rows(path):
 with path.open() as f:return list(csv.DictReader(f))
for f in ['conditions200-order.csv','repeat200-order.csv','sea200-order.csv','finalchecks.log','phone200/tour.log','phone200/final-version.txt','phone200/verified.csv','phone200/second.log','phone200/install.log','replay200/ab/raw.csv','dev.log']:
 shutil.copy2(d/f,data/Path(f).name)
for n in ['198','199','200']:
 shutil.copy2(d/('phone' if n=='198' else 'phone'+n)/'check.csv',data/f'phone{n}.csv')
p=Path('bench/render023/verify.py')
if sha(d/'frozen200'/p)!=sha(p):
 shutil.copy2(d/'frozen200'/p,d/'verify-before-order.py')
 shutil.copy2(p,d/'frozen200'/p)
p=Path('bench/render023/score.py')
text=p.read_text().replace("def timing(root, batches):","def timing(root, batches, candidate=198):").replace("w.writerow('id thermal version197_ms version198_ms extra_ms control_max_ms valid reverse controls'.split())","w.writerow(f'id thermal version197_ms version{candidate}_ms extra_ms control_max_ms valid reverse controls'.split())").replace("    args = p.parse_args()","    p.add_argument('--candidate', type=int, default=198)\n    args = p.parse_args()").replace("timing(args.root, args.batches)","timing(args.root, args.batches, args.candidate)")
if text!=p.read_text() and '--candidate' not in p.read_text():
 p.write_text(text)
 shutil.copy2(p,d/'frozen200'/p)
runs=sorted((d/'phone200').glob('city-*/data/results.csv'))
assert len(runs)==2
stats=[]
for run in runs:
 a=rows(run)
 assert [r['id'] for r in a if r['id'].isdigit()]==['06','07','20','21','34','35','48','49']
 assert all(r['missing']==r['bad_gpu']==r['skipped']=='0' for r in a)
 stats.append({r['period']:float(r['fps']) for r in a if r['id']=='city'})
print(stats)
bars=[]
for title in ['白天','黄昏','暮光','夜间']:
 g=''.join(f'<div class="line"><div class="track"><div class="bar b{i}" style="width:{s[title]/60*100:.2f}%"></div></div><b>{s[title]:.2f}</b></div>' for i,s in enumerate(stats))
 bars.append(f'<div class="row"><strong>{title}</strong><div>{g}</div></div>')
doc="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><style>
*{box-sizing:border-box}body{margin:0;color:var(--foreground,#22303c);font:14px/1.55 system-ui,sans-serif}
main{width:100%}header,footer{display:flex;align-items:center;flex-wrap:wrap;gap:4px 16px}header{font-size:13px;padding-bottom:10px}header span{display:inline-flex;align-items:center;gap:5px}
i{width:9px;height:9px;border-radius:2px}.b0{background:var(--chart-2,#ba7531)}.b1{background:var(--chart-1,#147b9c)}
.row{display:grid;grid-template-columns:45px 1fr;align-items:center;padding:8px 0;border-top:1px solid var(--border,#d0d4db)}
.line{display:grid;grid-template-columns:1fr 54px;align-items:center;font-variant-numeric:tabular-nums;text-align:right;font-size:13px}
.track{height:9px;background:var(--secondary,#eff2f5);border-radius:3px}.bar{height:9px;border-radius:3px}strong{font-weight:550}
footer{font-size:12px;color:var(--muted-foreground,#687680);padding-top:7px;border-top:1px solid var(--border,#d0d4db)}
</style><main><header><span><i class="b0"></i>连续测试后</span><span><i class="b1"></i>静置 125 秒后</span><span>均帧 · FPS</span></header>"""+''.join(bars)+"""<footer>iPhone Duo · Build 200 · 均衡档硬件光追 · 两趟均为热状态 2<br>每时段包含住宅与高楼两段，横条满格为 60 FPS。</footer></main></html>"""
(t/'City.html').write_text(doc)
