"""O3 第三步：热态码能不能代表性能状态。按间隔与热态码列出同一实现的老城/全程 FPS，并看热态跳变前后逐段比值。"""
import csv, statistics as st
from pathlib import Path
from collections import defaultdict
P = '/Volumes/SkyArcStorage/Temp/Review1221/O3/'
F = [r for r in csv.DictReader(open(P + 'flights.csv'))]
F.sort(key=lambda r: float(r['start']))
prev = None
for r in F:
    r['gap'] = float(r['start']) - prev - 23 if prev else None   # 每趟 23 秒航程；近似上一趟结束到本趟开始
    prev = float(r['start'])
print('## 白天均衡 A，按热态码列去首秒 FPS 与老城 GPU 跨度')
for arm in 'AF':
    g = defaultdict(list)
    for r in F:
        if r['arm'] == arm and r['p'] == '0' and r['q'] == '1': g[r['heats']].append(r)
    for h, v in sorted(g.items()):
        a = [float(x['cut1_fps']) for x in v]; b = [float(x['town_gpu']) for x in v]
        print(f"{arm} 热态 {h:4s} 趟数{len(v):2d} 去首秒 FPS {min(a):.2f}–{max(a):.2f} 中位{st.median(a):.2f}  老城 GPU {min(b):.1f}–{max(b):.1f} 中位{st.median(b):.1f}")
print('\n## 冷却类批次逐趟（间隔=上趟起飞后 23 s 到本趟起飞）')
for r in F:
    if r['batch'] in ('B225-227', 'B228', 'B229', 'B230', 'B231'):
        print(r['run'][:22].ljust(22), r['arm'].ljust(14), 'gap %6.0f s' % r['gap'], 'heat', r['heats'].ljust(4), 'pw', r['powers'], 'town %.2f ms %.2f fps' % (float(r['town_gpu']), float(r['town_fps'])), 'cut1 %.2f' % float(r['cut1_fps']))
D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU')
def prof(p):
    g = defaultdict(list)
    for a in csv.DictReader(open(p / 'data/flight.csv')):
        g[int(float(a['t']) // 2)].append((float(a['gpu_end_s']) - float(a['gpu_start_s'])) * 1000)
    return {k: st.median(v) for k, v in g.items() if len(v) > 5}
R8, R1, R7 = D / '228/F406/runs', D / '231/Arc07/runs', D / '227/OldTown/runs'
base = {'F': [R8 / 'five4-1-F', R8 / 'five4-4-F', R8 / 'four1-1-F', R8 / 'four1-4-F', R8 / 'six2-1-F', R8 / 'six2-4-F', R1 / '02-f', R1 / '09-f', R7 / 'r3-2F', R7 / 'r3-3F'], 'A': [R8 / 'five4-2-A', R8 / 'five4-3-A', R7 / 'r3-1A', R7 / 'r3-4A']}
ref = {}
for a, v in base.items():
    q = [prof(p) for p in v]; ref[a] = {k: st.median(x[k] for x in q if k in x) for k in q[0]}
print('\n## 冷机（热态 0 起飞）逐 2 秒段 GPU 跨度 ÷ 同实现热态 1 的中位')
for n, a in [(R8 / 'five1-1-F', 'F'), (R8 / 'five2-1-F', 'F'), (R8 / 'five2-2-A', 'A'), (R8 / 'five2-3-A', 'A'), (R8 / 'five3-1-F', 'F'), (R8 / 'six1-1-F', 'F'), (R1 / '01-f', 'F')]:
    q = prof(n); print(n.name.ljust(12), ' '.join(f"{2*k:+d}s:{q[k]/ref[a][k]:.2f}" for k in sorted(q) if k in ref[a]))
