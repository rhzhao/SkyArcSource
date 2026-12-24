exec(open('tmp/change.py').read().split("change('selection'")[0])
change('gi220','    for key in extra:', '''    tag=d/("nora219.json" if nora else "photos219.json")
    check(not tag.is_symlink() and (not tag.exists() or tag.is_file()),"invalid app receipt")
    if not nora and tag.exists():
        extra.append(tag.name)
    for key in extra:''')
change('gi220','    app=read_json(d/"nora219.json") if nora else None','    app=read_json(tag) if tag.is_file() else None\n    check(not tag.exists() or type(app) is dict,"invalid app receipt")')
change('gi220','    if nora:\n        identity.update','    if app is not None:\n        identity.update')
change('gi220','    if app:\n        check_app(d,meta,app)','''    from selection import climate,loaded
    vis=check_app(d,meta,app) if app is not None else climate(meta,None)
    identity["visibility"]=vis''')
change('gi220','    if nora:\n        check(dev["product"]','    if app is not None:\n        check(dev["product"]')
change('gi220','"Nora device mismatch"','"app device mismatch"')
change('gi220','    trajectory=audit.ordered_tables', '''    # A fixed capture may lack the app sidecar. Its per-command lab is checked
    # by validate(). Never turn it into an app receipt or a Nora flag.
    lab=app["lab"] if app is not None else read_json(d/(shots[0]+".gp219.json"))["lab"]
    trajectory=audit.ordered_tables''')
change('gi220','meta["plane_sha"],x["resources"],shots,meta["weather"])','meta["plane_sha"],x["resources"],shots,meta["weather"],\n                                    visibility=vis,full=loaded(lab))')
change('gi220','sealed_export=True,tables=tables,app=app,','sealed_export=True,tables=tables,app=app,nora=nora,\n                app_receipt=tag.name if app is not None else None,')
change('gi220','bool(h["nora"])==(r["app"] is not None)','bool(h["nora"])==r["nora"]')
change('gi220','    check(ident["quality"]==meta["quality"]','    check(ident["visibility"]==meta["visibility"],"Globals visibility conflict")\n    check(ident["quality"]==meta["quality"]')
change('gi220','    if m1_dir is not None:', '''    if not runs[0]["nora"]:
        for r in runs:
            if r["app_receipt"] is None:
                result["review"].append(r["plane"]+" missing photos219.json, app CRC and end state")
    if m1_dir is not None:''')
change('gi220','    for f in result["timeline"]:\n        (f["proved"]', '''    for f in result["timeline"]:
        for r in runs:
            (f["proved"] if r["app_receipt"] else f["missing"]).append(
                r["plane"]+".app_identity_crc_climate_end_state")
        (f["proved"]''')
change('gi220','    except Exception as e:\n        report=dict(status="INVALID"','''    except Exception as e:
        from selection import Missing
        report=dict(status="INCOMPLETE" if isinstance(e,Missing) else "INVALID"''')
change('gi_protocol','def select(state,lab,row):','''def observed_visibility(bits):
    from selection import METRES
    allowed=[struct.unpack("<I",struct.pack("<f",x))[0] for x in METRES]
    check(bits[176] in allowed,"invalid Globals visibility")
    return allowed.index(bits[176])


def select(state,lab,row):''')
change('gi_protocol','bits[168]==bits[176]==bits[87]==0','bits[168]==bits[87]==0')
change('gi_protocol','    clear=day and p==1','    vis=observed_visibility(bits)\n    clear=day and p==1 and vis==0')
change('gi_protocol','    lib=library_for(p,q,int(row["weather"]),full)','    lib=library_for(p,q,int(row["weather"]),full,vis)')
change('gi_protocol','    if meta[\'nora\']:', '''    if app is not None:
        check(fingerprint(app["lab"])==fingerprint(receipt["lab"]),"app and command lab mismatch")
    if meta['nora']:''')
change('gi_protocol','return dict(meta, scene_snapshot_id=', 'return dict(meta, visibility=observed_visibility(state["globals"]), scene_snapshot_id=')
for file in ('negative','selftest','gi_negative','r4_controls','r5_controls','r7_controls','r3_controls'):
 for old in ('weather=0,','weather=weather,','weather=w,'):
  if old in Path(file+'.py').read_text():change(file,old,old+'visibility=0,')
change('r7_controls','period,quality,weather,loaded)','period,quality,weather,loaded,0)')
change('r3_controls','"1"*16,NORA,0))','"1"*16,NORA,0,visibility=0,full=True))')
change('r3_controls','gp.library_for(1,1,0,route=', 'gp.library_for(1,1,0,visibility=0,route=')
