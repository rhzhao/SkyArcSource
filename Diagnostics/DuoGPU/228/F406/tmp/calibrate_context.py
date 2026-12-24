from pathlib import Path
def change(file,a,b):
 p=Path(file);s=p.read_text();assert s.count(a)==1, a;p.write_text(s.replace(a,b))
change('bundle_data.py','    data=dict(excluded=excluded,','    from earlier import history_card\n    data=dict(historical=history_card() if stage>=5 else None,excluded=excluded,')
change('report.py',"    add('### 换截点会怎样')",'''    if d.get('historical'):
        h=d['historical']
        one=next((b for b in d['blocks']if b['kind']=='calibration'),None)
        if one:
            add('### 旧 F 的提升能否再次观察到')
            add('上一批把建筑前向材质拆成独立函数，再让常见材质先分类。下表只在同一行内比较 A 和 F。两批的白天库源码摘要一致，包版本、供电或热状态等条件有别。分开记录，不合并估计，不计入新方案成绩。')
            m=one['metrics']
            add(table(['来源','顺序','去首秒 FPS','老城 FPS','老城 GPU ms','P99 ms','最慢秒 帧'],[[link('225 旧记录',h['source']),h['order'],*[' → '.join(f(h['values'][a][v],2)for a in ('A','F'))for v in ['fps','town_fps','town_gpu','p99_ms','worst']]],[str(one['build'])+' 本批',' · '.join(one['order']),*[ab(m[v],2)for v in ['1000.fps','zones.town_fps','zones.town_gpu','1000.p99_ms','1000.worst']]]]))
    add('### 换截点会怎样')''')
change('review-ui.html','<p id="readout" class="note"></p>','<p id="readout" class="note"></p>\n<details class="space" id="prior" hidden><summary>上次 A 与 F 的结果</summary><div id="priorResult" class="body"></div></details>')
change('review-ui.html',"""const route=z('town_gpu');""","""const route=z('town_gpu');
el('prior').hidden=b.kind!=='calibration'||!D.historical;
if(!el('prior').hidden){
 const h=D.historical;
 const items=[['fps','持续 FPS','1000.fps'],['town_fps','老城 FPS','zones.town_fps'],['town_gpu','老城 GPU / ms','zones.town_gpu'],['p99_ms','P99 / ms','1000.p99_ms'],['worst','最慢一秒 / 帧','1000.worst']];
 show('priorResult','<p>这是两次相互独立的白天试飞，都仅计正式首秒之后。A 和 F 的白天库各自与上次的源码摘要一致。上一批顺序 '+h.order+'，热状态 1，供电 2。本组顺序 '+b.order.join(' · ')+'，热状态 '+b.heat+'，供电 '+b.battery+'。只看各组内的变化，不跨包相减。</p><div class="scroll">'+table(['指标','上批 225 · A → F','本批 '+b.build+' · A → F'],items.map(([s,title,k])=>[title,fmt(h.values.A[s])+' → '+fmt(h.values.F[s]),fmt(b.metrics[k].ref)+' → '+fmt(b.metrics[k].new)]))+'</div><p><a href="file://'+esc(h.source)+'">上批原始分析</a></p>')
}""")
