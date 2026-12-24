from edit import *
sub("r5_controls.py",'    print("OK clear, sea fog, gusts and required effects")','''    stamp.update(run="CPU",serial=61)
    obs={k:v for k,v in stamp.items() if k not in ("policy","requested","owner")}
    witness=dict(schema="M5-independent-observation-1",policy_sha256=wire.fingerprint(cfg),observed=obs)
    s=root/"stamp.json"
    w=root/"witness.json"
    save(s,stamp)
    save(w,witness)
    pin=digest(w)
    check(period_lock.corroborate(cfg,s,w,pin)["status"]=="REVIEW_REQUIRED","self-approval")
    block("same file witness",lambda:period_lock.corroborate(cfg,s,s,digest(s)))
    block("no external witness",lambda:period_lock.corroborate(cfg,s,None,None))
    block("wrong witness pin",lambda:period_lock.corroborate(cfg,s,w,"0"*64))
    s.write_text(json.dumps(dict(stamp,serial=62)))
    block("stale witness",lambda:period_lock.corroborate(cfg,s,w,pin))
    print("OK clear, sea fog, gusts and required effects")''')
