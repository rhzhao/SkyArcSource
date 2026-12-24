exec(open('tmp/change.py').read().split("change('selection'")[0])
change('period_lock','    town=5 if mixed else main','''    if p==3 and q==1:
        check(stamp.get("night_loaded") is mixed,"missing or contradictory town load")
    town=5 if mixed else main''')
change('period_lock','fields+=("nocturnal_loaded",)','fields+=("nocturnal_loaded","night_loaded")')
change('r7_controls','nocturnal_loaded=full,actual=', 'nocturnal_loaded=full,night_loaded=not full,actual=')
change('r7_controls','        print("OK expected main/town",main,town)','''        for wrong in (None,full):
            blocked("town load "+str(wrong),"contradictory town load",lambda:period_lock.observe(
                cfg,dict(stamp,night_loaded=wrong)))
        print("OK expected main/town",main,town)''')
change('gi_protocol','    mixed=night and not full','''    if night:
        check(full is not None and lab["libs"].get("night",{}).get("loaded") is (not full),
              "night PSO missing or both loaded")
    mixed=night and not full''')
change('r3_controls','    print("OK all period/q combinations and recorded mixed town")','''    for full,extra in ((True,True),(False,False),(False,None)):
        bad=deepcopy(fallback)
        bad["libs"]["nocturnal"]["loaded"]=full
        bad["libs"]["night"]["loaded"]=extra
        blocked("night load "+str((full,extra)),lambda:wire.select(night,bad,dict(weather="0")))
    print("OK all period/q combinations and recorded mixed town")''')
change('audit','        if selection.visibility(f,r,csv=True) not in (None,visibility):','''        climates=[f,r]+([trace[i-1]] if trace else [])
        if selection.visibility(*climates,csv=True) not in (None,visibility):''')
change('audit','        if "weather" in r:\n            check(r["weather"]==str(weather),why+" route weather conflict")','''        for observation in climates[1:]:
            check(observation.get("weather",str(weather))==str(weather),why+" route or Nora weather conflict")''')
change('r7_controls','def stage_case(root,w,lib,wrong_row=False):','def stage_case(root,w,lib,wrong_row=False,visibility=0):')
change('r7_controls','weather=w,visibility=0,model=', 'weather=w,visibility=visibility,model=')
change('r7_controls','    blocked("nonclear stage lib 3"', '''    for vis in (1,2,3):
        ok=stage_case(tmp/f"fog-{vis}",0,2,visibility=vis)
        check(ok["library"]==2,"wrong visible fog stage")
        print("OK 690 stage rows, weather=0 visibility",vis,"library",ok["library"])
    blocked("nonclear stage lib 3"''')
change('r8_controls','    put(d,good)\n    p=d/"flight.csv"','''    put(d,good)
    route=d/"route218.csv"
    original_route=route.read_bytes()
    for lib in ("0","1"):
        row=next(csv.DictReader(original_route.decode().splitlines()))
        row["library"]=lib
        with route.open("w") as out:
            writer=csv.DictWriter(out,fieldnames=row)
            writer.writeheader()
            writer.writerow(row)
        put(d,app_for(d))
        for fn in (regular,direct):
            blocked(fn.__name__+" observed "+lib,"真实回退",fn)
    route.write_bytes(original_route)
    put(d,good)
    p=d/"flight.csv"''')
change('r8_controls','    check(ledger["planned"]==5','    check(ledger["planned"]==5')
