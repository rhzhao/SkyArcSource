from pathlib import Path
p=Path("check.py")
s=p.read_text().replace("F4 R4","F4 R5").replace('"Shore":patch.transform_shore, ','').replace('"Fine":patch.transform_fine, "Blend":patch.transform_blend,','"FarNight":patch.transform_far_night, "RockPair":patch.transform_rock_pair,')
s=s.replace('            assert str(primary.__cause__)=="injected cleanup failure"','''            assert primary.__cause__ is None
            notes=getattr(primary,"__notes__",[getattr(primary,"f4_cleanup_note","")])
            assert "injected cleanup failure" in notes[-1]''')
s=s.replace('    if tag!="Far" or mode=="split":\n        unchanged+=["night_scene","hills"]','''    if tag!="Far" or mode=="split":
        unchanged.append("hills")
    if tag!="FarNight" or mode=="split":
        unchanged.append("night_scene")
    unchanged.append("crags")''').replace('("ridge_color","F4"),("crags","Fine"),','("ridge_color","F4"),')
s=s.replace('if tag in ("Pave","Far")','if tag in ("Pave","Far","FarNight")')
a=s.index('    if tag=="Blend":');b=s.index('    assert "f4BlendHills"',a)
s=s[:a]+'''    if tag=="RockPair":
        near=c._func(out,"f4PairNear")
        far=c._func(out,"f4PairFar")
        ridge=c._func(out,"f4PairRidge")
        hills=c._func(out,"f4PairHills")
        land=c._func(out,"landscape")
        orig=c._func(src,"crags")
        assert near.replace("inline metal::float3 f4PairNear(\\n    thread F4RockData& data,", "metal::float3 crags(").replace(
            "    data = F4RockData {patina_1, stone_2, _e110, _e82, splits, ledge};\\n","")==orig
        assert patch._line(c,orig,"float fine =") in far and patch._line(c,orig,"return ((") in far
        assert "noise(" not in far and "noise3_(" not in far
        assert "f4Slopes(" not in out and "f4Paving(" not in out
        if mode=="on":
            ridge=c._edit(ridge,"f4PairFar(data, scale_1)","crags(p_54, scale_1, noise_tex, repeat_samp)")
        assert ridge.replace("inline metal::float3 f4PairRidge(\\n    F4RockData data,","metal::float3 ridge_color(")==c._func(src,"ridge_color")
        assert hills.replace("inline metal::float4 f4PairHills(\\n    F4RockData data,","metal::float4 hills(").replace(
            "f4PairRidge(data, p_70,","ridge_color(p_70,")==c._func(src,"hills")
        assert land.replace("            F4RockData f4Data = {};\\n","").replace("f4PairNear(f4Data, p_72,","crags(p_72,").replace(
            "f4PairHills(f4Data, s_22,","hills(s_22,")==c._func(src,"landscape")
        assert out.count("f4PairNear(")==out.count("f4PairRidge(")==out.count("f4PairHills(")==2
        return
'''+s[b:]
s=s.replace('assert out.count("f4Paving(")==(2 if tag=="Pave" else 3)','assert out.count("f4Paving(")==2\n        reject(patch._paving,c,out)')
s=s.replace('        if tag=="Far":','        if tag in ("Far","FarNight"):').replace('                a,b=c._func(src,name),c._func(out,name)','                if (tag=="Far")!=(name=="hills"): continue\n                a,b=c._func(src,name),c._func(out,name)').replace('            assert "if ((airport &&','            if tag=="FarNight": assert "if ((airport &&')
s=s.replace('slopes.count("vis_3 = _e1382 *")==2','slopes.count("vis_3 = _e1382 *")==1\n            assert slopes.index("street_contact(")<slopes.index("bool f4Checked")')
s=s.replace('("Fine","Sand","City","Far")','("FarNight","Sand","City","Far")').replace('elif tag!="Far":','elif tag in ("Sand","City"):').replace('{"Fine":"crags","Sand"','{"Sand"')
s=s.replace('        lock["libraries"][lib]={"input":sha(src.encode())}', '''        # The two rejected Shore and two Fine reads cannot use a rederived
        # predicate. Test a valid consumer, an edited consumer and a wrong SSA.
        slopes=c._func(patch.transform(src,"split"),"f4Slopes")
        for fn in (patch.transform_shore,patch.transform_fine,patch.transform_blend):
            assert fn(src,"off")==src
            for mode in ("split","on"): reject(fn,src,mode)
        for ident in ("_e1395","_e1536","_e82","_e110"):
            reject(patch._guard,c,slopes if ident in ("_e1395","_e1536") else c._func(src,"crags"),
                   ident,"close != 0.0")
        for block,site,weight,token in ((slopes,"_e1315","rock_3","0.84 * rock_3"),
                                       (c._func(src,"ridge_color"),"_e86","rock_2",", rock_2);")):
            reject(patch._guard,c,block,site,"recomputed != 0.0","metal::float3(0.0)")
            reject(patch._guard,c,c._edit(block,token,"altered"),site,weight+" != 0.0","metal::float3(0.0)")
        reject(patch._pave,c,c._edit(slopes,"rock_3 * _e1365","other * _e1365"))
        lock["libraries"][lib]={"input":sha(src.encode())}''')
s=s.replace('    print("PASS A1 seven','    print("PASS same-weight guards, retired controls rejected, one street loop, split day/night, pair call sites")\n    print("PASS A1 seven')
p.write_text(s)
