from pathlib import Path
def file(name):return Path('review/summary-start')/name
s=file('pairs.py').read_text().replace('def oneblock(tag):','''def kindof(ref,new):
    return 'same_code' if ref==new else ('calibration' if (ref,new)==('A','F') else 'candidate')
def metric_info(key,lo,hi,kind):
    x,y=mean(lo),mean(hi)
    dx=y-x
    sign=1 if key.endswith('fps') or key=='worst' else -1
    traffic=key in ('uploads','charged_bytes')
    interpret=kind!='same_code' and not traffic
    return dict(ref=x,new=y,delta=dx,better=dx*sign if interpret else None,relative=dx*sign/x*100 if interpret and x else None,abs_delta=abs(dx),abs_relative=abs(dx/x)*100 if x else None,left=lo,right=hi)
def oneblock(tag):''').replace('ref,new,straight=labels(a)','ref,new,straight=labels(a)\n    kind=kindof(ref,new)')
s=s.replace("""            sign=1 if key.endswith('fps') or key=='worst' else -1
            compare[area+'.'+key]=dict(ref=x,new=y,delta=dx,better=dx*sign,relative=(dx*sign/x*100 if x else None),left=lo,right=hi)""","""            compare[area+'.'+key]=metric_info(key,lo,hi,kind)""")
s=s.replace("    notices=list(r['secondary'])","""    names={'different quick heat':'标尺与实飞热状态不同','drift p99_ms':'首尾 P99 帧时漂移','drift worst':'首尾最慢秒帧数漂移','drift p95_ms':'首尾 P95 帧时漂移'}
    notices=[names.get(m,m)for m in r['secondary']]""")
s=s.replace("    flag=local['better']>max(.5,.03*local['ref']) and win['better']>0","""    speed=kind=='candidate' and local['better']>max(.5,.03*local['ref']) and win['better']>0
    tail_ok=(compare['1000.p99_ms']['delta']<=0 and compare['1000.worst']['delta']>=0) if kind=='candidate' else None
    flag=bool(speed and tail_ok)
    if kind!='same_code':
        if any(compare[q+'.fps']['delta']*win['delta']<0 for q in ['0','500','2000']):notices.append('截点改变后 FPS 收益方向变化')
        if win['better']*local['better']<0:notices.append('老城 GPU 与持续 FPS 的改善方向相反')
        if compare['1000.p99_ms']['delta']>0:notices.append('P99 帧时变长')
        if compare['1000.worst']['delta']<0:notices.append('最慢一秒平均帧数减少')
        if any(v*win['delta']<0 for v in [hi-lo for hi,lo in zip(win['right'],win['left'])]):notices.append('两侧 FPS 方向不一致')
    else:notices.append('同码仅记录绝对波动，单组不足以估计噪声范围')""")
s=s.replace('out=dict(tag=tag,stage','out=dict(tag=tag,kind=kind,speed_floor=bool(speed),tail_no_decline=tail_ok,stage')
s=s.replace("print(k,' '.join(f'{x[z]:.3f}' for z in ('ref','new','better','relative')))","""measures=('ref','new','abs_delta','abs_relative') if r['kind']=='same_code' else ('ref','new','better','relative')
            print(k, '绝对波动' if r['kind']=='same_code' else '比较', ' '.join(f'{x[z]:.3f}' if x[z] is not None else 'NA' for z in measures))""")
Path('pairs.py').write_text(s)
s=file('assessment.py').read_text().replace("over_floor=t['town']['over_min']","over_floor=bool(t['eligible'] and t['period']==0 and t['other']!='A' and t['town']['over_min'])")
s=s.replace("def report(block):","""def check_pictures(block):
    k=block['stage']; pics=snapshot(k)
    for arm in set(block['order'])|{'A'}:
        if arm=='F':continue
        v=[x for x in pics if x['arm']==arm]
        require(len(v)==2 and {x['period']for x in v}=={0,1} and all(x['different']==0 for x in v),'two unchanged periods required')
        if arm!='A':
            require(all(x['valid'] for x in v),'candidate image conditions')
            require(any(x['saved_'+z+'_ms']>=0 for x in v for z in ['town','dome','east','route']),'all windows slower')
            hold=P/f'R{k}/hold.json'
            require(not hold.exists() or arm not in load(hold)['held'],'held arm')
        elif not all(x['valid']for x in v):block['alerts'].append('定点 A 与 F 条件未齐，只核图。实飞独立核热状态')
    return True
def report(block):""").replace("    assert r['new'] in ('F','A') or all(x['valid'] for x in snapshot(b-224) if x['arm']==r['new'])","    check_pictures(r)")
Path('assessment.py').write_text(s)
s=file('gallery.py').read_text().replace("sum(i['changed']for i in imgs)","{a:sum(i['changed'] for i in imgs if i['arm']==a)for a in dict.fromkeys(i['arm']for i in imgs)}")
Path('gallery.py').write_text(s)
s=file('audit_gaps.py').read_text().replace('    events=[]','''    events=[]
    for glob in ('runs/*/before.json','R*/rejected/*/before.json','device/*/before.json'):
        for f in P.glob(glob):
            require(f.with_name('after.json').exists(), 'unfinished attempt '+f.parent.name)''')
s=s.replace("            require(end==max(e[1]for e in events[:j]) and t0-end>=180,'full cooldown')","            required=max(180,summary['plan'].get('cooldown_sec',180))\n            require(end==max(e[1]for e in events[:j]) and t0-end>=required,'full cooldown')")
s=s.replace("previous=prev.name,before=label", "previous=prev.name,required_sec=required,before=label")
Path('audit_gaps.py').write_text(s)
