from pathlib import Path
p=Path('site.js')
s=p.read_text()
s=s.replace("['blind','盲审']","['still','静帧'],['blind','盲审'],['impact','依赖']")
s=s.replace("${jump('team/CORE','拆楼与移动的原理')}","${jump('sources/still','对比早期 90 组静帧')}${jump('team/CORE','拆楼与移动的原理')}")
s=s.replace("${jump('image/35','查看黄昏长影')}","${jump('image/35','查看黄昏长影')}${jump('sources/impact','逐对象查影响范围')}")
s=s.replace("${sub==='blind'?","""${sub==='still'?`<select id="stillfilter" aria-label="按版本或差异筛选">${opts([['all','全部静帧组'],['fail','有超界点'],['219','219'],['220','220'],['221','221']],state.year)}</select>`:''}
 ${sub==='blind'?""")
s=s.replace("['blindsel','pairs']","['blindsel','pairs'],['stillfilter','year']").replace("state.idx='all';state.view","state.idx='all';state.year='all';state.view")
s=s.replace("({rounds:'124","""({impact:'219–222 留档的 49 条影响记录。前 32 条为各时段和实现的真实冷建记录，其余列出对象与算法的影响边界。07 此处对应装机前的版本。',still:'219–221 的 90 个分组。第一列差点直接对比参考 A，超界列以本包同机位 A 多拍为准。原件可以被多个分组引用。',rounds:'124""")
s=s.replace("}else if(sub==='blind'){","""}else if(sub==='still'){
 rows=D.still.filter(r=>(state.year==='all'||state.year===r.build||(state.year==='fail'&&+r.beyond_pixels))&&match([meta({p:r.period,q:r.q}),r.arm,r.build,r.table,r.at].join(' ')));
 v=grid(['版本','对照表','路径','时段与档位','图片','参考最少拍数','差点','超界图','超界点','超界峰差','峰值原号与坐标'],rows.map(r=>[r.build,r.table,r.arm,meta({p:r.period,q:r.q}),r.images,r.a_samples_min,num(r.raw_changed),r.beyond_images,`<span class="${+r.beyond_pixels?'bad':''}">${num(r.beyond_pixels)}</span>`,r.max_excess,r.at||'—']))+`<div class="gap tools">${link(P.R+'quality/still_comparisons.csv','1,722 条比对')}${link(P.R+'quality/originals.csv','2,402 个原图路径')}${doc(P.R+'quality.md','前段画面调查')}</div>`
 }else if(sub==='impact'){
 const names={base:'基准',remove:'拆除',move:'移动',rebuild:'重建',paint:'换色',undo:'撤销',redo:'重做',reject:'拒绝'};
 rows=D.impact.filter(r=>match([names[r.action],r.batch?(+r.period?'黄昏':'白天'):'',...Object.values(r)].join(' ')));
 v=rows.map(r=>`<details><summary>${r.batch?(+r.period?'黄昏':'白天')+' · '+r.arm+' · ':''}${esc(names[r.action]||r.action)}　<small>${esc(r.object_id)}　${esc(r.owner)}</small></summary>
 <p>${esc(r.old)}　→　${esc(r.new)}</p>
 ${[['区域','swept_and_receivers'],['主图与背景','primary_and_background'],['投影','shadow'],['反射与水体','mirror_water_glass'],['加速结构与编号','AS_and_hit_id'],['材质与纹理','material_texture'],['间接光与灯光','indirect_and_lights'],['可复用范围','permitted_reuse'],['实际观测','observed'],['限制','not_verified_or_stop']].map(([n,k])=>`<p><b>${n}　</b>${esc(r[k])}</p>`).join('')}
 <div class="gap small tools">${r.photos.split('|').filter(Boolean).map((p,i)=>link(p,'原机位 '+pad(i+1))).join('')}${r.evidence?doc(r.evidence,'依据'):''}</div></details>`).join('')
 }else if(sub==='blind'){""")
