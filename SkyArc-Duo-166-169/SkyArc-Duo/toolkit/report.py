#!/usr/bin/env python3
"""Rebuild the offline photo and performance review from the exported evidence."""
from pathlib import Path
from base64 import b64encode
from hashlib import sha256
import csv, html, json, collections, os
os.chdir(Path(__file__).resolve().parent.parent)

def read(file):
    with open(file, encoding='utf-8') as f:
        return list(csv.DictReader(f))

periods=['白天','黄昏','落日','夜间']
names=['166 · 基线','169 · 长测一','169 · 长测二']
runs=['timing166','timing169','repeat169']
ids=[f'{i:02}' for i in range(1,57)]
frames=[read(r+'/flight.csv') for r in runs]
tables=[{(s['group'],s['period']):s for s in read(r+'/groups.csv')} for r in runs]
stats=[{row['id']:row for row in read(r+'/results.csv') if row['id'].isdigit()} for r in runs]
shots=read('proof169/shots.csv')
for base in [Path(), Path('proof169')]:
    batch=read(base/'shots.csv')
    assert [s['id'] for s in batch]==ids
    for i,s in enumerate(batch):
        assert s['path']==f'images/{ids[i]}.png' and int(s['period'])==i//14
        assert sha256((base/s['path']).read_bytes()).hexdigest()==s['sha256']
        assert (base/'thumbs'/(ids[i]+'.jpg')).exists()

def check(rows):
    ordered=[r for r in rows if float(r['t'])>=0]
    times=[float(r['present_s']) for r in ordered]
    assert times[0]>0 and all(a<b for a,b in zip(times,times[1:]))
    assert list(dict.fromkeys(r['id'] for r in ordered))==ids
    assert all([r[k] for k in ('quality','rt','fx','w','h','out_w','out_h','low_power','interrupted','status')]==['1','1','1','1536','1081','2853','2007','0','0','4'] for r in rows)
    for n in ids[13::14]:
        v=[float(r['speed']) for r in ordered if r['id']==n]
        assert min(v)==200 and max(v)==400
    return len(ordered)

counts=[check(rows) for rows in frames]
thermal=['正常','温热','较高','严重']
def heat(r):
    a,b=int(r['thermal_min']),int(r['thermal_max'])
    return thermal[a] if a==b else thermal[a]+' → '+thermal[b]

def val(r,k='fps'):
    return f"{float(r[k]):.1f}"

def col(r):
    return val(r)+' / '+r['worst_1s']

def trace(rows,worst):
    pts=[float(r['present_s']) for r in rows if float(r['t'])>=0]
    gaps=[(t-s)*1000 for s,t in zip(pts,pts[1:])]
    def y(ms):
        return 45-min(44,ms*.46)
    start=next(t for t,r in zip(pts,(r for r in rows if float(r['t'])>=0)) if r['t']==worst['t_start'])
    left=(start-pts[0])/(pts[-1]-pts[0])*360
    width=360/(pts[-1]-pts[0])
    path=' '.join(f'{(t-pts[0])/(pts[-1]-pts[0])*360:.1f},{y(g):.1f}' for t,g in zip(pts[1:],gaps))
    return f'<svg viewBox="0 0 360 46" preserveAspectRatio="none" role="img" aria-label="上屏帧间隔曲线"><rect x="{left:.2f}" width="{width:.2f}" height="46" fill="#fb936e" fill-opacity=".19"/><path d="M0 {y(33.333)}h360" stroke="#f7bf77" stroke-dasharray="4 3"/><polyline points="{path}" fill="none" stroke="#54dec9" stroke-width="1.2" vector-effect="non-scaling-stroke"/></svg>'

grouped=collections.defaultdict(list)
for r in frames[1]:
    grouped[r['id']].append(r)
