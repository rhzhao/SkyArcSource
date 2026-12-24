from pathlib import Path
p=Path('assemble.py')
s=p.read_text().replace("R5=D/'reviews/R5/05'","R6=D/'reviews/R6/05'").replace('R5/\'','R6/\'').replace('jobs/05/R5','jobs/05/R6').replace("c0a3cb9ddfce2aa13625fe55ba2db627fff36fb510462067daba7a86525344a8","8e86d1adfe08ca2ab07c2a8d0acf221b1f13c958b87efe999eea2063e099f6d9").replace("len(lines)==179","len(lines)==228").replace('R5 input 179/179','R6 input 228/228')
s=s.replace("    assert {p for p in files if files[p]!=prior[p]}=={patch.CORE}","    assert files==prior").replace("C04, geometry, scene identical to R5 full. Only core callback diagnosis differs.","All five engine files identical to frozen R6. Zero rendering delta.")
s=s.replace("    delta('from-r5.patch',prior,files)","")
s=s.replace("    next_src=before(D/'jobs/01/R6/C03',gp=False)","    next_src=before(D/'reviews/R6/01/input/C03',gp=False)")
a=s.index("    import exit_only,runpy")
b=s.index("    mirror={Path",a)
s=s[:a]+"""    c7=before(D/'jobs/01/R7/C03',gp=False)
    assert close==patch.finish_hook(c7['mod.rs'],c7['trial.rs'])
    print('R7 C03 source directly accepted, protocol 6. No compatibility shim.')
    import runpy
    peer=runpy.run_path(str(HERE.parent/'V3/host_hooks.py'))
    nora=HOST.with_name('duo-nora.py')
    raw=(FLIGHT.with_name(nora.name)).read_text()
    forwarded,flight3=peer['forward'](raw,flight)
    joint={HOST:collector.after_flush(flight3,c03=6),nora:forwarded}
    delta('joint-collector.patch',{HOST:flight,nora:raw},joint)
    for rel,body in joint.items():
        record(Path('joint')/rel,body)
    reject(collector.after_flush,peer['after_flush'](flight3,c03=6),c03=6)
    print('V3 proof forwarding with V1 collector only. Overlapping hosts rejected.')
"""+s[b:]
a=s.index("    helpers={Path")
b=s.index("    for rel,begin,end",a)
s=s[:a]+"""    helpers={Path(n):(HERE/n).read_text() for n in ('collector.py','frames.py')}
    delta('from-r6.patch',{r:(PREV/r).read_text() for r in helpers},helpers)
    delta('model-only.patch',{}, {Path(n):(HERE/n).read_text() for n in ('index_model.py','index_model.rs')})
"""+s[b:]
p.write_text(s)
p=Path('check_cpu.py')
p.write_text(p.read_text().replace('reviews/R5/01','reviews/R6/01').replace('R6 verify_final219','R7 verify_final219'))
p=Path('check_joint.py')
s=p.read_text().replace('R6 peer','R7 peer').replace("R3=D/'reviews/R3'","G1=D/'reviews/R5/02/input/G1'").replace("OPS=D/'reviews/R5/01/input'","OPS=D/'reviews/R6/01/input'").replace("C03=OPS/'C03'","C03=D/'reviews/R5/01/input/C03'\nC6=OPS/'C03'\nC7=D/'jobs/01/R7/C03'").replace("R3/'02/input/G1'","G1")
a=s.index("    if c03_path!=C03:")
b=s.index("\n\ndef ordered",a)
s=s[:a]+"""    return g1.host_sources(src,g3=True,gc3=True)
"""+s[b:]
s=s.replace("    print('R6 program generation","    print('C03 program generation").replace('equal to R6 V3/VA','equal to R7 V3/VA')
s=s[:s.index("if __name__=='__main__':")]
p.write_text(s)
