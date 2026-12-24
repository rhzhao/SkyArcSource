from pathlib import Path
p=Path('core.py')
s=p.read_text().replace('-> R4','-> R5').replace('            raise primary from secondary','''            note = "rollback also failed: " + repr(secondary)
            if hasattr(primary, "add_note"):
                primary.add_note(note)
            else:
                primary.f4_cleanup_note = note''')
p.write_text(s)
p=Path('glass_patch.py')
p.write_text(p.read_text().replace('F4-R4','F4-R5').replace('f4_r4','f4_r5').replace('R4 Glass','R5 Glass'))
p=Path('patch.py')
s=p.read_text().replace('F4 R4','F4 R5').replace('F4-R4','F4-R5').replace('f4_r4','f4_r5')
a=s.index('    """Gate a pure RHS');b=s.index('    lines =',a)
s=s[:a]+'''    # Limit eligibility to the two known A1 def-use chains. In particular
    # a re-evaluated smoothstep, spatial bound or similar-looking ID is invalid.
    chains = {
        "_e1315": ("rock_3", "crags(p_72, footprint_1, noise_tex, repeat_samp)",
                   "metal::float3 outcrop = _e1315 *",
                   "c_23 = metal::mix(_e1324, outcrop, (0.84 * rock_3) * (1.0 - metal::smoothstep("),
        "_e86": ("rock_2", "crags(p_54, scale_1, noise_tex, repeat_samp)",
                 "metal::float3 ridge_3 = metal::mix(grass * trees, _e86 *",
                 "_e86 * ((0.65 + (0.48 * _e13)) + (0.31 * _e17)), rock_2);")
    }
    if ident not in chains:
        raise ValueError("unproved zero-weight site: " + ident)
    weight, call, use, mix = chains[ident]
    decl = "float " + weight + " = metal::smoothstep("
    read = "metal::float3 " + ident + " = " + call + ";"
    if (predicate != weight + " != 0.0" or default != "metal::float3(0.0)"
            or any(src.count(anchor) != 1 for anchor in (decl,read,use,mix))
            or not (src.index(decl) < src.index(read) < src.index(use) <= src.index(mix))
            or len(re.findall(r"\\b"+weight+r"\\s*=(?!=)",src)) != 1
            or len(re.findall(r"\\b"+ident+r"\\b",src)) != 2):
        raise ValueError("zero guard must use the exact original mix weight")
'''+s[b:]
s=s[:s.index('def _transition')]+s[s.index('def _scope'):]
s=s[:s.index('def _shore')]+s[s.index('def _runway'):]
s=s.replace('    orig = c._func(src, "city_floor")','''    if "f4Paving(" in src:
        raise ValueError("mutually exclusive pavement arms")
    orig = c._func(src, "city_floor")''')
s=s.replace('    fallback = c._edit(colors,','''    if (body.count("float rock_3 = metal::smoothstep(") != 1
            or len(re.findall(r"\\brock_3\\s*=(?!=)",body)) != 1
            or colors.count("if ((rock_3 * _e1365) > 0.001)") != 1
            or "vis_3" in colors[:colors.index(vis)]):
        raise ValueError("Pave normal/visibility dependency drift")
    rest = c._edit(c._edit(colors, vis, ""), street+"\\n", "")
    fallback = c._edit(rest,''').replace('    covered = vis + street + "\\n    c_23 = c_23 * _e1685.x;\\n"','    covered = "    c_23 = c_23 * _e1685.x;\\n"').replace('return c._edit(body, colors, gate +','return c._edit(body, colors, vis + street + "\\n" + gate +')
s=s.replace('    src = c._edit(src, hills, c._edit(hills, old, new))\n    night =','''    return c._edit(src, hills, c._edit(hills, old, new))


def _far_night(c, src):
    night =''')
s=s.replace('    if tag == "Sand":','    if tag == "FarNight":\n        return _far_night(c, _paving(c, src))\n    if tag == "Sand":')
s=s[:s.index('    if tag == "Fine":')]+s[s.index('    raise ValueError(tag)'):]
s=s.replace('    if tag == "Blend":\n        src = _transition(c,src,mode)\n    elif tag in ("Sand","City","Fine","Far"):','''    if tag in ("Shore","Fine","Blend"):
        raise ValueError("retired R4 negative control: "+tag)
    if tag == "RockPair":
        src = _pair(c,src,mode)
    elif tag in ("Sand","City","Far","FarNight"):''').replace('            elif tag == "Shore":\n                body = _shore(c,body)\n','')
s=s.replace('def transform_sand(','''def transform_far_night(src: str, mode="on") -> str:
    return _generate(src,mode,"FarNight")


def transform_rock_pair(src: str, mode="on") -> str:
    return _generate(src,mode,"RockPair")


def transform_sand(''')
p.write_text(s)
