from pathlib import Path
def orig(name):return (Path('review/summary-start')/name).read_text()
s=orig('bundle_data.py').replace('    import evidence,group','''    import evidence,group,audit_gaps,image_review
    require(len(keys)==len(set(keys))>0,'duplicate block')
    allgaps=audit_gaps.history(keys)
    counts=[];aliases={};overlaps=[]''')
s=s.replace("        pairs.append(oneblock(t))","""        block=oneblock(t)
        check_pictures(block)
        block['first_idle']=next(x['gap_sec'] for x in allgaps if x['group']==t and x['take']==1)
        block['required']=next(x['required_sec'] for x in allgaps if x['group']==t)
        pairs.append(block)""")
s=s.replace("        pics+=list(frames(k,True))","""        counts+=image_review.check(k)
        for csvpath in sorted((P/f'R{k}').glob('overlap-*.csv')):
            overlaps.append(dict(file=str(csvpath),rows=rows(csvpath)))
        for q in frames(k,final):
            q['identical_to']=aliases.get(q['sha256'])
            aliases.setdefault(q['sha256'],q['file'])
            pics.append(q)""")
s=s.replace("graph.append(dict(tag=d['tag'],round=", "graph.append(dict(tag=d['tag'],kind=d['kind'],round=")
s=s.replace("min_idle_s=min(d['gaps'])","first_idle_s=d['first_idle'],min_idle_s=min([d['first_idle']]+d['gaps']),required_s=d['required']")
s=s.replace("data=dict(blocks=pairs,", "data=dict(gaps=allgaps,unique_pictures=len(aliases),pixels=counts,overlaps=overlaps,blocks=pairs,")
s=s.replace("for name,records in [('evidence',audit)","for name,records in [('cooldowns',allgaps),('sameness',counts),('evidence',audit)")
s=s.replace("    if final: assert stage==6", """    if final: assert stage==6
    for source in [P/'brief.txt']:
        target=d/source.name
        if final and target.exists():require(target.read_bytes()==source.read_bytes(),'changed brief')
        else:target.write_bytes(source.read_bytes())""")
s=s.replace("if __name__=='__main__': export(sys.argv[2:],int(sys.argv[1]),False)","if __name__=='__main__':\n    final=sys.argv[1]=='final'\n    export(sys.argv[2:],6 if final else int(sys.argv[1]),final)")
Path('bundle_data.py').write_text(s)
s=orig('render.py')
s=s.replace("files=[['report.md'", "files=[['cooldowns.csv','空闲记录'],['sameness.csv','按坐标去重'],['report.md'")
s=s.replace("""            for t in skipped:chunks.append(t['arm']+' 白天变图，未拍黄昏。')""","""            for t in skipped:
                assert t['arm'] in load(P/f'R{k}/hold.json')['held']
                chunks.append(t['arm']+(' 白天变图，未拍黄昏。' if t['different'] else ' 已停，未拍黄昏。'))
            if any(t['different'] for t in each):chunks.append('R'+str(k)+' 变图项仅作诊断。')""")
s=s.replace("    return dict(root=str(P)","    return dict(root=str(P)")
Path('render.py').write_text(s)
s=orig('report.py').replace("每个候选独立改动，同一画面的重复对比不能当成多次独立验证。","按字节去重后共有 {d['unique_pictures']} 份不同内容。原始文件均保留各自的编号与身份。")
s=s.replace("""        rows.append([str(b['build'])+' / '+b['tag'],short(b),ab(m['1000.fps']),delta(m['1000.fps']['relative'],2)+'%',""","""        same=b['kind']=='same_code'
        typ={'same_code':'同码','calibration':'校准','candidate':'新稿'}[b['kind']]
        pct=('绝对 '+f(m['1000.fps']['abs_relative'],2) if same else delta(m['1000.fps']['relative'],2))+'%'
        rows.append([typ+' '+str(b['build'])+' / '+b['tag'],short(b),ab(m['1000.fps']),pct,""")
s=s.replace("组内最短空闲 {min(b['gaps']):.1f} 秒。", "首趟前空闲 {b['first_idle']:.1f} 秒，组内最短空闲 {min(b['gaps']):.1f} 秒。")
s=s.replace("        records=[]","""        if b['kind']=='same_code':
            add('同码组按首尾两趟与中间两趟分列，只记录绝对差。持续 FPS、P99、最慢秒帧数和老城 GPU 的绝对差分别为 '+'、'.join(f(b['metrics'][x]['abs_delta']) for x in ['1000.fps','1000.p99_ms','1000.worst','zones.town_gpu'])+'。')
        records=[]""")
s=s.replace("labels.append([t['build'],", "if t['status']:cause+='（'+t['status']+'）'\n        labels.append([t['build'],")
s=s.replace("    add('### 原图定位')","""    add('热状态 heat 或 mixed conditions 代表配对输入不一致。表中的同文件数按每张 PNG 的完整摘要核对。去重只合并同一编号、同一坐标，跨构建重合另列。')
    for k in d['rounds']:
        vs=[z for z in d['pixels'] if (int(z['scene'])-1)//10+4==k['k']]
        add(f"R{k['k']} 共 {sum(z['different_pixels']for z in vs):,} 个发生变化的机位内坐标。"+link('匿名映射及计数',P/f"R{k['k']}"/'unblinded.md'))
    if d['overlaps']:add(' · '.join(link(Path(q['file']).stem,q['file'])for q in d['overlaps']))
    add('### 原图定位')""")
s=s.replace("""'、'.join(v['arm']+' '+str(v['changed'])+' / '+str(v['peak']) for v in xs if v['changed'])or '同图'""","""'、'.join(v['arm']+' '+str(v['changed'])+' / '+str(v['peak'])+('，同 '+v['identical_to'] if v['identical_to'] else '')for v in xs if v['changed']) or '同图'""")
Path('report.py').write_text(s)
s=orig('brief.txt')
s=s.replace('另外两臂为 A 和 F','另有 A 和 F 对照')
s=s.replace('上传量是解释项，不作性能分。','上传量是解释项，better 和 relative 留空。同码同样留空，以 abs_delta 和 abs_relative 记录绝对波动。kind 依次区分 candidate 新稿、calibration 校准、same_code 同码。')
s+='''cooldowns.csv   每组各趟开始前的完整空闲秒数，包含被留存的异常拍图结束时间。
sameness.csv    每编号相对 F 的不同坐标并集。arms_total 包含重复计算，统计请使用 different_pixels。每一行的文件内容相同项可查 photos.csv 的 identical_to。
'''
Path('brief.txt').write_text(s)
