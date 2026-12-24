from pathlib import Path
def edit(name,pairs):
    file=Path(name)
    s=file.read_text()
    for old,new in pairs:
        assert s.count(old)==1,(old,s.count(old))
        s=s.replace(old,new)
    file.write_text(s)
edit("group_gate.py",[
("from hashlib import sha256","from hashlib import sha256\nimport json"),
("    previous=-1","    previous=None\n    previous_scene=0"),
("                or frame<=previous or not _id(sub) or sub in submissions\n                or type(scene) is not int or scene<=0 or type(commands) is not list or not commands):",
"""                or frame<0 or (previous is not None and frame!=previous+1)
                or not _id(sub) or sub in submissions or type(scene) is not int
                or scene<=0 or scene<previous_scene or type(commands) is not list or not commands):"""),
("        run_id,previous=run,frame","        run_id,previous,previous_scene=run,frame,scene"),
("def _bindings(ticket,",'''def _sealed(registration, registration_sha256):
    # The expected digest is mandatory trusted input from the pre-run registrar.
    # Never accept a digest inside observed or derive the expected value here.
    if (type(registration_sha256) is not str
            or not re.fullmatch(r"[0-9a-f]{64}",registration_sha256)):
        return False
    try:
        wire=json.dumps(registration,sort_keys=True,separators=(",",":"),
                        ensure_ascii=True,allow_nan=False).encode("ascii")
    except (TypeError, ValueError, OverflowError):
        return False
    return sha256(wire).hexdigest()==registration_sha256


def _bindings(ticket,'''),
("required_id=None, registration=None):","required_id=None, registration=None,\n           registration_sha256=None):"),
("The collector must supply the full sealed registration.","C03 supplies the pre-run digest independently of the collector."),
('    if (type(observed) is not dict or set(observed)!=', '''    if not _sealed(registration,registration_sha256):
        errors.append("registration_sha256")
        return verdict()
    if (type(observed) is not dict or set(observed)!=''')])
edit("verify.py",[
('    bad = good = 0\n    for platform, states', '''    bad = good = 0
    def preregister(rows):
        # Synthetic registrar freezes the ticket list before constructing readbacks.
        return hashlib.sha256(json.dumps(rows,sort_keys=True,separators=(",",":")).encode("ascii")).hexdigest()
    for platform, states'''),
('        obs=sample(plan,ticket)','        ticket_pin=preregister([ticket])\n        obs=sample(plan,ticket)'),
('        def test(accept, obj=obs, ref=expected, *, run=None, registration=None, **kw):','        def test(accept, obj=obs, ref=expected, *, run=None, registration=None, pin=ticket_pin, reason=None, **kw):'),
('registration=registration, **args)','registration=registration, registration_sha256=pin, **args)\n            if reason:\n                assert result["reasons"]==[reason], result'),
('                    actual=sample(cfg,reg)','                    reg_pin=preregister([reg])\n                    actual=sample(cfg,reg)'),
('actual,plan=cfg,registration=[reg])','actual,plan=cfg,registration=[reg],pin=reg_pin)'),
('required_id=wrong,registration=[reg])','required_id=wrong,registration=[reg],pin=reg_pin)'),
('        invalid=sample(night_cfg,nt)','        night_pin=preregister([nt])\n        invalid=sample(night_cfg,nt)'),
('plan=night_cfg,registration=[nt])','plan=night_cfg,registration=[nt],pin=night_pin)'),
('        run=dict(run_id=ticket["run_id"],closed=True,frames=[obs,sample(plan,schedule[1])])','        full_pin=preregister(schedule)\n        run=dict(run_id=ticket["run_id"],closed=True,frames=[obs,sample(plan,schedule[1])])'),
('def batch(ok=False,data=run,reg=schedule,**kw):\n            test(ok,run=data,registration=reg,**kw)','def batch(ok=False,data=run,reg=schedule,pin=full_pin,**kw):\n            test(ok,run=data,registration=reg,pin=pin,**kw)'),
('        test(True,sample(plan,single),registration=[single])','        single_pin=preregister([single])\n        test(True,sample(plan,single),registration=[single],pin=single_pin)'),
('        data=dict(run,frames=[obs,sample(plan,advanced[1])])\n        batch(True,data,advanced,scene_epoch=None)\n        batch(False,run,advanced,scene_epoch=None)', '''        advanced_pin=preregister(advanced)
        data=dict(run,frames=[obs,sample(plan,advanced[1])])
        batch(True,data,advanced,pin=advanced_pin,scene_epoch=None)
        batch(False,run,advanced,pin=advanced_pin,scene_epoch=None)
        # All internal stamps and command completions match. Even a matching
        # digest cannot authorize a rollback, a gap or a frame renumbering.
        for invalid_schedule in (advanced+[registered(plan,2)], [ticket,registered(plan,2)]):
            invalid_pin=preregister(invalid_schedule)
            stale=dict(run,frames=[sample(plan,t) for t in invalid_schedule])
            batch(False,stale,invalid_schedule,pin=invalid_pin,scene_epoch=None,reason="registration")
        # Keep the original registrar's pin. A selected success subset, a
        # new self-consistent scene or a collector's own digest cannot replace it.
        for subset in ([ticket],[schedule[1]],advanced):
            selected=dict(run,frames=[sample(plan,t) for t in subset])
            batch(False,selected,subset,scene_epoch=None,reason="registration_sha256")
        for bad_pin in (None,"","0"*64,full_pin.upper(),full_pin+"\\n",full_pin.encode(),True):
            batch(pin=bad_pin,reason="registration_sha256")
        batch(data=dict(run,registration_sha256=full_pin),pin=None,reason="registration_sha256")
        batch(data=dict(run,registration_sha256=full_pin),reason="run_incomplete")'''),
('"run_id","frame_index","submission_id","required_commands","completed_commands","visibility"', '"run_id","frame_index","submission_id","registration_sha256","registered_count","previous_scene_epoch","required_commands","completed_commands","visibility"')])
