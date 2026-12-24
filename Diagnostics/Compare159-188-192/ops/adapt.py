from pathlib import Path
p=Path('gallery.py')
s=p.read_text()
def sub(old,new):
 global s
 assert s.count(old)==1,(old,s.count(old))
 s=s.replace(old,new)
sub("if '--final' in sys.argv:\n assert len(a['pose'])","""for r in rows('self'):
 i=keys.index(key(r))
 a['pixels'][r['id']][f'{i}-{i+7}']=dict(subset(r,'mae gt8 peak'),resize=0,sun_changed=0)
a['extra']={}
for lab in ('matched','closing'):
 for kind,field in [('legs','id'),('performance','subset')]:
    f=lab+'-'+kind
    if not (parent/(f+'.csv')).exists():continue
    for r in rows(f):
        k=lab+'-'+r['mode']
        a['extra'].setdefault(k,{}).setdefault(kind,{})[r[field]]=subset(r,'fps p95 p99 worst_1s worst_id gpu_gap_med_ms peak_mib thermal_min thermal_max')
if '--final' in sys.argv:
 assert len(a['extra'])==3 and all(len(k['legs'])==56 for k in a['extra'].values())
 assert len(a['pose'])""")
sub('assert all(len(t)==11','assert all(len(t)==17')
p.write_text(s)
p=Path('gallery.html')
s=p.read_text()
sub('<a href="#region">细节</a>', '<a href="#region">细节</a><a href="shadows.html">投影复算</a>')
sub("机体海拔 '+num(s.y,1)+' m　·　航向", "机体海拔 '+num(s.y,1)+' m　·　相机海拔 '+num(s.y-36*Math.sin(s.pitch*Math.PI/180),1)+' m　·　航向")
sub('<div class="table" id="summary"></div>','''<div class="table" id="summary"></div>
<details open id="supp"><summary>独立补测 · 不计入上表</summary>
<p class="hint sub">159 同像素组把主画面调至 2853×2007，倒影仍按原规则。192 在恢复原版后先跑均衡再跑原生，检验先后顺序对结果的影响。下表与上方时段联动。</p>
<div class="table" id="extraperf"></div></details>''')
sub('另测等分辨率，不计入下表。','等分辨率的结果另列。')
sub("table('summary',['版本 · 画质','上屏 FPS','P95 ms','P99 ms','最慢一秒 · 编号','GPU 完成间隔 ms','Metal 峰值 MiB','热级'],rows)", """let cols=['版本 · 画质','上屏 FPS','P95 ms','P99 ms','最慢一秒 · 编号','GPU 完成间隔 ms','Metal 峰值 MiB','热级'];
 table('summary',cols,rows);
 const ext=[['matched-native','159 等像素'],['closing-balanced','192 均衡复测'],['closing-native','192 原生复测']].flatMap(([run,label])=>{
 const t=data.extra[run],a=subset==='this'?t?.legs?.[pad(state.n)]:t?.performance?.[subset];
 return a?[[label,'<b>'+num(a.fps)+'</b>',num(a.p95),num(a.p99),a.worst_1s+' <span class="per">@'+a.worst_id+'</span>',num(a.gpu_gap_med_ms),num(a.peak_mib,0),a.thermal_min+(a.thermal_min===a.thermal_max?'':'→'+a.thermal_max)]]:[];
 });
 $('supp').hidden=!ext.length;table('extraperf',cols,ext);""")
sub("if(state.zone<0)state.zone=1;", """if(state.zone<0)state.zone=1;
 $('probeLink').hidden=n!==6&&n!==40;
 $('probeLink').href='shadows.html?id='+idx;
 $('probeLink').textContent=idx+'　看这一处投影的离线复算 ↗';""")
sub('<canvas id="lens"', '<a id="probeLink" hidden></a><canvas id="lens"')
p.write_text(s)
