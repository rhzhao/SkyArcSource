"""Assemble offline HTML and reports locally, never alter images."""
from collect import *
OUT=Path(os.environ['OUT'])
files=[['excluded.csv','整趟排除记录'],['cooldowns.csv','空闲记录'],['sameness.csv','按坐标去重'],['report.md','文字报告'],['brief.txt','字段说明'],['comparisons.csv','配对结果'],['windows.csv','四种截窗'],['zones.csv','分区与上传'],['profile.csv','半秒航迹'],['fixed.csv','定点筛选'],['photos.csv','逐图与摘要'],['meters.csv','标尺'],['evidence.csv','安装记录'],['library.csv','库摘要'],['data.json','完整数据']]
method=[
'Arc07 飞同一条 Nora 航线。硬件光追与均衡画质固定，内部分辨率 1536 × 1081，输出 2853 × 2007。A 是普通入口，F 是上一阶段的老城分段材质。每项新改法各自从旧 F 出发。',
'先看同包白天和晴黄昏原图，有未经解释的差异就停。30 Hz 固定回放只筛选候选，抓图帧排除。老城段为 7.37 秒至 9.60 秒前。固定图两时段四个窗口全慢也淘汰。每轮最多选一个新稿实飞，无合格稿则做对照校准。',
'实飞不截屏，四趟交错。每次记录后的空闲至少 180 秒。预滚 2 秒单列，主指标取正式航程满 1 秒后的实际呈现 FPS。间隔两端都要在窗内。尾部观察 P99 和连续一秒内最少呈现数。截窗不能证明所有资产已驻留。',
'一个交错组中，老城整帧 GPU 节省须同时超过 0.5 ms 和 3%，实际 FPS 提高，尾帧无明显退化，才能追加确认。至少三组同码、三组有效交替对照和一致的收益方向，才能讨论替换默认。标尺漂移只作告警。',
'固定帧和一条航线的结果不覆盖热编辑、视角外遮挡、天气切换、不同机型与缓存失效。没有寄存器分配、硬件占用率、访存带宽和逐指令计数，不将单一变慢归因于某项芯片特性。']
def extra(d,final):
    rounds=[]
    seen=set()
    for b in d['blocks']:
        k=b['stage']
        if k in seen:continue
        seen.add(k)
        state=load(P/f'R{k}'/'decision.json')
        rounds.append(dict(k=k,title=state['title'],note=state['note']))
    ordinary=False
    if final:
        assert (P/'STOP').exists() and len(rounds)==3
        parked=[f.parent for f in (P/'device').glob('ordinary-*/running.json')]
        assert len(parked)==1
        a=load(parked[0]/'park.json')
        r=load(parked[0]/'running.json')
        assert r['running'] and r['pid']==a['pid'] and a['build']==230 and not a['arguments']
        ordinary=True
    holds=[]
    for p in range(2):
        chunks=[]
        for entry in rounds:
            k=entry['k']
            each=[x for x in d['fixed'] if x['period']==p and x['round']==k]
            skipped=[z for z in d['fixed'] if p and z['period']==0 and z['round']==k and z['arm'] not in [t['arm'] for t in each]]
            for t in skipped:
                assert t['arm'] in load(P/f'R{k}/hold.json')['held']
                chunks.append(t['arm']+(' 白天变图，未拍黄昏。' if t['different'] else ' 已停，未拍黄昏。'))
            if any(t['different'] for t in each):chunks.append('R'+str(k)+' 变图项仅作诊断。')
            for t in each:
                if t['status']:chunks.append('R'+str(k)+' 的 '+t['arm']+' 与 F 条件未齐，保留诊断。')
        holds.append(''.join(chunks) or '表内各组均在相同热状态、供电与流送量下配对。')
    return dict(root=str(P),rounds=rounds,ordinary=ordinary,method=method,files=files,holds=holds,lead=(P/'conclusion.txt').read_text().strip() if final else '内部核对，仅显示已完成的对照。')
def render(folder,final=False):
    d=load(folder/'data.json')
    d.update(extra(d,final))
    for x in d['team']:
        i,_,_,_,_,_,file,r1,r2=x
        paths=[P/'jobs'/i/'report.md',P/'jobs'/i/'reply'/file,P/'review'/r1/'report.md']
        if r2:paths.append(P/'review'/r2/'report.md')
        assert all(f.is_file() for f in paths)
    if final: assert all((folder/f).is_file() for f,n in files)
    template=(P/'review-ui.html').read_text()
    assert template.count('__DATA__')==1
    out=template.replace('__DATA__',json.dumps(d,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('</','<\\/'))
    (folder/'index.html').write_text(out)
    print('HTML',folder.name,len(out))
    return out
if __name__=='__main__':
    arg=sys.argv[1]
    render(OUT if arg=='final' else P/'tmp'/('preview-'+arg),arg=='final')
