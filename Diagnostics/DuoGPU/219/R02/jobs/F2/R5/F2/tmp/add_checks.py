from pathlib import Path
p=Path("verify.py")
s=p.read_text().replace('types={"probe":','types={"fog":{},"probe":')
i=s.index('    assert s.startswith(orig.split("    bool _e60 =")')
j=s.index('    require_order(s,"district_normal',i)
s=s[:i]+'''    prefix=orig.split("    metal::float4 _e70 =")[0]
    unused={"foam_1","froth_color","surface","exposed","reflectedSky"}
    kept=[l for l in prefix.splitlines(True) if not any(" "+n+" =" in l for n in unused)]
    assert len(prefix.splitlines())-len(kept)==5
    assert s.startswith("".join(kept))
    assert "bool _e60 = at_night(g);" in s and "f2Gain" not in s
    assert "float jet_1 = 1.0;" in s and "float contact_1 = 1.0;" in s
    assert s.count("jet_1 =")==s.count("contact_1 =")==1
    assert "vis_3 = _e128 * _e131;" in s
    assert "landing_1" not in s
''' + s[j:]
i=s.index("def check(a,z,mode,variant):")
s=s[:i]+Path("tmp/checks").read_text()+"\n\n"+s[i:]
s=s.replace('    if variant=="entry":\n        check_entry','    if variant=="fog":\n        check_fog(a,z,mode)\n    elif variant=="entry":\n        check_entry')
s=s.replace('    elif v=="entry":\n        alter','''    elif v=="fog":
        for x,y in (("s_22.paint.w == 31.0","material_1 == 31.0"),
                    ("metal::abs(_e2559) < 0.58","metal::abs(_e2559) <= 0.58"),
                    ("_e2551 * _e2549.x","_e2551"),("light_5 * _e2361","light_5"),
                    ("f2Mapped = tonemap(f2Haze)","f2Mapped = tonemap(c_23)")):
            alter(x,y,"landscape")
        if mode=="on":
            alter("if (f2Ready)","if (true)","landscape")
            alter("f2Rgb = _e2365;","f2Rgb = c_23;","landscape")
            alter("f2Rgb = _e2569;","f2Rgb = _e2365;","landscape")
            alter("fog(f2Rgb, s_22.p","fog(f2Rgb, p_72","landscape")
        else:
            alter("f2Side = _e2569","f2Side = _e2365","landscape")
    elif v=="entry":
        alter''')
s=s.replace('        alter("f_3.part = 3.5;","f_3.part = 7.0;")','''        alter("f_3.part = 3.5;","f_3.part = 7.0;")
        alter("f_2.part = 3.5;","f_2.part = s_16.part;")
        alter("metal::cross(_e3, _e4)","metal::cross(_e4, _e3)","district_normal")
        alter("(s_17.p.y + _e6) < 0.0","(s_17.p.y + _e6) <= 0.0","facade_clip_fs")''')
s=s.replace('("f2Gain == 0.0","f2Gain < 0.0")','''("bool _e60 = at_night(g);","bool _e60 = (g.sun.w == 0.0);"),
                        ("vis_3 = _e128 * _e131;","vis_3 = _e131;"),
                        ("metal::fwidth(s_22.local)","(s_22.paint.w > 0.3125 ? metal::fwidth(s_22.local) : s_22.local)")''')
s=s.replace('    result["preset_count"]=selection_tests()', '''    result["preset_count"]=selection_tests()
    result["fog_boundaries"]=fog_boundaries()
    result["guard_rejected"]=guard_tests(a)''')
i=s.index('            for name in set(re.findall(')
j=s.index('            summary["chain_mutants_rejected"]',i)
s=s[:i]+'''            summary["night_policy"]=check_night(a,z,mode,v)
            if v in ("entry","fog"):
                damaged=dict(z)
                damaged["night"]+="\\\\n"
                rejects(check_night,a,damaged,mode,v)
''' + s[j:]
s=s.replace('                for other,_,_ in BUILDS.values():\n                    rejects(other.transform,s,"split")\n                    rejects(other.transform,s,"on")','''                unchanged=lib=="night" and v in ("entry","fog")
                assert (s==a[lib])==unchanged
                if not unchanged:
                    for other,_,_ in BUILDS.values():
                        rejects(other.transform,s,"split")
                        rejects(other.transform,s,"on")''')
s=s.replace('                summary["libraries"][lib]=dict(delta_bytes=', '''                if unchanged:
                    assert all(mod.transform(s,m)==s for m in ("on","split"))
                    summary["libraries"][lib]=dict(delta_bytes=0,mutants_rejected=0,original=True)
                    continue
                summary["libraries"][lib]=dict(delta_bytes=''')
s=s.replace('            if v=="power":\n                change=', '''            if v in ("entry","fog") and lib=="night":
                assert left==right==a[lib]
                continue
            if v=="fog":
                assert left.replace(fn(left,"landscape"),fn(right,"landscape"))==right
            elif v=="power":
                change=''')
s=s.replace('        for name in group_gate.SCENE:', '''        night_cfg=dict(period=3,quality=1,weather=0,visibility=0)
        idx,frame=group_gate.preset(platform,**night_cfg)
        frame["sun"][3]=boundary.f(1e-7)
        test(False,dict(obs,frame=frame,lib_id=idx,active_sha256=expected[group_gate.LIBRARY[idx]]),plan=night_cfg)
        for name in group_gate.SCENE:''')
p.write_text(s)
