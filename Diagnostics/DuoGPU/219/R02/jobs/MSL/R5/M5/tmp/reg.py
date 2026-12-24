from edit import *
sub("registry.py","import re\n","import re\nimport os\n")
sub("registry.py","def validate(reg):","def validate(reg,approval_sha256=None):")
sub("registry.py",'''        keys.update(("candidate_slots","inactive_slots_measured"))''','''        from verify import unique
        keys.update(("candidate_slots","inactive_slots_measured","approval_text"))
        raw=reg["approval_text"]
        pin=approval_sha256 or os.environ.get("M5_G1_APPROVAL_SHA256")
        require(isinstance(raw,str) and hashlib.sha256(raw.encode()).hexdigest()==pin,
                "G1 needs an independent, pinned original approval")
        external=json.loads(raw,object_pairs_hook=unique)
        projected={k:v for k,v in reg.items() if k not in ("m1_text","inactive_slots_measured","approval_text")}
        require(json.dumps(external,sort_keys=True)==json.dumps(projected,sort_keys=True),
                "registration diverges from pinned approval")''')
sub("registry.py",'"m1_text","candidate_slots","inactive_slots_measured"}:', '"m1_text","candidate_slots","inactive_slots_measured","approval_text"}:')
sub("registry.py",'        reg["inactive_slots_measured"]=False','''        reg["inactive_slots_measured"]=False
        reg["approval_text"]=args.approval.read_bytes().decode()''')
sub("registry.py",'    validate(reg)\n    receipt=read_json(args.m1)','    validate(reg,args.approval_sha256)\n    receipt=read_json(args.m1)')
span('registry.py','    receipt=read_json(args.m1)','    require(digest(args.source)', '''    require(reg["m1_sha"]==digest(args.m1),"M1 changed while reading")
''')
sub("crossread.py",'frozen=peer_receipts/(("read-" if prefix=="plane" else "read")+file.stem.replace(prefix,"" if prefix!="plane" else "plane")+".json")','frozen=peer_receipts/(("read-plane" if prefix=="plane" else "read")+name+"-"+arm+".json")')
sub("strata.py","from gi_protocol import fingerprint\n","")
sub("stratify.py","from launch import arguments, check_app, check_logged_rt, export_hashes, library_summary","from launch import arguments, check_app, check_logged_rt, export_hashes")
sub("stratify.py",'    if (d/"photos219.json").exists():\n        fixed_record(d,{s+".png":digest(d/(s+".png")) for s in shots})','''    if (d/"photos219.json").exists():
        fixed_record(d,{s+".png":digest(d/(s+".png")) for s in shots})''')
sub("stratify.py",'    out=dict(common=recs[0]["common"],labels=labels,arms=[r["arm"] for r in recs],','''    out=dict(common=recs[0]["common"],labels=labels,arms=[r["arm"] for r in recs],''')
sub("launch.py",'    check(not d.is_symlink() and not (root/"complete.json").is_symlink(),"aliased export")','''    check(not d.is_symlink() and not (root/"complete.json").is_symlink(),"aliased export")
    check(all(not p.exists() and not p.is_symlink() for p in (root/"m5.json",d/"m5.json")),
          "manual export overlay")''')
sub('launch.py','    check(type(app["schema"]) is int and app["schema"]==1 and app["lab"]["schema"]==1 and','''    check(type(app["schema"]) is int and app["schema"]==1 and type(app["lab"]["schema"]) is int and
          app["lab"]["schema"]==1 and type(app["quality"]) is int and type(app["period"]) is int and''')
sub("launch.py",'        if verify_data or k in mandatory:', '        if verify_data or k in mandatory:')
sub("launch.py",'    check(meta["mode"]', '    check(meta["mode"]',0)
