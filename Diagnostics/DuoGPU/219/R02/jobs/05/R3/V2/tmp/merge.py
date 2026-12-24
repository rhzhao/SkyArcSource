from pathlib import Path
p=Path("check.py");s=p.read_text()
s=s.replace("    for file, a, b in c03._edits():","    src['render.rs']=v1.render_hook(src['render.rs'])\n    for file, a, b in c03._edits():")
s=s.replace("    src=g1.host_sources(src)", """    assert 'hiz_depth219' in adapter(g1.host_sources(src,g3=True,gi=True))['pipeline.rs']
    src=g1.host_sources(src)""")
s=s.replace("    merged_pipeline=v3.pipeline(src['pipeline.rs'])", """    additions,combined=v3.prepare(src.__getitem__,True)
    merged_pipeline=v3.pipeline(src['pipeline.rs'])""")
s=s.replace("    assert 'hiz219::Observer' in addons['v3.rs']", """    assert 'hiz219::Observer' in addons['v3.rs']
    assert combined['geometry.rs']==v3geo and combined['pipeline.rs']==merged_pipeline and combined['scene.rs']==merged['scene.rs']
    assert 'hiz219::Observer' in additions['v3.rs']""")
s=s.replace("V1.transform, C03 edits, G1.host_sources", "V1.transform+render_hook, C03 edits, G1.host_sources").replace("V3.vb_sources OK","V3.vb_sources and V3.prepare OK")
s=s.replace("        patch.apply(demo)\n", """        app=private/'work'/'app'
        app.mkdir()
        reject(lambda:patch._target(app))
        patch.apply(demo)
""")
p.write_text(s)
p=Path('patch.py');s=p.read_text().replace("'fn visit219','fn index_bytes219','fn generation219','fn cuts219'", "'fn visit219','fn main_index_bytes219','fn index_bytes219','fn generation219','fn cuts219'").replace('V1 R2 missing','V1 page API missing');p.write_text(s)
