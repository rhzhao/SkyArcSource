"""O3 复算第二步：配对差、同码波动、门槛通过率、检出力。输入 flights.csv 与项目自己的标尺漂移标记。"""
import csv, math, random, statistics as st
from collections import defaultdict
P = '/Volumes/SkyArcStorage/Temp/Review1221/O3/'
F = list(csv.DictReader(open(P + 'flights.csv')))
num = lambda r, k: float(r[k])
B = defaultdict(list)
for r in F:
    if r['batch'] != 'B231': B[(r['batch'], r['block'])].append(r)
M = [('town_gpu', -1), ('town_busy', -1), ('town_fps', 1), ('cut1_fps', 1), ('cut1_busy', -1), ('dome_gpu', -1), ('east_gpu', -1), ('cut1_p99', -1), ('cut1_worst', 1)]
out = []


def pairs(b, k):
    """相邻两趟一对，(1,2)、(3,4)，统一写成 臂2 - 臂1，臂1 = A 或第一个槽位"""
    s = sorted(b, key=lambda r: int(r['slot']))
    return s


print('## 1 每个完整四趟组：A→F')
hdr = 'batch block order heat | ' + ' '.join(k for k, _ in M)
rowsout = []
for key, b in B.items():
    s = sorted(b, key=lambda r: int(r['slot']))
    if len(s) != 4: continue
    arms = [r['arm'] for r in s]
    q = s[0]['q']; p = s[0]['p']
    ups = len({r['town_uploads'] for r in s}) == 1 and len({r['town_bytes'] for r in s}) == 1
    heat_const = all('|' not in r['heats'] for r in s)
    heat_same = heat_const and len({r['heats'] for r in s}) == 1
    power_same = len({r['powers'] for r in s}) == 1
    heat_cool = heat_same and s[0]['heats'] in '01'
    drift = s[0]['drift']
    letters = arms if len(set(arms)) == 2 else (list('ABBA') if s[0]['order'] == 'ABBA' else list('BAAB'))
    base = 'A' if 'A' in letters else 'F'
    new = [x for x in letters if x != base][0]
    rec = dict(batch=key[0], block=key[1], p=p, q=q, arms=''.join(arms) if len(set(arms)) > 1 else arms[0] + '同码', base=base, new=new if len(set(arms)) > 1 else base, heat='/'.join(r['heats'] for r in s), power_same=power_same, heat_same=heat_same, heat_lt2=heat_cool, uploads_same=ups, route_uploads='/'.join(r['full_uploads'] for r in s), drift=drift)
    for k, sg in M:
        v = [num(r, k) for r in s]
        A = [x for x, l in zip(v, letters) if l == base]; N = [x for x, l in zip(v, letters) if l != base]
        gain = (st.fmean(N) - st.fmean(A)) * sg
        pr = [(v[i + 1] - v[i]) * sg * (1 if letters[i] == base else -1) for i in (0, 2)]
        rec[k + '_base'] = st.fmean(A); rec[k + '_new'] = st.fmean(N); rec[k + '_gain'] = gain; rec[k + '_pair1'], rec[k + '_pair2'] = pr
    rowsout.append(rec)
# 标尺：219 的 drift 已在 runs.csv；227-230 从 summary 取
drift2 = {'r3': 'texrand', 'four1': 'alu|narrowCoherent', 'five4': 'texrand', 'six2': ''}
for r in rowsout:
    if r['block'] in drift2: r['drift'] = 'True' if drift2[r['block']] else 'False'
with open(P + 'blocks.csv', 'w', newline='') as f:
    w = csv.DictWriter(f, rowsout[0].keys()); w.writeheader(); w.writerows(rowsout)
for r in rowsout:
    if r['base'] != r['new']:
        print(r['batch'], r['block'], 'p' + r['p'], r['arms'], 'heat', r['heat'], 'up', r['uploads_same'], *[f"{k}:{r[k+'_base']:.2f}→{r[k+'_new']:.2f} ({r[k+'_pair1']:+.2f}/{r[k+'_pair2']:+.2f})" for k in ('town_gpu', 'town_busy', 'town_fps', 'cut1_fps', 'cut1_p99', 'cut1_worst')])

print('\n## 2 同码波动（A 对 A 四趟组，两个槽位均值之差的绝对值；以及相邻同码单趟差推出的单趟标准差）')
def same(sel, label):
    for k, sg in M:
        d = [abs(r[k + '_gain']) for r in sel]; pr = [x for r in sel for x in (r[k + '_pair1'], r[k + '_pair2'])]
        base = st.fmean(r[k + '_base'] for r in sel)
        sd = math.sqrt(sum(x * x for x in pr) / len(pr) / 2)
        print(f"{label:26s}{k:11s} 组数{len(sel):2d} 均值{base:8.3f} |组差| 中位{st.median(d):.3f} 最大{max(d):.3f}  单趟SD {sd:.3f} ({100*sd/base:.2f}%)")
