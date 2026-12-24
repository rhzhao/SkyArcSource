import os,hashlib,json,csv,itertools
from pathlib import Path
D=Path(os.environ['D']);W=Path(os.environ['W']);root=Path(os.environ['DEL'])
a=Path(os.environ['O'])/'legacy'; b=Path(os.environ['E']); c=Path(os.environ['Y'])/'ship5'
cases=[(159,'159 原始归档',a/'source/SWRT.sha256'),(159,'159.1 航线',a/'159-1.patch'),(159,'159.1 航线变更的文件',a/'159-1.sha256'),(159,'本次采样与等尺寸开关',D/'inputs/159-compare.patch'),(188,'188 发布变更',b/'production.patch'),(188,'188 原始归档',b/'188.sha256'),(192,'192 原始归档',c/'frozen.sha256'),(192,'192 着色器',c/'variants.sha256'),('all','上屏分析脚本',W/'platform/Apple/duo-results.py'),('all','采样调度脚本',D/'ops/capture.py')]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
dest=root/'data/input-digests.csv'
with dest.open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['build','purpose','sha256','path'])
 for v,n,p in cases:
    w.writerow([v,n,sha(p),str(p)])
for r in ['graphics/shaders','graphics/src/world','graphics/assets','assets','maps','crates/world']:
 orig=a/'source'/r; test=D/'src/159'/r
 if not orig.is_dir():continue
 files=[p.relative_to(orig) for p in orig.rglob('*') if p.is_file() and p.name!='.DS_Store']
 assert all((test/f).is_file() and sha(test/f)==sha(orig/f) for f in files)
 print(r,len(files))
