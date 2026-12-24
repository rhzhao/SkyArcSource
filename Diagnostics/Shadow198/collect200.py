from pathlib import Path
from collections import Counter
import os,csv,hashlib,shutil,statistics,html
d=Path(os.environ['D']); t=d.parents[1]/'Deliveries'/'0.10.23'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
paths=[Path(line.split('  ',1)[1]) for line in (d/'sources.sha256').read_text().splitlines()]
paths += sorted(Path('bench/render023').glob('*.py'))
snap=d/'frozen200'
with (d/'sources-final.sha256').open('w') as f:
 for p in paths:
  dest=snap/p
  if not dest.exists():
   dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest)
  assert digest(p)==digest(dest)
  print(digest(p),'',p,file=f)
with (d/'phone-pairs.csv').open() as f: rows=list(csv.DictReader(f))
assert len(rows)==57
folder={198:'phone',199:'phone199',200:'phone200'}
lines=['# iPhone Duo · 四时段原始帧','', '编号与原航线一致。每组左列是首次提交给显示管线的场景颜色，右列是同位置重画。PNG 均为 2853 × 2007，均衡、硬件光追、MetalFX 后、HUD 前。原始文件均在外置卷。','', '| 编号 | 天气 | Build | 重启序号 | 首帧 | 重画 | RGB 有差异的像素 |', '|---|---|---|---|---|---|---|']
indexed=set()
for r in rows:
 n,w,b,j=r['id'],int(r['weather']),int(r['build']),r['rep']
 val=('晴朗','海雾','阵风')[w]; key=(n,w,b,j)
 assert key not in indexed
 indexed.add(key); p=d/folder[b]/r['run']/'data'; a=p/'warmup'/(n+'.png'); z=p/(n+'.png')
 assert (digest(a),digest(z))==(r['first_sha256'],r['replay_sha256'])
 lines.append(f"| {n} | {val} | {b} | {j} | [{n} 首帧]({a.as_uri()}) | [{n} 重画]({z.as_uri()}) | {r['redraw']} |")
(t/'Images.md').write_text('\n'.join(lines)+'\n')
for path in ['phone-pairs.csv','conditions200.csv','repeat200.csv','sea200.csv','replay200/motion.csv','replay200/cost.csv','replay200/pairs.csv','binaries200.log','sources-final.sha256','tests200.log','pipelines200.log','sim200.err','toolchain.txt']:
 shutil.copy2(d/path,t/'Data'/Path(path).name)
for run in sorted((d/'phone200').glob('city-*/data/results.csv')):
 for name in ['results.csv','flight.csv']:
  shutil.copy2(run.parent/name,t/'Data'/(run.parents[1].name+'-'+name))
print(len(indexed),'unique photo pairs /',len(paths),'sources')
