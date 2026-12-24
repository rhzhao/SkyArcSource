from pathlib import Path
p=Path('compare-groups.py')
s=p.read_text().replace("np.percentile(gpu,95,method='higher')","np.percentile(gpu,95,method='inverted_cdf')")
p.write_text(s)
p=Path('equal.py');s=p.read_text().replace("{k:'full' for k in ('photos','stages','timing')}","dict(photos='full',stages='full',timing='full2')")
p.write_text(s)
p=Path('shadow-template.html');s=p.read_text()
s=s.replace('住宅旁，手机三角形漏掉了局部遮挡','住宅旁，手机筛掉的细节会影响投影')
s=s.replace('港湾水面，旧版遮挡盒把投影画宽了','港湾水面，旧版直边与遮挡盒吻合')
s=s.replace('在 3,795 个接收点中，159 的遮挡盒挡住了 2,205 条光线。','在 3,795 个接收点中，159 的遮挡盒挡住了 2,205 条光线，其中 1,798 个点在草地，407 个点在建筑和庭院铺装。')
s=s.replace('接收面。\'},','接收面。补回这一层还会在旧盒外新增 83 个遮挡点。扩大到 12,744 个样本时，新增 1,305 个。全部加回会超过移动端三角形上限约 38.36 万。\'},')
s=s.replace('选取连续的 131 列，要求边缘处平均码值跳升超过 3 级。159 两档全部吻合，188 直出 10 列、均衡 14 列吻合。','在同样的 131 列，分别沿各自的预测边界检查实图。以跳升超过 1.5 级且偏差不超过一像素为准，159 两档均有 131 列与盒边吻合，188 直出有 125 列、均衡 110 列与三角形边界吻合。')
s=s.replace('该矩形暗边更符合遮挡盒过宽的解释。','另有 5 点由第 2 类补回、189 点由第 3 类补回。该矩形暗边更符合遮挡盒过宽的解释。')
s=s.replace('只能检验这段边缘的吻合程度。','若将跳升阈值提高至 3 级，159 两档仍有 131 列吻合，188 直出、均衡为 42、66 列。188 本身也改写了湖水受阴影时的底色，边缘对比较弱。')
s=s.replace('这里未录制手机逐像素','每一组都重新计算接收面所在网格的高度上界，并检查 966–1,150 米的遮挡距离渐隐与 2,250–3,250 米的相机距离渐隐。图示亮青仅表示相交。这里未录制手机逐像素')
s=s.replace('<a href="data/shadow.csv">命中与色差分组</a><a href="data/shadow-edge.csv">40 号逐列暗边</a>','<a href="data/shadow-receivers.csv">按接收面统计</a><a href="data/shadow-edges-both.csv">40 号双向检边</a><a href="data/shadow-extended.csv">扩区与衰减</a>')
p.write_text(s)
p=Path("publish.py")
s=p.read_text().replace("save('telemetry-index',raw)",'''recorded={r['path'] for r in raw}
for meta in sorted((d/'raw').glob('*/*/*/*/valid.json')):
    v,m,lab,kind=meta.relative_to(d/'raw').parts[:-1]
    custom=meta.parent/'data'
    assert checksum(custom/'flight.csv')==json.loads(meta.read_text())['sha256']
    for f in sorted(custom.rglob('*.csv')):
        dest=out/'telemetry'/v/m/lab/kind/f.relative_to(custom)
        if str(dest.relative_to(out)) in recorded: continue
        rel,h=link(f,dest)
        raw.append(dict(build=v,mode=m,run=lab,capture=kind,filename=str(f.relative_to(custom)),path=rel,sha256=h))
save('telemetry-index',raw)''')
p.write_text(s)