windows={r['id']:r for r in read('timing169/worst.csv')}
panels=[]
for i,s in enumerate(shots):
    n=s['id']
    photo='proof169/'+s['path']
    p=periods[i//14]
    a,b,c=(data[n] for data in stats)
    img=b64encode(Path('proof169/thumbs/'+n+'.jpg').read_bytes()).decode()
    label=n+'　'+p+' · '+s['scene']
    note='机位调整' if i%14==7 else '同机位'
    panels.append(f"""<article id="shot{n}" data-period="{i//14}" data-scene="{i%14}" data-city="{grouped[n][0]['city']}">
<h3><b>{n}</b> {p} · {s['scene']}</h3>
<a target="_blank" rel="noopener" href="{photo}"><img alt="{label}" loading="lazy" src="data:image/jpeg;base64,{img}"></a>
<section><div class="alt">{float(s['y']):,.0f} m 海拔　{float(s['speed']):.0f} m/s　M {float(s['mach']):.3f}　{float(s['t']):g} s 取景</div>
<div class="cols"><div><em>{val(b)}</em><small>平均 FPS</small></div><div><em>{b['worst_1s']}</em><small>最低一秒</small></div><div><em>{val(b,'p95')}</em><small>P95 毫秒</small></div></div>
{trace(grouped[n],windows[n])}<div class="meta">最慢一秒从 {float(windows[n]['t_start']):.2f} s 开始　·　{float(windows[n]['speed_start']):.0f} m/s</div><div class="meta">复测 {col(c)}　·　166 {col(a)}　·　{note}</div>
<div class="line"><a href="{photo}" target="_blank">{n}　169 原图 ↗</a><a href="{s['path']}" target="_blank">{n}　166 原图 ↗</a></div></section></article>""")

def tr(p):
    rows=[table['城市八段',p] for table in tables]
    b=rows[1]
    return f"""<tr><td>{p}</td><td>{col(rows[0])}</td><td><strong>{col(b)}</strong></td><td>{col(rows[2])}</td><td>{val(b,"p95")}</td><td>{val(b,"p99")}</td><td>{val(b,"over_33ms_pct")}%</td></tr>"""
a,b,c=[t['城市八段','合计'] for t in tables]
core=[next(r for r in read(f'city{v}/results.csv') if r['period']=='合计') for v in (167,168,169)]
head="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SkyArc · Duo 真机飞行记录</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#0b131e;color:#eef4f8;font:15px/1.65 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;font-variant-numeric:tabular-nums}main{max-width:1380px;margin:auto;padding:40px clamp(16px,4vw,58px) 60px}
header{padding:8px 0 25px;border-bottom:1px solid #273847}strong,b,a{color:#78e3cf}a{text-decoration:none}a:hover{text-decoration:underline}
.kicker{font-size:12px;letter-spacing:.17em;color:#78e3cf;font-weight:650}h1{font-size:clamp(26px,4.3vw,48px);letter-spacing:-.045em;line-height:1.15;margin:.4em 0}h2{font-size:23px;letter-spacing:-.015em;margin:32px 0 6px}
p,summary,.alt,.meta,small,footer{color:#acbfcd}p{max-width:86ch;margin:8px 0 14px}.numbers{display:flex;gap:20px 55px;flex-wrap:wrap;margin:22px 0 0}.numbers div>em{font-size:34px}em{display:block;font:600 23px/1.25 -apple-system,sans-serif;font-variant-numeric:tabular-nums;letter-spacing:-.03em}
span.amber,.amber{color:#ffc582}small{display:block;font-size:12px;margin-top:3px}.scroll{overflow:auto}
table{width:100%;border-collapse:collapse;text-align:right;white-space:nowrap}td,th{padding:10px;border-bottom:1px solid #263646}th{font-size:13px;font-weight:500;color:#a0b7cc}td:first-child,th:first-child{text-align:left;padding-left:0}tfoot{background:#162637}
details{padding:14px 0;border-bottom:1px solid #263646}summary{cursor:pointer;color:#78e3cf;font-weight:500}
nav{background:#0b131ef7;position:sticky;top:0;z-index:1;display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:12px 0;border-bottom:1px solid #273849;margin-bottom:16px}
select,button{border-radius:8px;border:1px solid #32495b;background:#152535;color:#e2edf6;font:inherit;padding:7px 10px}button{cursor:pointer}button:hover,button[aria-pressed=true]{color:#081622;background:#78e3cf}#total{margin-left:auto;font-size:13px;color:#acceca}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(355px,100%),1fr));gap:20px;align-items:start}
article{background:#12202e;padding:0;border:1px solid #223343;border-radius:13px;overflow:hidden;scroll-margin-top:115px}
h3{display:flex;align-items:center;gap:10px;padding:13px 16px;font-size:16px;margin:0;font-weight:600}
h3 b{font-size:15px;font-family:ui-monospace,monospace}img{width:100%;display:block;aspect-ratio:2853/2007}
section{padding:13px 16px}.alt,.meta,.line{font-size:13px}.line,.cols{display:flex;justify-content:space-between;margin:12px 0}.line{padding-top:10px;border-top:1px solid #273849;margin-bottom:0}.cols>div{width:32%}svg{display:block;width:100%;height:46px;background:#0b151f;margin:10px 0 8px}footer{margin-top:34px;border-top:1px solid #273849;padding-top:18px;font-size:13px}
@media(max-width:540px){main{padding-top:16px}.numbers{gap:15px 26px}.numbers div>em{font-size:27px}nav select,nav button{font-size:13px;padding:6px 8px}h2{font-size:20px}td,th{padding:8px 10px}#total{margin-left:0}}
</style><main>
<header><div class="kicker">SKYARC　/　APPLE A1　 ·　2026.12.17</div>
<h1>城市飞越 · iPhone Duo</h1>
<div>Build 169　·　均衡　·　硬件光追　·　MetalFX　·　1536 × 1081 → 2853 × 2007</div>"""
body=f"""
<div class="numbers">
<div><em>{val(b)}</em><small>城市平均 FPS · 长测一</small></div>
<div><em>{val(c)}</em><small>城市平均 FPS · 长测二</small></div>
<div><em class="amber">{min(int(b['worst_1s']),int(c['worst_1s']))}</em><small>两轮城市最低一秒</small></div>
<div><em>56 × 2</em><small>固定机位 × 原图版本</small></div>
</div>
</header>
<h2>四个时段的城市表现</h2>
<p>每格为平均 FPS / 最低一秒上屏帧数，目标为 45 / 30。只统计每时段的南部半岛、拉升、滚转、北城、住宅、高楼、海城和住宅远景八段。后三列取长测一，上屏间隔以毫秒计。慢帧指间隔超过 33.5 ms。</p>
<div class="scroll"><table><thead><tr><th>时段</th><th>166 基线</th><th>169 长测一</th><th>169 长测二</th><th>P95</th><th>P99</th><th>慢帧占比</th></tr></thead>
<tbody>{''.join(tr(p) for p in periods)}</tbody><tfoot>{tr('合计')}</tfoot></table></div>
<p>首轮 166 从正常热状态起飞，169 两轮起飞前设备都已发热。iOS 报告的是热状态等级，无法据此反推出芯片温度或具体频率。三轮反映各自实际体验，版本间的差值也包含热状态变化。</p>
<details open><summary>住宅与高楼短测、城市加速段</summary>
<p>只飞住宅与高楼时，Build 167、168、169 分别为 {'、'.join(col(r) for r in core)}。这条 64 秒短线不会覆盖沿海拉升和跨音速。</p>
<p>200 → 400 m/s 加速段单列。长测一在 M 0.95 以下、M 0.95 至 1.05、M 1.05 以上分别为 {'、'.join(val(tables[1][k,'合计']) for k in ['M < 0.95','M 0.95–1.05','M > 1.05'])} FPS。三段取景位置也在变化。加速段计入城市时，169 两轮均值 / 最低一秒为 {col(tables[1]['城市含加速','合计'])} 和 {col(tables[2]['城市含加速','合计'])}。</p></details>
<details><summary>采样方法与画面核对</summary>
<p>前三十六秒从海面 15 米连续飞到南部半岛，爬升至 615 米，滚转一周后回到北城区。其余九段切换机位分别预热 2 秒。每时段共 90 秒计时，另有 20 秒预热。以定轨方式测试真实渲染和流送。图片单独采集，在地形补齐并经 MetalFX 放大后、叠加仪表前读取。计时飞行保留仪表和运动中的地形更新。</p>
<p>均值按实际显示间隔总数除以间隔总时长计算。每段独立统计，不跨切镜。最低一秒按各上屏时刻起算后续完整 1 秒所显示的帧数取最小值。P95 表示 95% 的显示间隔不超过此数。166 与 169 两轮的有效上屏数依次为 {'、'.join(map(str,counts))}。</p>
<p>08、22、36、50 调整了林地取景，分别保留两版原图。其余 52 组同机位图中 99.94% 的像素相同。夜景与建筑细边仍有局部差异。编号按时段及航段固定。</p></details>
<h2>56 段飞行与原图</h2>
<p>卡片为 169 长测一。绿线是每两帧之间的毫秒数，尖峰朝上，橙线为 33.3 ms，底色标出最慢一秒。下方依次列出长测二和 166 的均值 / 最低一秒。点击图片打开 169 原始 PNG。</p>
<nav><select id="period" aria-label="时段"><option value="">全部时段</option>{''.join(f'<option value="{k}">{v}</option>' for k,v in enumerate(periods))}</select>
<select id="scene" aria-label="航段"><option value="">全部航段</option>{''.join(f'<option value="{k}">{s["scene"]}</option>' for k,s in enumerate(shots[:14]))}</select>
<button id="city" aria-pressed="false">只看城市八段</button><button id="clear">重置</button><span id="total">56 张</span></nav>
<div class="grid">{''.join(panels)}</div>
"""
tail="""<footer><a href="README.md">测试说明</a>　·　<a href="proof169/shots.csv">169 原图索引</a>　·　<a href="shots.csv">166 原图索引</a>　·　<a href="timing166/results.csv">166 汇总</a>　·　<a href="timing169/results.csv">169 长测一</a>　·　<a href="repeat169/results.csv">169 长测二</a>　·　<a href="stages168/summary.csv">168 GPU 分阶段计时</a></footer></main>
<script>
const q=id=>document.getElementById(id), shots=[...document.querySelectorAll('article')];
function filterShots(){
  let count=0;
  for(const x of shots){
    const ok=['scene','period'].every(k=>!q(k).value||q(k).value===x.dataset[k])&&(q('city').getAttribute('aria-pressed')==='false'||x.dataset.city==='1');
    x.hidden=!ok;
    if(ok)count++;
  }
  q('total').textContent=count?count+' 张':'无匹配项，请重置';
  if(document.querySelector('nav').getBoundingClientRect().top<=1)document.querySelector('nav').scrollIntoView();
}
for(const k of ['scene','period'])q(k).onchange=filterShots;
q('city').onclick=()=>{q('city').setAttribute('aria-pressed',q('city').getAttribute('aria-pressed')==='false');filterShots()};
q('clear').onclick=()=>{q('period').value=q('scene').value='';q('city').setAttribute('aria-pressed','false');filterShots()};
</script></html>"""
Path('index.html').write_text(head+body+tail,encoding='utf-8')
print('Generated 56 cards,',counts)
def summaryrow(name,r):
    return f"| {name} | {val(r)} | {r['worst_1s']} | {val(r,'p95')} | {val(r,'p99')} | {val(r,'over_33ms_pct')}% | {val(r,'hud_p95')} | {heat(r)} |"
def printtable(items):
    return '\n'.join(['| 测试 | 平均 FPS | 最低一秒 | P95 ms | P99 ms | 超 33.5 ms | 主线程 HUD P95 ms | 热状态 |',
          '|---|---:|---:|---:|---:|---:|---:|---|']+[summaryrow(k,r) for k,r in items])
short=printtable([(str(k),r) for k,r in zip(range(167,170),core)])
main=printtable(list(zip(names,[a,b,c])))
p_table=printtable([(f"{p} · {num}",t['城市八段',p]) for p in periods for num,t in zip(['一','二'],tables[1:])])
plus=printtable([(name+' · '+key,table[key,'合计']) for name,table in zip(['一','二'],tables[1:]) for key in ['全航线','城市含加速','住宅与高楼','跨音速']])
bursts=printtable([(s['id']+' · '+s['period']+' · '+str(i),s) for n in ids[13::14] for i,t in enumerate(stats[1:],1) for s in [t[n]]])
Path('README.md').write_text(f"""# SkyArc Apple A1 · iPhone Duo 飞行测试

2026-12-17　|　0.10.12　|　A20 Pro　|　iOS 27.3　|　横屏展开　|　均衡

打开 [离线航线图册](index.html) 查看 56 个固定机位和对应帧间隔曲线。点击编号下方的图片看 Build 169 原图，另可打开同号 166 基线。图册无需联网。

## 最终判断

城市八段要求每个时段均值至少 45 FPS，最低完整一秒至少 30 帧。Build 169 两次长测都未通过。按住宅与高楼短测结果保留 169。已经原位更新并回读设备构建号，保留原数据。169 主线程仪表负担明显下降，连续飞行时仍受 GPU 负担影响。没有证据证明它在所有热状态都比 166 快。166 和 169 输入均为 1536 × 1081，输出 2853 × 2007，全轮保持硬件光追、MetalFX，未开系统低电量模式，未主动降低画质。

{main}

166 起飞时为正常热状态，飞到后半段升高。169 长测一接在多轮取景与计时之后，长测二前停飞约两分钟，开始时依然处于较高热状态。时段按白天、黄昏、落日、夜间的顺序执行。没有控制温度或交换拍摄次序，版本、时段、功耗和运行时间的影响无法完全分离。热状态是 iOS 的分级，0 正常、1 温热、2 较高、3 严重。没有实测摄氏温度或 GPU 频率。

## 城市八段 · 169 两轮

{p_table}

城市八段为每个时段的第 02、03、04、05、06、07、12、13 段，合计每时段 49 秒。第 14 段沿城区加速，另附纳入这一段的统计。城市以外的高帧率机位仅计入全航线。

{plus}

### 住宅与高楼短测

四个时段各取第 06、07 段，合计计时 48 秒。预热加计时约 64 秒。温度不完全一致，样本短，不能将这组结果等同于连续飞行。

{short}

### 跨音速 · 200 → 400 m/s

每次先以 200 m/s 飞 1 秒，以 20 m/s² 匀加速 10 秒，最后以 400 m/s 飞 1 秒。以实际导出的速度校验两端，每个时段均已覆盖。机体高度固定在 690 m。

{bursts}

169 长测一中，M < 0.95、0.95–1.05、> 1.05 的均值分别为 {'、'.join(val(tables[1][k,'合计']) for k in ['M < 0.95','M 0.95–1.05','M > 1.05'])} FPS。长测二分别为 {'、'.join(val(tables[2][k,'合计']) for k in ['M < 0.95','M 0.95–1.05','M > 1.05'])} FPS。四个时段的首轮最慢一秒都在约 334 至 352 m/s。画面中有凝结云，也在飞入城区，尚未通过同路径开关特效隔离两者的开销。

## 航线及采集

| 段 | 白天 | 黄昏 | 落日 | 夜间 | 取景时飞机海拔 |
|---|---|---|---|---|---:|
"""+'\n'.join('| '+s['scene']+' | '+' | '.join(ids[k] for k in range(i,56,14))+f" | {float(s['y']):.0f} m |" for i,s in enumerate(shots[:14]))+f"""

前五段连续飞行 36 秒，从海面 15 m 进场，沿南部半岛拉升到 615 m，滚转 360° 后回到北城。其余九段切换机位，分别预热 2 秒。“海绵体”按海面、海岛和近岸水域理解。每时段 90 秒计时、20 秒预热，四时段长测共约 7 分 20 秒。120 Hz 定步更新后写入预定航迹，保留地形流送、飞行场景、尾迹和仪表负载。适用于比较渲染与调度，不用于评判手动驾驶操纵或气动真实性。按地表采样检查净空，未做楼顶碰撞验证。

- 独立拍摄模式补齐地形后读取 MetalFX 输出，在叠加 HUD 前保存无损 PNG。画面与计时取自同一脚本的不同轮次，不能把每张照片理解为最慢帧截图。计时模式不回读画面，不逐帧阻塞等 GPU。
- 166 与 169 各 56 份，固定编号。08、22、36、50 向林地移动了取景位置，保留旧图但排除于同机位比较。其余 52 组共有 180,580 个像素发生改变，约 99.94% 完全相同。7,054 个像素最大通道差超过 8/255，最大 226/255，建筑与灯光边缘仍有差异。照片无法检验运动闪烁。
- 以 Metal 实际上屏时间计算。每一段去掉 t < 0 的预热，平均 FPS 为有效上屏间隔总数除以间隔总时长，不跨切镜或直接平均各段帧率。最低一秒取各上屏时刻后续完整 1 秒窗口的最小帧数。P95、P99 是上屏间隔第 95、99 百分位。三次长测记录数依次为 {'、'.join(str(len(f)) for f in frames)}，有效上屏数为 {'、'.join(map(str,counts))}，有效区间无漏回调、重复时戳或 Metal 失败。
- CPU 编码、等可用画面缓冲、主线程 HUD 分别记录。HUD P95 仅统计非零更新帧，不含后台绘制时间。GPU 整条命令从开始到结束的时长会与其他帧重叠，不能取倒数算显示帧率。峰值 MiB 为采样时 Metal 分配量，未覆盖整个进程或启动峰值。
""",encoding='utf-8')
with Path('README.md').open('a',encoding='utf-8') as doc:
    doc.write("""
### 最卡的三个机位

第二轮 169 长测的 31 号落日拉升在本段开始约 0.25 秒后出现最低一秒 17 帧。32 号湖畔滚转在约 2.87 秒后同样只有 17 帧。42 号落日加速在约 7.72 秒后只有 11 帧。三处均可在 repeat169/worst.csv 查看该窗口的飞行状态。每张卡片的曲线和高亮窗口对应第一轮，图像取自单独的取景轮。

## 逐轮改动与证据

1. 已安装的 164 只支持默认航线。166 加入 56 段定轨脚本、真实上屏与 GPU 完成回调、热状态、分辨率、内存、流送与独立截图。166 是这条航线可复核的首个基线。
2. 167 把周期仪表绘制放到后台，每次最多一个请求。暂停与布局仍同步。合成跳过透明仪表区域。飞机硬件射线先排除不相交的机体部件。另加独立 Metal 阶段计数器。
3. 168 细分地形和建筑管线。落日使用独立的建筑阴影高度上界。阴影先做任意命中，只有命中距离落在外侧渐隐区时才复查最近交点。没有窗户贡献的像素跳过相应反射。镜面与需要距离的反射仍保留最近命中。
4. 169 缓存树影深度，CPU 与 GPU 共用 12 m 对齐的光空间中心。中心、时段、参与树影的地形块变化或 GPU 失败时刷新。硬件加速结构仍有 4,947,196 个三角面。住宅与高楼短测表现最好，保留这版供日常试飞。
5. GPU 诊断按机位单独采集 9 帧，略过首帧，报告其余 8 帧中位数。07 白天高楼的主场景片元阶段由 167 的 21.80 ms 变为 168 的 17.97 ms，倒影片元为 5.63 和 5.42 ms。168 的 02 南部半岛倒影片元约 11.62 ms。42 落日跨音速主场景片元约 30.6 ms。不同阶段存在重叠，数据取自独立诊断轮，不能相加或直接解释为 169 的显示时间。
6. 下一项对照优先固定路径与时段，单独测凝结云的 42 步体积采样，再测倒影有效范围。海面的镜面采样会在纹理边缘回绕，直接切矩形有黑边风险，本轮未启用。不能靠关闭硬件光追、缩小输入或删减远景来判定达标。

## 文件与复核

- timing166、timing169、repeat169 保存基线和两轮长测。flight.csv 是逐帧原始文件，results.csv 是每段数据，worst.csv 给出首次出现最低一秒的起点和该窗口最后一帧的时间、位置、速度与热状态，groups.csv 补充整轮、城市含加速和马赫数分组。
- city167、city168、city169 保存独立短测。stages167、stages168 保存阶段原始时间和中位数。shots.csv 与 proof169/shots.csv 分别索引 166 和 169 原图、机位与 SHA-256。
- checks 保存脱敏日志、设备回读、图像差异、渲染相关源码快照及测试记录。photo-diffs169.csv 含所有 56 行，比较时跳过林地。diffs168 和 diffs169 是 Mac 独立回归机位，不能与手机编号混用。Build 169 的原生库测试通过 110 项，忽略 9 项。
- 从解压后的目录离线复核可使用以下命令，不连接设备。toolkit 下只保留分析与航线相关的文件。新一轮连接真机须重新取得授权，使用项目内 platform/Apple/duo-flight.py 调用已安装的版本，四个模式为 timing、city、photos、stages。可选 --period 0 至 3 和 --shot 1 至 56。该脚本不包含安装步骤。

```sh
python3 toolkit/duo-flight.py timing --offline timing166
python3 toolkit/duo-flight.py timing --offline timing169
python3 toolkit/duo-flight.py timing --offline repeat169
python3 toolkit/duo-groups.py timing166 timing169 repeat169
python3 toolkit/worst.py timing166 timing169 repeat169 city167 city168 city169
python3 toolkit/report.py
```
""")
