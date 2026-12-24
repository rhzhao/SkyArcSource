from pathlib import Path
p=Path('verify.py')
s=p.read_text().replace('import json','import json\nimport math\nimport registry\nfrom gp import TICKS, library_for')
s=s.replace('check(set(plan) ==','check(set(plan)-{"gp_registry"} ==')
s=s.replace('    return shots, [".png"]', '''    if "gp_registry" in plan:
        check("gp" in plan["plane"] and plan["action"]=="cross","registry requires cross GP")
        registry.validate(plan["gp_registry"])
    return shots, [".png"]''')
s=s.replace('def validate_record(r, shots, plane, role):','def validate_record(r, shots, plane, role, reg=None):')
s=s.replace('    check((r["arm"] == "GP") == ("gp" in plane), "require GP attachment iff actual GP")','''    if "gp" in plane:
        check(r["arm"] == "GP", "GP attachments require GP capture")
    elif r["arm"]=="GP":
        check(plane=="color","dedicated GP files needed for hit evidence")''')
s=s.replace('    for s, f in r["frames"].items():','''    signature = dict(common)
    if reg:
        prefix = "baseline" if role=="A" else "candidate"
        check(common["package"]==reg[prefix+"_package"] and
              r["library_sha256"]==reg[prefix+"_gp_sha"], "wrong diagnostic package or shader")
        signature.pop("package")
    normalized = {}
    for s, f in r["frames"].items():''')
i=s.index('        if "snapshot" not in f')
j=s.index('\n\ndef inventory',i)
s=s[:i]+'''        frame = dict(f)
        normalized[s] = frame
        if s in NORA or s in EAST or "gp" in plane or "library" in f:
            cam = f["camera"]
            check(isinstance(cam,dict) and
                  all(math.isfinite(float(cam[k])) for k in ("x","y","z","yaw","pitch","bank","t")),
                  s+" invalid pose")
            lib = library_for(common["period"],common["quality"],common["weather"],f.get("selection"))
            check(f["library"]==lib and f["library_sha256"]==r["library_sha256"] and
                  f["resources"]==common["resources"] and type(f["serial"]) is int and f["serial"]>0,
                  s+" wrong frame route")
            if "selection" in f:
                check(f["selection"]["library"]==lib,s+" inconsistent selection")
            frame.pop("library_sha256")
            if s in NORA or s in EAST:
                tick = TICKS[NORA.index(s)] if s in NORA else int(s[-4:])-61
                check(common["period"] in (0,1) and common["weather"]==0 and
                      f["frame"]==tick and f["serial"]==tick+61 and
                      abs(float(cam["t"])-tick/30)<.00001 and
                      all(math.isfinite(float(cam[k])) for k in ("cx","cy","cz","gear","planar")),
                      s+" Nora tick/pose mismatch")
        check(("snapshot" in f)==("published" in f), s+" incomplete publication")
        if "snapshot" in f:
            token, effects = f["snapshot"], f["published"]
            check(isinstance(token,str) and token.strip() and isinstance(effects,dict) and
                  set(effects)>=set(EFFECTS) and all(v==token for v in effects.values()),
                  s+" stale/missing effect")
    check(len({"snapshot" in f for f in normalized.values()})==1,"mixed frame publication coverage")
    return signature, normalized
''' + s[j:]
i=s.index('    east = plan["series"]')
j=s.index('    if east:',i)
s=s[:i]+'''    east = plan["series"] == "nora-east"
    records = {r.get("record") is not None for r in plan["A"]+plan["B"]}
    check(len(records)==1,"mixed records")
    reg = plan.get("gp_registry")
    check(not reg or records=={True}, "GP registry requires capture records")
    if not reg and "gp" in plan["plane"] and plan["action"]=="cross":
        notes.append("control_same_gp_library: no approved candidate GP pair")
''' + s[j:]
s=s.replace('p.name.lower().endswith((".png",".gp219",".hit.npy"))','p.name.lower().endswith(tuple(suffixes))')
s=s.replace('signature = validate_record(record, shots, plan["plane"], role)','signature = validate_record(record, shots+(EAST if east else []), plan["plane"], role, reg)')
s=s.replace('record=record))','record=record, registry=reg))')
s=s.replace('    return a, FULL, None','''    miss = a[...,1] < 2
    check(not ((a[...,2:] != 0).any(axis=2) & miss).any(), f"dirty miss/no-ray {p}")
    check(not ((a[...,6:].view("<f4")==0).all(axis=2) & ~miss).any(), f"zero normal {p}")
    return a, FULL, None''')
s=s.replace('shot, r["record"])','shot, r["record"], r["registry"], r["label"][0])')
s=s.replace('s, r["record"])','s, r["record"], r["registry"], r["label"][0])')
s=s.replace('    code = 1 if report["reject"] else (2 if notes else 0)','''    if match is None:
        report["observed_only"], report["reject"] = report["reject"], []
    code = 1 if report["reject"] else (2 if notes else 0)''')
p.write_text(s)
p=Path("prepare.py")
s=p.read_text().replace('def rows(path):','def rows(path, count=690):').replace('len(data) == 690','len(data) == count')
s=s.replace('def nora_record(d, files):','def nora_record(d, files, east=False):')
s=s.replace('    check(entry["loaded"]','    check(entry["id"]==lib and entry["loaded"]')
s=s.replace('    frames = {}','    frames = {}\n    selected = 0')
s=s.replace('        if t["shot"] == "1":\n            shot = "Nora-"+f["id"]\n            check(shot == NORA[len(frames)], f"wrong shot {shot}")','''        if t["shot"]=="1" or (east and 550<=i+1<=579):
            if t["shot"]=="1":
                shot = "Nora-"+f["id"]
                check(shot == NORA[selected], f"wrong shot {shot}")
                selected += 1
            else:
                shot = f"GP-East/frame-{i+1:04d}"
                check(f["id"]=="04" and shot in EAST, "wrong eastern window")''')
s=s.replace('frames[shot] = dict(frame=tick, camera=', '''frames[shot] = dict(frame=tick, serial=i+1, library=int(x["library"]),
                library_sha256=x["library_sha256"], resources=x["resources"], camera=''')
s=s.replace('    # Build number','    check(set(frames)==set(NORA+(EAST if east else [])), "missing Nora pose")\n    # Build number')
s=s.replace('if series=="nora-east" or (d/"GP-East").exists():','if series=="nora-east":')
s=s.replace('observed = nora_record(d, files)','observed = nora_record(d, files, series=="nora-east")')
s=s.replace('    parser.add_argument("--out"','    parser.add_argument("--gp-registry",type=Path)\n    parser.add_argument("--out"')
s=s.replace('    from verify import manifest','    if args.gp_registry:\n        plan["gp_registry"] = read_json(args.gp_registry)\n    from verify import manifest')
p.write_text(s)
p=Path('nora_check.py')
s=p.read_text().replace('lib=dict(loaded','lib=dict(id=3,loaded')
p.write_text(s)
