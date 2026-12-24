from pathlib import Path
for filename in ('patch.py','page_patch.py'):
    p=Path(filename)
    s=p.read_text()
    start=s.index('_END = ')
    s=s[:start]+'''_END = "                                } else {\\n"


def _arm(land):
    """Cut at the matching outer else. Never infer the end from a temporary."""
    _, rest = _cut(land, _START)
    depth = 1
    for i, line in enumerate(rest.splitlines(keepends=True)):
        if depth == 1 and line == _END:
            return "".join(rest.splitlines(keepends=True)[:i])
        depth += line.count("{") - line.count("}")
        _check(depth >= 1, "facade block ended without its else")
    raise ValueError("F1: unclosed 3.5 dispatch")


''' + s[s.index('\n',start)+1:]
    if filename=='patch.py':
        s=s.replace("    _, rest = _cut(land, _START)\n    branch, _ = _cut(rest, _END)","    branch = _arm(land)")
        s=s.replace("    _, invoke = _cut(dispatch, _START)\n    invoke, _ = _cut(invoke, _END)","    invoke = _arm(dispatch)")
    else:
        s=s.replace("textwrap.dedent(_cut(_cut(land, _START)[1], _END)[0])","textwrap.dedent(_arm(land))")
        s=s.replace('_RADIANCE = "    metal::float3 _e3031 = c_23;"',r'''
def _anchor(s, pattern):
    hits = list(re.finditer(pattern, s, re.MULTILINE))
    _check(len(hits)==1, "non-unique structure " + pattern)
    return hits[0].group()


def _radiance(land):
    return _anchor(land, r"^    metal::float3 \w+ = c_23;$(?=\n    metal::float3 \w+ = n_27;\n    float \w+ = vis_3;)")
''')
        s=s.replace('_PAVE_ARGS = "s_22.paint, p_72, footprint_1, _e2526, light_5 * _e2527"\n','')
        s=s.replace('    paving = _section(linear, "metal::float3 _e2526 = n_27;\\n", tests[8])',r'''    entry = _anchor(linear, r"^metal::float3 \w+ = n_27;\n(?=float \w+ = vis_3;\nmetal::float3 \w+ = district_paving\()")
    paving = _section(linear, entry, tests[8])''')
        s=s.replace('    prologue += _section(land, "    if (landing_1) {\\n        float _e3030", _RADIANCE)',r'''    landing = _anchor(land, r"^    if \(landing_1\) \{\n        float \w+ = gear_contact\(")
    prologue += _section(land, landing, _radiance(land))''')
        start=s.index('    paving = _once(paving, "district_paving(')
        s=s[:start]+r'''    n = _anchor(paving, r"^metal::float3 \w+ = n_27;$").split()[1]
    vis = _anchor(paving, r"^float \w+ = vis_3;$").split()[1]
    args = "s_22.paint, p_72, footprint_1, " + n
    paving = _once(paving, "district_paving(" + args + ", light_5 * " + vis + ", " + _PAVE_BIND + ")",
                   "f1_core_paving(" + args + ", noise_tex, repeat_samp)")
''' + s[s.index('    body += paving',start):]
        s=s.replace('    ground = _section(land, _RADIANCE, "    metal::float3 _e3051 = fog(")',r'''    ground = _section(land, _radiance(land), _anchor(land, r"^    metal::float3 \w+ = fog\(lit_9,"))''')
        s=s.replace('    bond = _section(a, "                                float _e1137 = curb_line(",',r'''    bond = _section(a, _anchor(a, r"^ {32}float \w+ = curb_line\(metal::fract\(p_42.y"),''')
    p.write_text(s)

