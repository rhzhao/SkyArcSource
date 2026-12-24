from pathlib import Path
def change(file,a,b):
 p=Path(file);s=p.read_text();assert s.count(a)==1, a;p.write_text(s.replace(a,b))
change('bundle_data.py',"    assert set(i['stage']for i in pairs)==set(range(4,stage+1))","""    unmatched={}
    for t in range(4,stage+1):
        if any(b['stage']==t for b in pairs):continue
        decision=load(P/f'R{t}/no-score.json')
        docs=sorted(P.glob(f'R{t}/rejected/*-group.json'))
        require(decision['round']==t and decision['build']==224+t and decision['why'] and docs and decision['attempts']=={f.name:sha(f)for f in docs},'missing or invalid decision')
        require(not any(load(m)['valid'] for m in (P/'results').glob('*-summary.json') if load(m)['plan']['build']==t+224),'cannot hide valid group')
        unmatched[str(t)]=decision""")
change('bundle_data.py',"    data=dict(historical=","    data=dict(unmatched=unmatched,historical=")
change('render.py',"""    seen=set()
    for b in d['blocks']:
        k=b['stage']
        if k in seen:continue
        seen.add(k)""","""    for a in d['installs']:
        k=a['build']-224""")
change('report.py',"    add('## 真机实飞')","""    add('## 真机实飞')
    for k,un in d['unmatched'].items():
        add('**R'+k+' 未确认。** '+un['why']+' '+link('排除凭据',P/f'R{k}/no-score.json'))""")
change('review-ui.html',"""    const index=D.blocks.findIndex(b=>b.stage===o.k),b=D.blocks[index],m=b.metrics['1000.fps'];""","""    const index=D.blocks.findIndex(b=>b.stage===o.k);
    if(index<0)return '<article class="box"><div class="kicker">R'+o.k+'　/　BUILD '+(224+o.k)+'</div><h3 class="subhead">'+esc(o.title)+'</h3><div class="big">未确认</div><small>没有可比的四趟实飞</small><p class="cardtext">'+esc(o.note)+'</p><a href="#fixed">看固定机位 ↘</a></article>';
    const b=D.blocks[index],m=b.metrics['1000.fps'];""")
change('inline_chart.py',"""    for b in d['blocks']:""","""    for b in [t for item in d['installs'] for t in ([r for r in d['blocks'] if r['build']==item['build']] or [item])]:
        if 'metrics' not in b:
            k=b['build']-224
            sections.append(f'<section><div class="head"><strong>R{k}　<span>未入组 · {b["build"]}</span></strong><span>不计 FPS</span></div><div class="msg">'+escape(d['unmatched'][str(k)]['brief'])+'</div></section>')
            continue""")
change('inline_chart.py',""".labels{font-size:12px;""",""".msg{font-size:13px;color:var(--muted-foreground);padding-top:3px}.labels{font-size:12px;""")
