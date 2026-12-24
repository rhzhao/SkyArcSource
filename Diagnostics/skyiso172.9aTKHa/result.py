from pathlib import Path
import os,csv,sys,statistics
t=Path(os.environ['t'])
p=Path('reports/isolation172')
sys.path.insert(0,str(p/'tools'))
from matrix import labels,codes
from tables import delta,between,balanced,view
a,b=balanced('stages'),balanced('timing')
lines=['|单项实验|主片元 Δ ms|上屏 Δ FPS|P95 ms，前 → 后|最慢一秒，前 → 后|',
       '|---|---:|---:|---:|---:|']
for k in 'ACDGEFBNKLMOPH':
    r=b[k]
    lines.append('|'+codes.get(k,k)+' '+labels[k]+'|'+delta(a[k],'main_f_ms')+'|'+delta(r,'fps')+'|'+between(r,'p95_ms','.1f')+'|'+between(r,'worst_1s','.1f')+'|')
lines.extend(['','主片元 Δ 为实验减 A，负值省时。FPS 的正值表示更快。最慢一秒为多次实测的中位数，可含小数。每组都使用自己的前后基线。表内各项存在依赖，**收益不可相加**。主顶点、倒影顶点与片元、热态分组和每个机位的绝对毫秒数见[分项表](TABLES.md)与[交互对照](index.html)。',''])
(t/'data').write_text('\n'.join(lines))
