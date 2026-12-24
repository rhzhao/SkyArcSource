from edit import *
sub("registry.py",'        expected=hashes','''        require(reg.get("payload")=="G1","missing diagnostic payload identity")
        expected=reg["candidate_slots"]
        require(reg["inactive_slots_measured"] is False,"non-active GP slots cannot be measured here")''')
sub("registry.py",'    return classify(r,expected)','''    return classify(r,expected,arm=reg.get("target_arm"))''')
sub("registry.py",'    require(set(reg)==keys,','''    if reg.get("payload")=="G1":
        keys.update(("candidate_slots","inactive_slots_measured"))
    require(set(reg)==keys,''')
sub("registry.py",'    for k in keys-{"library","target_arm","payload","m1_text"}:', '    for k in keys-{"library","target_arm","payload","m1_text","candidate_slots","inactive_slots_measured"}:')
sub("registry.py",'        require(reg["candidate_gp_sha"] not in forbidden,"invalid G1 diagnostic")','''        slots=reg["candidate_slots"]
        require(len(set(slots.values()))==5 and not set(slots.values()).intersection(forbidden),
                "invalid G1 diagnostic or inactive slot reuse")''')
sub("registry.py",'    p.add_argument("--m1",','''    p.add_argument("--approval-sha256",help="external SHA of the original five-slot approval, mandatory for G1")
    p.add_argument("--m1",''')
sub("registry.py",'    reg["m1_text"]=args.m1.read_bytes().decode()','''    if reg.get("payload")=="G1":
        require(args.approval.resolve()!=args.m1.resolve() and digest(args.approval)==args.approval_sha256,
                "need a separately pinned G1 slot approval")
        reg["inactive_slots_measured"]=False
    reg["m1_text"]=args.m1.read_bytes().decode()''')
sub("registry.py",'receipt["mode"]=="on"','receipt["mode"]==("split" if reg["target_arm"] in ("GS","FS") else "on")')
sub("r3_controls.py",'registry.bound_receipt(dict(library=3,candidate_gp_sha=sha,m1_text=text,','''registry.bound_receipt(dict(library=3,candidate_gp_sha=sha,m1_text=text,
                                   payload="G1",candidate_slots=hashes,inactive_slots_measured=False,''')
sub("r4_controls.py",'return dict(tool="msl219 R4",mode="on"', '''return dict(tool="msl219 R5",schema=5,blind=["synthetic"],mode="on",
                frozen_from=dict(kind="readback",sha256="a"*64,tool="msl219 R5")''')
sub("r4_controls.py",'("main","mirror","shadow","foliage","trace","hit","geometry","materials","lights")','__import__("verify").EFFECTS')
sub("r4_controls.py",'inst["objects"]["trace"],b["main"]["ray"]','inst["objects"]["trace"],s["shadow"],s["mirror"],s["foliage"],b["main"]["ray"]')
sub("r4_controls.py",'    save(data/"photos219.json",dict(meta,lab=lab))','''    crc={n:f"{zlib.crc32((data/n).read_bytes()):08x}" for n in ("flight.csv","route218.csv","21.png")}
    save(data/"photos219.json",dict(meta,lab=lab,schema=1,interrupted=False,selectors=1,
         end_low_power=0,model="CPU",os="fixture",gpu="CPU",files_crc32=crc))''')
sub("period_lock.py","from verify import check, digest, read_json, save","from verify import check, digest, read_json, save, EFFECTS\nfrom gp import library_for")
sub("period_lock.py","0<=mask<32","1<=mask<32")
sub("period_lock.py",'    owners={}', '''    check(review["night_policy"]=="chain" and not review["fallback_slots"],
          "the full source must be one canonical five-slot family")
    owners={}''')
sub("period_lock.py",'canonical_hw_sha256=arm["hardware"],m1_sha256=review["sha256"]','''canonical_hw_sha256=arm["hardware"],m1_sha256=review["sha256"],
                source_grade=review["static_grade"],source_slots=arm,night_policy=review["night_policy"]''')
sub("period_lock.py",'stamp["weather"]==0','stamp["weather"] in range(3)')
sub("period_lock.py",'main=1 if q==2 or mixed else (2,3,1,4)[p]','main=1 if mixed else library_for(p,q,stamp["weather"])')
sub("period_lock.py",'    effects=("main","mirror","shadow","foliage","trace","hit","geometry","materials","lights")','    effects=EFFECTS')
sub("period_lock.py",'    try:\n        plan=policy','''    try:
        check(not args.stamp or not args.stamp.samefile(args.m1),"same file cannot prove a policy")
        plan=policy''')
sub("period_lock.py",'missing=["C03_period_seal"','missing=["independent_freeze","C03_period_seal"')
sub("gc3_sources.py",'and obj["world"]==s["world"] and obj["trace"]==trace,','and obj["world"]==s["world"],')
sub("gc3_sources.py",'        readers.append(binding["mirror"]["ray"])','        readers.extend([binding["mirror"]["ray"],s["mirror"]])')
sub("gc3_sources.py",'        readers.append(binding["shadow_ray"])','        readers.extend([binding["shadow_ray"],s["shadow"],s["foliage"]])')
sub("gc3_sources.py",'    if any("scene_snapshot_id" in r for r in readers):','''    initial=obj["trace"]
    rebuilt=initial!=trace
    if rebuilt:
        # An install object is immutable. A separate commit records the current Trace.
        check(positive(initial["generation"]) and trace["generation"]>initial["generation"]
              and src.get("committed_trace")==trace,"unbound local Trace rebuild")
    if "committed_trace" in src:
        check(src["committed_trace"]==trace,"stale current Trace")
    if rebuilt or "committed_trace" in src or any("scene_snapshot_id" in r for r in readers):''')
sub("gc3_sources.py",'              and type(inst.get("trace_generation")) is int and inst["trace_generation"]==trace["generation"],','''              and type(inst.get("trace_generation")) is int and inst["trace_generation"]==trace["generation"],''')