s=s.replace('原先已知的两簇港铁差异没有重现。','原先已知的两簇港铁差异没有重现。离线相机重建把差点定位到保留的玻璃段，单独缩短绘制尾部也能复现变化。硬件层的原因仍然未知。')
s=s.replace('GPU 完成、显示回调到达、屏幕确实呈现三件事分别核对。八次没有合格稳定图','四次冷进和四次突切记录了 16 次 GPU 完成与 16 次显示回调，其中 12 次呈现时间为零。八次都没有合格稳定图')
s=s.replace('${flow([\'A 原公式\'',"""${flow(['A 原公式'""")
s=s.replace("原生缺箱处，","原版东岸 0.16 米宽的灯杆，在均衡内部网格只有 0.61–0.84 像素宽，三个姿态没有落在任何采样中心。原生档同段各姿态至少覆盖 36 个采样中心。两边都用 A，这项细闪与 F 的收益分开记录。原生缺箱处，")
s=s.replace("${jump('flight/base','看原版实飞')}","${jump('flight/base','看原版实飞')}${doc(P.D+'reviews/measure/pole-221.md','灯杆覆盖')}")
s=s.replace('时刻为预定航线机位','时刻为预定航线机位')
s=s.replace("${jump('flight/log','逐帧曲线')}","${jump('flight/log','逐帧曲线')}${jump('sources/impact','动态依赖')}")
s=s.replace("${doc(P.R+'measurement.md','前阶段方法')}","${doc(P.R+'slow/README.md','并列最低秒')}${doc(P.R+'measurement.md','前阶段方法')}")
s=s.replace('尚不能认定由上传引起。</p>','尚不能认定由上传引起。</p><p>前段 124 趟可比实飞中，有 115 趟的首个最低秒从前半秒开始，但只有 98 趟的所有并列最低秒都在这里起步。即使从第 2 秒才找最慢一秒，124 趟仍全部低于 30 帧。</p>')
s=s.replace('65 个间隔，','65 个间隔，').replace('起点后 \${Number(state.cut)/1000} 秒起','正式第 \${Number(state.cut)/1000} 秒起')
s=s.replace("'起点后 '+Number(state.cut)/1000+' 秒起'","'从正式航程第 '+Number(state.cut)/1000+' 秒起'")
s=s.replace("${sign(diff/a*100,1)}%","${sign(diff/a*100,1)}%")
s=s.replace('${jump(\'image/15\',\'定位最大差异\')}','${jump(\'image/15\',\'定位最大差异\')}${doc(P.D+\'jobs/05/Stop221/C04/report.md\',\'保留段调查\')}')
s=s.replace("${extraTeam(g)}","""${extraTeam(g)}
 ${D.impact.some(x=>!x.batch&&x.owner.includes(g))?`<div class="gap">${jump('sources/impact','动态场景中的关联影响')}</div>`:''}""")
s=s.replace("${jump('chip','分离 FS 与 F')}","${jump('chip','分离 FS 与 F')}${doc(P.D+'reviews/measure/entry-replay.md','入场复拍')}")
s=s.replace('</p><div class="tools gap">${doc(P.D+\'jobs/F1/R2/F1/report.md\'','</p><p>白天和黄昏各 150 对连续画面字节相同，上传与流送也匹配。单独检查首秒时，黄昏第 0、1、2、6 帧只能匹配原版画面，找不到完全相同的上传。首秒的输入覆盖仍有缺口。</p><div class="tools gap">${doc(P.D+\'jobs/F1/R2/F1/report.md\'')
p.write_text(s)
p=Path('pack.py')
s=p.read_text().replace('d[\'teams\']=list(teams.values())',"""d['teams']=list(teams.values())
d['impact']=list(csv.DictReader((R/'impact.csv').open()))
for r in d['impact']:
 if r['evidence']:assert Path(r['evidence']).exists(),r['evidence']
d['pairs'][1]['txt']='221 常规 F 保留光照公式，只拆函数并提前分类。这里 A 与 F 原图逐字节相同。另拍的五段连续画面共 300 对也匹配。单独复拍的黄昏入场 30 帧里，4 帧缺相同上传记录。'""").replace('doc=set()',"""doc={Path(r['evidence']) for r in d['impact'] if r['evidence'].endswith('.md')}""").replace('meter/README.md audit','meter/README.md slow/README.md audit').replace('reviews/measure/pole-221.md jobs/F1','reviews/measure/pole-221.md reviews/measure/entry-replay.md jobs/05/Stop221/C04/report.md jobs/05/Beacon221/C04/report.md jobs/F1')
p.write_text(s)
p=Path('style.css');s=p.read_text();p.write_text(s+'\n.step:last-child .good{color:var(--accent)}.step:last-child .small{color:white}#found details{overflow-wrap:anywhere}.step:not(:last-child):after{top:50%;transform:translateY(-50%)}@media(max-width:620px){.step:not(:last-child):after{top:100%;transform:translateX(-50%)}}')
p=Path('qa.py');p.write_text(p.read_text().replace('window.TEST=key;render();',"""window.TEST=key;render(); if(key==='sources/blind'){state.pairs='regular';filtered(sub);if(document.querySelectorAll('tbody tr').length!==122)issues('blindsel')}"""))

