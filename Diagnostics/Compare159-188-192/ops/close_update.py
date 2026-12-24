from pathlib import Path
def change(name,p,t):
 f=Path(name);s=f.read_text()
 assert s.count(p)==1,p
 f.write_text(s.replace(p,t))
change('confidence.py',"""        if not (D/'raw/192'/m/'closing/timing/valid.json').is_file():continue
        e.control('closing',192,m,{'photos':'repeat','stages':'closing','timing':'closing'})""","""        tag='closing2' if m=='native' else 'closing'
        if not (D/'raw/192'/m/tag/'timing/valid.json').is_file():continue
        e.control('closing',192,m,{'photos':'repeat','stages':'closing','timing':tag})""")
change('compare-table.py',"cols=dict(build=v,mode=m,run=tag,subset=scope","cols=dict(build=v,mode=m,run='closing' if label=='closing-' else tag,source_run=tag,subset=scope")
change('exact.py',"run=run['run'],subset=key","run='closing' if lab=='closing-' else run['run'],source_run=run['run'],subset=key")
change('recheck.py',"""    assert len(timing)==8 and len(quality)==11*56 and len(issues)==8 and all(r['build']=='159' and r['run'] in ('full','full2') and r['reason']=='missing' for r in issues)""","""    assert len(timing)==8 and len(quality)==11*56
    assert all(r['reason']=='missing' for r in issues)
    from collections import Counter
    assert Counter((r['build'],r['run']) for r in issues)=={('159','full'):5,('159','full2'):3,('192','closing'):10}""")
change('final-check.py',"len(by('excluded'))==8","len(by('excluded'))==18")
change('final-check.py',"i['run']=='closing'","i['run'].startswith('closing')")
change('paired.py',""" save('unscored',rows)""",""" first=D/'raw/192/native/closing/timing/data/flight.csv'
 assert not (first.parent.parent/'valid.json').exists()
 dst=B/'unscored/192-native-closing/flight.csv'
 dst.parent.mkdir(parents=True,exist_ok=True)
 if not dst.exists():os.link(first,dst)
 assert first.samefile(dst)
 rows.append(dict(build='192',mode='2853x2007',run='closing',reason='missing_display',path=str(dst.relative_to(B)),sha256=hashlib.sha256(dst.read_bytes()).hexdigest()))
 save('unscored',rows)""")
change('draft.py','**159 均衡的 39 号异常只在首轮出现。**','''**192 原生反序第一趟另有一次严重停顿。** 12 号海城全景 8 帧、13 号开头 2 帧没有上屏时间戳。12 号相邻 GPU 完成间隔中位数为 217.0 ms，峰值 272.4 ms。掉戳时既有地块流送帧，也有无流送帧。13 号缺首帧，不补零、不拼段，该趟不算正式帧率。上表复测取重新完整飞行的整趟。异常保留在[缺失记录](data/excluded.csv)及[原始数据](unscored/192-native-closing/flight.csv)，不能由后一次成功掩盖。

**159 均衡的 39 号异常只在首轮出现。**''')
change('gallery.html','192 在恢复原版后先跑均衡再跑原生，检验先后顺序对结果的影响。','192 恢复后先跑均衡再跑原生。原生首次复测在 12、13 丢了 10 个上屏时间戳，表中使用完整重飞结果。')
change('draft.py','192 原生复测相对自身首测变化','192 原生同光照复测相对自身首测变化')
change('draft.py','相同热级也不能保证相同频率。','相同热级也不能保证相同频率。')
change('draft.py','切换时段会重建渲染器。','切换时段会重建渲染器。')
