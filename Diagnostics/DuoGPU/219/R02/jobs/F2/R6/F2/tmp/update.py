from pathlib import Path
p=Path("verify.py")
s=p.read_text()
i=s.index("        obs = dict(frame=")
j=s.index("fixed_sha256=",i)
s=s[:i]+"        template = dict("+s[j:]
i=s.index("        def test(accept, obj=obs")
j=s.index('            assert result["valid_sample"]',i)
s=s[:i]+Path('tmp/registration').read_text()+s[j:]
i=s.index('                    actual=dict(obs,frame=frame')
j=s.index('        for key,val in (("period",0)',i)
s=s[:i]+'''                    reg=registered(cfg,0)
                    actual=sample(cfg,reg)
                    test(not (period==3 and variant in ("entry","fog")),actual,plan=cfg,registration=[reg])
                    wrong=3 if k==1 else 1
                    test(False,dict(actual,lib_id=wrong,active_sha256=expected[group_gate.LIBRARY[wrong]]),plan=cfg,required_id=wrong,registration=[reg])
''' +s[j:]
i=s.index('        test(False,dict(obs,frame=frame,lib_id=idx')
j=s.index('        for name in group_gate.FROZEN:',i)
s=s[:i]+'''        nt=registered(night_cfg,0)
        invalid=sample(night_cfg,nt)
        invalid["frame"]=frame
        invalid["route"]["frame"]=frame
        test(False,invalid,plan=night_cfg,registration=[nt])
''' +Path('tmp/cross').read_text()+s[j:]
i=s.index('    require_order(s,"district_normal("')
j=s.index('    lit=section(s,',i)
s=s[:i]+'''    require_order(s,"district_normal(","metal::fwidth(","if (_e60)","night_scene(",
                  "bool _e90 = no_direct_sun(g);","if (!(_e90)) {","flight_sun(","crown_sun(",
                  "district_shadow(","town_sun(","building_eclipse(","c_23 = s_22.paint.xyz;",
                  "fbm(","sun_visibility(","paint.w == 51.0","paint.w == 52.0","paint.w == 47.0",
                  "paint.w == 53.0","paint.w == 49.0","float material_1 =","kovik_surface(",
                  "facade_glass(","district_paving(","ground_radiance(")
    direct=section(s,"    bool _e90 =","    if (s_22.paint.w == 51.0)")
    # Construct the original straight path by eliminating only proven-false guards.
    source=section(orig,"    bool _e90 =", "    if (s_22.part == 7.0)")
    for start,end in [("    float _e99 =","    if (!(_e90))"),
                      ("        if (landing_1)", "        float _e131 ="),
                      ("        if ((((((base_5","        float _e163 ="),
                      ("        if (((s_22.part == 7.0)", "        bool _e199 =")]:
        source=source.replace(section(source,start,end),"")
    assert direct==source.replace("(landing_1 ? 1.0 : _e128)","_e128")
    assert s=="".join(kept)+direct+s[s.index("    if (s_22.paint.w == 51.0)"):]
    unlit=section(s,"    if (s_22.paint.w == 51.0)", "    float material_1 =")
''' +s[j:]
i=s.index('            for x,y in (("metal::fwidth(s_22.local)"')
s=s[:i]+'''            item=fn(z,"f2_facade_landscape")
            unlit=section(item,"    if (s_22.paint.w == 51.0)", "    float material_1 =")
            for point in ("    bool _e90 =","        float _e131 =","        float _e163 ="):
                changes.append(z.replace(item,item.replace(unlit,"").replace(point,unlit+point)))
            alter("leafDepth.sample_compare(","shadow_tex.sample_compare(","canopy_visibility")
            alter("shadow_tex.sample_compare(","leafDepth.sample_compare(","flight_sun")
            alter("district_depth.sample_compare(","leafDepth.sample_compare(","district_shadow")
''' +s[i:]
p.write_text(s)
