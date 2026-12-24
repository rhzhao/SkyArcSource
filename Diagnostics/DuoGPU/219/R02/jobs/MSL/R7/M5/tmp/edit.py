from pathlib import Path
def edit(name,*pairs):
 p=Path(name+'.py')
 s=p.read_text()
 for left,right in pairs:
  assert left in s,left
  s=s.replace(left,right)
 p.write_text(s)
s=Path("gp.py").read_text()
edit("gp",(s[s.index('def library_for'):s.index('def check_g1')],''),("from registry import authorize","from registry import authorize\nfrom selection import library_for"),
('    require(lib == library_for(period,q,c.get("weather",0),frame.get("selection")), p, "wrong specialization")','''    require("weather" in c, p, "missing weather")
    expected = library_for(period,q,c["weather"],c.get("nocturnal_loaded"),route=frame.get("selection"))
    require(lib == expected, p, "wrong specialization")
    require(not (period==3 and q==1 and lib==1), p, "GPv1 does not prove fallback town binding")'''),
('((lib==1 and (w,h)==SIZES[2]) or\n                 (lib==2+period and (w,h)==SIZES[1]))','lib==expected'))
edit("negative",('            if lib==(1 if period==2 else 4):','''            rec=dict(common=dict(weather=0,nocturnal_loaded=True,quality=1,period=period,input=[3,2],
                          resources="1"*16),frames={str(sid):dict(library=lib,serial=1,camera=dict(t=0))},
                     arm="GP",run="CPU",library_sha256=test.HASHES[str(lib)]["M5-ID"])
            refuse("absent weather",lambda:gp.load_gp(p,str(sid),None))
            if lib==(1 if period==2 else 4):'''),('gp.load_gp(p,str(sid),None)\n','gp.load_gp(p,str(sid),rec)\n'),
('refuse(p.name,lambda:gp.load_gp(p,str(sid),None))','refuse(p.name,lambda:gp.load_gp(p,str(sid),rec))'),('gp.library_for(i,2)','gp.library_for(i,2,0)'))
edit('verify',('common["weather"],f.get("selection"))','common["weather"],common.get("nocturnal_loaded"),route=f.get("selection"))\n        check(not (common["period"]==3 and common["quality"]==1 and lib==1),\n              "formal comparison lacks town fallback evidence")'))
edit('audit',('and app["rows"]==690 and meta["weather"]==0 and meta["model"]=="Arc07"', '''and app["rows"]==690 and meta["model"]=="Arc07"
          and type(meta.get("weather")) is int and meta["weather"] in (0,1,2)
          and (meta["mode"]=="nora-stages" or meta["weather"]==0)
          and ("weather" not in app or (type(app["weather"]) is int and app["weather"]==meta["weather"]))'''),
('shots,weather=0,stage=False','shots,weather,stage=False'),
('check(type(q) is int and q in (1,2) and type(p)','check(type(weather) is int and weather in range(3) and type(q) is int and q in (1,2) and type(p)'))
edit('stratify',('from gp import SIZES, library_for','from gp import SIZES, library_for\nfrom selection import loaded'),
('    audit.nora_status(meta,app)','''    check(meta.get("mode")=="nora-stages" and type(meta.get("weather")) is int,"stage mode or weather")
    audit.nora_status(meta,app)'''),
('    audit.ordered_tables(tables,q,p,arm,origin,library_for(p,q),first["library_sha256"],','''    lib=library_for(p,q,meta["weather"],loaded(app["lab"]))
    audit.ordered_tables(tables,q,p,arm,origin,lib,first["library_sha256"],'''),
('first["resources"],NORA,stage=True)','first["resources"],NORA,meta["weather"],stage=True)'),
('grade="STAGE_TELEMETRY_ONLY",frames','grade="STAGE_TELEMETRY_ONLY",weather=meta["weather"],library=lib,frames'),
('    audit.ordered_tables((flight,route,[]),q,p,arm,origin,library_for(p,q,meta["weather"]),','''    app=read_json(d/"photos219.json") if (d/"photos219.json").is_file() else {}
    if (p,q)==(3,1) and loaded(app.get("lab")) is None:
        return dict(grade="INCOMPLETE",missing=["lab.libs.nocturnal.loaded"],shots=shots)
    audit.ordered_tables((flight,route,[]),q,p,arm,origin,library_for(p,q,meta["weather"],loaded(app.get("lab"))),'''))
edit('prepare',('from gp import library_for, SIZES','from gp import library_for, SIZES\n    from selection import loaded'),
('    lib = library_for(period,q,meta["weather"])','''    app = read_json(d/"photos219.json") if (d/"photos219.json").is_file() else {}
    full = loaded(app.get("lab"))
    lib = library_for(period,q,meta["weather"],full)'''),
('period=period,**device)','period=period,**device)\n    if period==3 and q==1:\n        common["nocturnal_loaded"]=full'),
('    lib = 1 if q == 2 else 2+p','    from selection import library_for, loaded\n    lib = library_for(p,q,meta["weather"],loaded(lab))'),
('entry["sha256"],lab["resources"],NORA)','entry["sha256"],lab["resources"],NORA,meta["weather"])'),
('scene="Nora", weather=0','scene="Nora", weather=meta["weather"]'))
edit('gi220',('weather=meta.get("weather",0)','weather=meta["weather"]'),('meta["plane_sha"],x["resources"],shots)','meta["plane_sha"],x["resources"],shots,meta["weather"])'))
edit('gi_protocol',('    full=lab["libs"]["nocturnal"]["loaded"]','    from selection import library_for, loaded\n    full=loaded(lab)'),
('    lib=4 if expected[2] else 3 if clear else 2 if day else 1','    lib=library_for(p,q,int(row["weather"]),full)'))
edit('r3_controls',('"1"*16,NORA))','"1"*16,NORA,0))'),('gp.library_for(1,1,0,dict','gp.library_for(1,1,0,route=dict'))
edit("period_lock",('    main=1 if mixed else library_for(p,q,stamp["weather"])','''    main=library_for(p,q,stamp["weather"],stamp.get("nocturnal_loaded"))
    check(mixed==(p==3 and q==1 and main==1),"night fallback disagrees with loaded state")'''))
