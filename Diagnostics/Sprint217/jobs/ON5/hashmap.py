import json,hashlib,sys
from pathlib import Path
S=Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217/stock')
idx={}
for p in sorted((S/'proof').glob('*/hardware.metal')):
    idx.setdefault(hashlib.sha256(p.read_bytes()).hexdigest(),[]).append(p.parent.name)
for p in [S/'baseline/hardware.metal']:
    if p.exists(): idx.setdefault(hashlib.sha256(p.read_bytes()).hexdigest(),[]).append('stock/baseline')
for r in sorted((S/'run').iterdir()):
    if not (r/'ok').exists(): continue
    j=json.loads((r/'inputs.json').read_text())
    s=j.get('sources',{}).get('hardware.metal');c=j.get('control',{}).get('hardware.metal')
    print(r.name,'| base',j.get('base'),'| src',idx.get(s,[s and s[:8]]),'| ctl',idx.get(c,[c and c[:8]]),'| sea',j.get('left_sea'),j.get('right_sea'),'| bin',j.get('binary','')[:8])
