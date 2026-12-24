"""Write reviewable small tables and link the original, sealed supporting data."""
from render import *
from statistics import mean
def link(text,path):return f'[{text}]({path})'
def table(header,rows):
    line=lambda r:'| '+' | '.join(map(str,r))+' |'
    return '\n'.join([line(header),line(['---']*len(header))]+[line(x)for x in rows])
def f(x,n=3):return '—' if x is None else f'{x:.{n}f}'
def delta(x,n=3):return '—' if x is None else f'{x:+.{n}f}'
def write_report(folder,final=False):
    d=load(folder/'data.json')
    d.update(extra(d,final))
    out=[]
    add=out.append
    add('# Arc07 · F 方案复测')
    add(d['lead'])
    total=sum(r['rows']-r['preroll']for b in d['blocks'] for r in b['records'])
    pages=len(d['photos'])
    add(f"本表收录 {len(d['blocks'])} 组、{4*len(d['blocks'])} 趟通过计时校验的无截图实飞，合计 {total:,} 个正式帧。另有 {len(d['rounds'])*10} 组固定机位、{pages} 张原图。按字节去重后共有 {d['unique_pictures']} 份不同内容。原始文件均保留各自的编号与身份。")
    add(' · '.join(link(n,folder/t) for t,n in [('index.html','交互对照'),('comparisons.csv','实飞明细'),('photos.csv','编号与原图'),('brief.txt','字段说明')]))
    add('## 当轮结果')
    add(f"共收录 {d['kept_captures']} 趟定点或实飞。另有 {d['excluded_captures']} 趟整趟排除，{len(d['excluded'])-d['excluded_captures']} 次预检未启动。异常完整保留在 "+link('排除记录',folder/'excluded.csv')+'。')
    add(table(['构建','未计入的采集','原始行数','热状态与变化时间','处理'],[[z['build'],z['collector'],z['frames'],z['thermal'],z['reason']]for z in d['excluded']]))
    add(table(['轮次 / 构建','主要尝试','结果'],[(f"R{r['k']} / {224+r['k']}",r['title'],r['note'])for r in d['rounds']]))
    def short(b):return b['ref']+' → '+b['new'] if b['ref']!=b['new'] else '同码首尾 → 中间'
    def ab(t,n=3):return f(t['ref'],n)+' → '+f(t['new'],n)
    add('## 真机实飞')
    for k,un in d['unmatched'].items():
        add('**R'+k+' 未确认。** '+un['why']+' '+link('排除凭据',P/f'R{k}/no-score.json'))
    add('计时只看无截图真实飞行。两端写作“对照 → 被比较方案”，每个数是同组两趟各自算完后的均值。A 是原版，F 是旧的老城材质优化。A → F 属于校准。上屏间隔取实际回调，排除单独预滚的两秒。主窗从正式第 1.0 秒起，最慢秒为一秒内的最少呈现数，越高越好。')
    rows=[]
    for b in d['blocks']:
        m=b['metrics']
        same=b['kind']=='same_code'
        typ={'same_code':'同码','calibration':'校准','candidate':'新稿'}[b['kind']]
        pct=('绝对 '+f(m['1000.fps']['abs_relative'],2) if same else delta(m['1000.fps']['relative'],2))+'%'
        rows.append([typ+' '+str(b['build'])+' / '+b['tag']+('（流送不同）' if not b['matched_streaming'] else ''),short(b),ab(m['1000.fps']),pct,ab(m['zones.town_fps']),ab(m['zones.town_gpu']),ab(m['1000.p99_ms']),ab(m['1000.worst'],1)])
    add(table(['包 / 组','对照 → 比较','持续 FPS','FPS 变化','老城 FPS','老城 GPU ms','P99 ms','最慢秒 帧'],rows))
    add('固定回放按既定时钟推进。无截图实飞按实际速度变化采样，不把两类 GPU 时间合在一起。老城固定为 [7.37, 9.60) 秒。穹顶 [8.60, 9.60) 秒，东岸 [16.30, 17.30) 秒。实飞的两个 1 秒地标各取十个 100 ms 分箱的 GPU 中位数，再对十箱等权取中位数。没有用快测修正帧率。')
    if d.get('historical'):
        h=d['historical']
        one=next((b for b in d['blocks']if b['kind']=='calibration'),None)
        if one:
            add('### 旧 F 的提升能否再次观察到')
            add('上一批把建筑前向材质拆成独立函数，再让常见材质先分类。下表只在同一行内比较 A 和 F。两批的白天库源码摘要一致，包版本、供电或热状态等条件有别。分开记录，不合并估计，不计入新方案成绩。')
            m=one['metrics']
            add(table(['来源','顺序','去首秒 FPS','老城 FPS','老城 GPU ms','P99 ms','最慢秒 帧'],[[link('225 旧记录',h['source']),h['order'],*[' → '.join(f(h['values'][a][v],2)for a in ('A','F'))for v in ['fps','town_fps','town_gpu','p99_ms','worst']]],[str(one['build'])+' 本批',' · '.join(one['order']),*[ab(m[v],2)for v in ['1000.fps','zones.town_fps','zones.town_gpu','1000.p99_ms','1000.worst']]]]))
    add('### 两侧的方向是否一致')
    add('先比第 1、2 趟，再比第 3、4 趟。每次都按比较方案减去对照，遇到次序颠倒就反转相减次序。FPS 正值更好，耗时负值更好。两侧共享同一次交错组，无法替代独立重复。')
    def halves(b,k):
        v=b['metrics'][k]
        return ' / '.join(delta(after-before) for before,after in zip(v['left'],v['right']))
    add(table(['对照 → 比较','去首秒 ΔFPS','老城 ΔFPS','老城 GPU Δms','P99 Δms'],[[short(b),*(halves(b,k) for k in ('1000.fps','zones.town_fps','zones.town_gpu','1000.p99_ms'))]for b in d['blocks']if b['kind']!='same_code']))
    add('### 等画面和编码分别花了多久')
    add('以老城为例。应用先编码场景绘制指令，再请求可用的显示缓冲，最后才提交绘制。下表分别列每趟的中位数，再对每个实现的两趟等权平均。等缓冲的时间还会受呈现节奏和在途帧影响。三个区间可能相互覆盖，不相加，不折算 FPS。')
    cadence=[]
    for b in d['blocks']:
        if b['kind']=='same_code':continue
        for arm in [b['ref'],b['new']]:
            obs=[r for r in b['detail'] if r['zone']=='town'and r['arm']==arm]
            assert len(obs)==2
            cadence.append([b['build'],arm,*[f(mean(t[z]for t in obs)) for z in ('encode_ms','drawable_ms','gpu_ms','fps')]])
    add(table(['包','方案','场景编码 ms','取得显示缓冲 ms','GPU 执行跨度 ms','老城上屏 FPS'],cadence))
    add('229 的旧 F 相比 A，场景编码只相差约 0.01 ms，取得显示缓冲的等待短了约 4.06 ms。更大的差异出现在 GPU 执行和屏幕呈现一侧。该观察与材质优化的预期相符，仍受流送与标尺波动影响，不能定位到特定硬件单元。' if any(b['tag']=='five4' for b in d['blocks']) else '短时波动不能定位到特定硬件单元。')
    add('### 换截点会怎样')
    add('同一批航程，每行均写对照与比较方案的两趟均值。截点是正式航程时间，间隔两端均需在窗内。没有按结果挑删慢帧，去首秒不代表资产已经全驻留。')
    add(table(['组','窗口','FPS','P95 ms','P99 ms','最慢秒 帧','最长间隔 ms'],[[b['tag'],['全程','≥ 0.5 s','≥ 1 s','≥ 2 s'][i],*[ab(b['metrics'][f'{cut}.{k}'],1 if k=='worst' else 3) for k in ('fps','p95_ms','p99_ms','worst','longest_ms')]]for b in d['blocks']for i,cut in enumerate([0,500,1000,2000])]))
    add('### 逐趟记录')
    for b in d['blocks']:
        add('#### '+str(b['build'])+' · '+' → '.join(b['order']))
        add(f"同一台 iPhone Duo / Arc07 / 均衡 / 白天。系统热状态 {b['heat']}，供电状态 {b['battery']}，连接 {b['link']}。首趟前空闲 {b['first_idle']:.1f} 秒，组内最短空闲 {min(b['gaps']):.1f} 秒。")
        if b['kind']=='same_code':
            add('同码组按首尾两趟与中间两趟分列，只记录绝对差。持续 FPS、P99、最慢秒帧数和老城 GPU 的绝对差分别为 '+'、'.join(f(b['metrics'][x]['abs_delta']) for x in ['1000.fps','1000.p99_ms','1000.worst','zones.town_gpu'])+'。')
        records=[]
        for j,r in enumerate(b['records']):
            v=r['cuts'][2]
            assert v['cut_ms']==1000
            records.append([str(j+1)+' '+r['arm'],r['preroll'],v['frames'],f(v['fps']),f(v['p99_ms']),f(v['first_min_t'],2),v['worst'],f(r['town_fps']),f(r['town_gpu']),f(r['dome_equal']),f(r['east_equal'])])
        add(table(['序号','预滚帧','在窗帧','FPS','P99 ms','最慢秒始于 s','帧','老城 FPS','老城 ms','穹顶 ms','东岸 ms'],records))
        t=[v for v in b['detail'] if v['zone']=='town']
        assert len(t)==4
        add('按表中顺序，各启动进程内存峰值为 '+' / '.join(f(v['peak']/1048576,1)for v in t)+' MiB，含应用其他占用。应用自报启动耗时为 '+' / '.join(f(v['startup_ms'],1)for v in t)+' ms，不能推算点按到首屏的用时。')
        add('老城上传次数依次为 '+' / '.join(str(x['uploads'])for x in t)+'，计费字节为 '+' / '.join(str(x['bytes']) for x in t)+f"。{sum(v['overlap'] for v in t)} / {sum(v['pairs'] for v in t)} 对相邻 GPU 命令的执行时间区间有重叠。")
        add('。'.join(b['alerts'] or ['未触发额外告警'])+'。'+ ' · '.join(link(txt,P/'results'/(b['tag']+suffix)) for txt,suffix in [('预定顺序','-intent.json'),('组内回执','-summary.json')]))
    add('## 固定机位与画质')
    add('以 F 为基准。表中省时是 F 减该行方案的整帧 GPU 中位数，正值表示该行更快。每趟 690 帧，含预滚 60 帧，正式航程 630 帧，剔除五个拍图帧后按窗统计。变图或条件有误时只保留诊断。')
    labels=[]
    for t in d['fixed']:
        cause='、'.join(x for x,y in [('变图',t['different']),('条件未齐',t['status'])]if y)
        if t['status']:cause+='（'+t['status']+'）'
        labels.append([t['build'],'黄昏' if t['period'] else '白天',t['arm'],t['equal_bytes'],t['different'],f(t['F_town_ms']),f(t['new_town_ms']),*[delta(t['saved_'+s+'_ms']) for s in ('town','dome','east','route')],cause or ('可配对' if t['valid'] else '缺少配对条件')])
    add(table(['包','时段','方案','同文件 / 5','差点','F 老城','对方老城','老城省时','穹顶省时','东岸省时','全程省时','状态'],labels))
    add('热状态 heat 或 mixed conditions 代表配对输入不一致。表中的同文件数按每张 PNG 的完整摘要核对。去重只合并同一编号、同一坐标，跨构建重合另列。')
    for k in d['rounds']:
        vs=[z for z in d['pixels'] if (int(z['scene'])-1)//10+4==k['k']]
        add(f"R{k['k']} 共 {sum(z['different_pixels']for z in vs):,} 个发生变化的机位内坐标。"+link('匿名映射及计数',P/f"R{k['k']}"/'unblinded.md'))
    if d['overlaps']:add(' · '.join(link(Path(q['file']).stem,q['file'])for q in d['overlaps']))
    add('### 原图定位')
    add('每一行对应固定的一个机位与一个正式时刻。先按轮次，后按日昏，再按 Nora 01 至 05 编号。未通过白天的方案停止，不补采黄昏。差异按右侧方案与 F 的全分辨率 RGBA 任一通道不同计数。同一幅画面多份改稿重合时分别列出。')
    groups=[]
    for no in dict.fromkeys(x['number'] for x in d['photos']):
        xs=[v for v in d['photos'] if v['number']==no]; one=xs[0]
        groups.append([no,('昏'if one['period']else'日')+' '+one['scene'],one['time'],' · '.join(link(v['file'],folder/'originals'/v['file'])for v in xs),'、'.join(v['arm']+' '+str(v['changed'])+' / '+str(v['peak'])+('，同 '+v['identical_to'] if v['identical_to'] else '')for v in xs if v['changed']) or '同图'])
    add(table(['编号','时段与位置','秒','全尺寸原图','差点数 / 最大通道差'],groups))
    add('## 逐轮判断与反例')
    for r in d['rounds']:
        k=r['k'];base=P/f'R{k}'
        if (base/'notes.md').exists():add('### 第 '+str(k)+' 轮\n\n'+(base/'notes.md').read_text().split('\n',1)[1].strip())
        add(' · '.join([link('同包比较',base/'screen.json'),link('匿名键',base/'key.csv')]+[link(g+' 独立盲审',P/'review'/g/f'R{k}'/'report.md') for g in ['G1','G2','G3']]))
    add((P/'scope.md').read_text().strip())
    add('### 十二个开发岗位')
    for x in d['team']:
        i,role,author,arm,pr,lim,file,a,c=x
        add('**'+i+'　'+role+' · '+author+' · '+arm+'**　'+pr+lim+'　'+' · '.join(link(t,P/p) for t,p in [('原稿',f'jobs/{i}/report.md'),('初审',f'review/{a}/report.md'),('作者回复',f'jobs/{i}/reply/{file}')]+([('复审',f'review/{c}/report.md')] if c else [])))
    add('## 数据边界与收尾')
    for m in method[2:4]:add(m)
    add(table(['本机升级','版本','回读时间 PST','签名后可执行摘要','独立审查和原文'],[[f"{x['old']} → {x['build']}",x['ver'],x['at'][:19].replace('T',' '),x['signed'][:16],link('审核回执',P/'snapshots'/('b'+str(x['build']))/'allow.json')+' · '+link('库清单',P/'snapshots'/('b'+str(x['build']))/'spec.json')]for x in d['installs']]))
    if final:
        add((P/'closing.md').read_text().strip())
    add(' · '.join(link(l,folder/t) for t,l in files if t!='report.md'))
    doc='\n\n'.join(out)+'\n'
    (folder/'report.md').write_text(doc)
    print('report',len(doc))
    return doc
if __name__=='__main__':
    arg=sys.argv[1]
    write_report(OUT if arg=='final' else P/'tmp'/('preview-'+arg),arg=='final')
