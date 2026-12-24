from pathlib import Path
import csv,html
D=Path(__file__).resolve().parents[1]
O=Path('/Volumes/SkyArcStorage/Deliveries/Arc07-TreeShadows-234')
def read(name):
 with (O/'records'/name).open() as f:return list(csv.DictReader(f))
data=[r for r in read('timing.csv') if r['platform']=='Duo']
refs=[r for r in read('photos.csv') if r['id'] in ['06','08']]
assert len(refs)==2 and all(r['variant']=='A1' and r['view']=='park' and r['device']=='Duo' for r in refs)
out=['''<!doctype html><html lang="zh-Hans"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Arc07 城市树影</title>
<style>
*{box-sizing:border-box}body{margin:0;font:14px/1.55 var(--font-sans);color:var(--foreground);font-variant-numeric:tabular-nums}
.opt, .group{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}
figure{margin:0;min-width:0}figcaption{font-size:13px;font-weight:550;margin-bottom:6px}
.photo{border:0;padding:0;display:block;position:relative;overflow:hidden;aspect-ratio:1536/1081;border-radius:var(--radius);width:100%;cursor:zoom-in;background:var(--muted)}
.photo:focus-visible{outline:2px solid var(--ring);outline-offset:2px}
img{display:block;width:100%;height:auto}button[aria-expanded=true]{cursor:zoom-out}
.opt:has(button[aria-expanded=true]){grid-template-columns:minmax(0,1fr)}
.opt:has(button[aria-expanded=true]) figure:has(button[aria-expanded=false]){display:none}
.note{font-size:12px;color:var(--muted-foreground);margin:6px 0 14px}
strong{font-weight:600}.heading,.labels{display:flex;align-items:baseline;justify-content:space-between;gap:4px;flex-wrap:wrap}
.heading{font-size:14px;margin:0 0 8px}.labels{margin-bottom:3px;font-size:13px}.labels b{font-weight:550}
.labels span{font-size:12px;color:var(--muted-foreground)}.g{border-top:1px solid var(--border);padding-top:7px}
.cell{display:grid;grid-template-columns:30px 1fr 53px;gap:8px;align-items:center;height:26px;font-size:13px}
.t{background:var(--muted);height:10px;border-radius:3px;overflow:hidden}
.t i{display:block;height:10px;border-radius:3px;background:var(--chart-2)}.cell.dev i{background:var(--chart-1)}
.value{font-family:var(--font-mono);text-align:right}.value.a1{font-weight:650}
@media(max-width:510px){.group{grid-template-columns:minmax(0,1fr);gap:8px}.opt{gap:8px}figcaption{font-size:12px}.cell{height:23px}.heading{font-size:13px}.note{font-size:11px;margin-bottom:12px}.labels{margin:0}}
</style></head><body><div class="opt">''']
for row,cap in zip(refs,['白天短影','黄昏长影']):
 p=O/'photos'/row['name']
 out.append(f'''<figure><figcaption>{row["id"]} · A1 {cap}</figcaption><button type="button" class="photo" aria-expanded="false" aria-label="放大或还原 {row['id']} {cap}"><img alt="第 {row['id']} 张，手机 A1 公园俯视，{cap}" src="{p}"></button></figure>''')
out.append('''</div><p class="note">iPhone Duo · 同机位原图，点按可放大。留意广场和左下方的弯道。</p>
<div class="heading"><strong>每帧 GPU 耗时中位数</strong><span>毫秒 · 越短越快</span></div><div class="group">''')
for period,title in [('day','白天'),('dusk','黄昏')]:
 pair=[(r['variant'],float(r['gpu_p50'])) for r in data if r['period']==period]
 assert [p[0] for p in pair]==['Dev','A1']
 saved=(pair[0][1]-pair[1][1])
 out.append(f'<div class="g"><div class="labels"><b>{title}</b><span>A1 少 {saved:.2f} ms · {100*saved/pair[0][1]:.1f}%</span></div>')
 for k,t in pair:out.append(f'<div class="cell {k.lower()}"><span>{k}</span><div class="t"><i style="width:{2*t:.6f}%"></i></div><span class="value {k.lower()}">{t:.2f}</span></div>')
 out.append('</div>')
out.append('''</div><div class="note" style="margin-bottom:0">Arc07 · Build 233 · 各 1 趟 61 帧 · 1536 × 1081 离屏回放。两版均已补影。</div>
<script>for(const b of document.querySelectorAll('.photo'))b.onclick=()=>b.setAttribute('aria-expanded',String(b.getAttribute('aria-expanded')!=='true'));document.onkeydown=e=>{if(e.key==='Escape')for(const b of document.querySelectorAll('.photo'))b.setAttribute('aria-expanded','false')}</script></body></html>''')
(D/'checks/inline.html').write_text(''.join(out))