AA = [r for r in rowsout if r['base'] == r['new']]
same([r for r in AA if r['batch'] == 'B221' and r['p'] == '0' and r['q'] == '1' and r['heat_same']], '221 白天均衡 A 同码')
same([r for r in AA if r['batch'] == 'B221' and r['p'] == '1' and r['q'] == '1' and r['heat_same']], '221 黄昏均衡 A 同码')
print('\n冷却 180 秒、热态 1 批次，组内同臂首尾两趟（间隔约 11 分钟）')
cool = [r for r in B.items() if r[0][1] in ('r3', 'four1', 'five4', 'six2')]
for k, sg in M:
    d, base = [], []
    for key, b in cool:
        g = defaultdict(list)
        for r in sorted(b, key=lambda r: int(r['slot'])): g[r['arm']].append(num(r, k))
        for a, v in g.items(): d.append(v[1] - v[0]); base += v
    f1 = [num(r, k) for r in F if r['batch'] == 'B231' and r['run'] in ('02-f', '09-f')]; d.append(f1[1] - f1[0]); base += f1
    sd = math.sqrt(sum(x * x for x in d) / len(d) / 2); m = st.fmean(base)
    print(f"{k:11s} 对数{len(d)} 均值{m:.3f} 差 {[round(x,3) for x in d]} 单趟SD {sd:.3f} ({100*sd/m:.2f}%)  一组 ABBA 的差值 SE≈{sd:.3f}")
print('\n旧 F 热态 1 全部十趟，跨四个构建：')
fs = [r for r in F if r['arm'] == 'F' and r['heats'] == '1' and r['batch'] in ('B225-227', 'B228', 'B229', 'B230', 'B231')]
for k in ('town_gpu', 'town_busy', 'town_fps', 'cut1_fps', 'cut1_busy'):
    v = [num(r, k) for r in fs]; print(k, len(v), f"均值{st.fmean(v):.3f} SD {st.stdev(v):.3f} CV {100*st.stdev(v)/st.fmean(v):.2f}% 极差{max(v)-min(v):.3f}")

print('\n## 3 A→F 合并')
def comb(sel, label):
    for k, sg in M:
        pr = [x for r in sel for x in (r[k + '_pair1'], r[k + '_pair2'])]
        g = [r[k + '_gain'] for r in sel]
        m = st.fmean(pr); sd = st.stdev(pr) if len(pr) > 1 else float('nan'); n = len(pr)
        base = st.fmean(r[k + '_base'] for r in sel)
        print(f"{label:22s}{k:11s} 组{len(sel)} 配对{n} 均差{m:+.3f} ({100*m/base:+.1f}%) 配对SD {sd:.3f} t={m/(sd/math.sqrt(n)):.1f} 同向 {sum(x>0 for x in pr)}/{n} 最小{min(pr):+.3f} 各组{[round(x,2) for x in g]}")
AF = [r for r in rowsout if r['base'] == 'A' and r['new'] == 'F']
comb([r for r in AF if r['batch'] == 'B221' and r['p'] == '0' and r['heat_same']], '221 白天')
comb([r for r in AF if r['batch'] == 'B221' and r['p'] == '1' and r['heat_same']], '221 黄昏')
comb([r for r in AF if r['block'] in ('r3', 'five4')], '227+229 白天')

print('\n## 4 门槛通过率（按项目规则，老城整帧 GPU 与四项一致性）')
full = [r for r in rowsout]
def rate(name, fn, sel): print(f"  {name:40s}{sum(bool(fn(r)) for r in sel)}/{len(sel)}")
for label, sel in [('全部完整四趟组', full), ('只看均衡档', [r for r in full if r['q'] == '1']), ('只看冷却 180 秒批次', [r for r in full if r['block'] in drift2])]:
    print(label)
    rate('热态全组不变且一致', lambda r: r['heat_same'], sel)
    rate('热态一致且 <2（227 起的规则）', lambda r: r['heat_lt2'], sel)
    rate('供电一致', lambda r: r['power_same'], sel)
    rate('老城上传次数与字节一致', lambda r: r['uploads_same'], sel)
    rate('标尺无漂移告警', lambda r: r['drift'] == 'False', sel)
    rate('四项同时满足（热态只要求一致）', lambda r: r['heat_same'] and r['power_same'] and r['uploads_same'] and r['drift'] == 'False', sel)
    rate('四项同时满足（热态 <2）', lambda r: r['heat_lt2'] and r['power_same'] and r['uploads_same'] and r['drift'] == 'False', sel)
