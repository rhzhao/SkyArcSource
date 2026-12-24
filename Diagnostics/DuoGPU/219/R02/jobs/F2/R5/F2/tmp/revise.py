from pathlib import Path
p=Path('patch.py')
s=p.read_text().replace("F2 R4","F2 R5")
i=s.index("def _entry(")
s=s[:i]+Path("tmp/guard").read_text()+s[i:]
i=s.index("        # Use the hardware")
j=s.index("        direct =",i)
s=s[:i]+'''        for fid, arg in (("2","_e4"),("3","_e13")):
            pair = f"    f_{fid}.part = 3.5;\\n    Surface {arg} = f_{fid};\\n"
            if src.count(pair)!=1:
                raise ValueError("unproven facade part")
        arm = _part35(a, 3.5)
        entry += _between(a,"    metal::float3 n_27 =", "    metal::float4 _e70 =")
        for unused in _UNUSED:
            entry = _replace(entry,unused,"")
''' +s[j:]
i=s.index("        materials = _between(")
j=s.index("        at = materials.index",i)
s=s[:i]+'''        materials = "".join(l[32:] for l in arm.splitlines(True))
''' +s[j:]
s=s.replace('"entry":_entry}', '"entry":_entry,"fog":_fog}')
s=s.replace('    return builders[variant](src,mode)','''    # ID 5 is an independently generated A1 fallback. No experimental
    # entry or fog code in this library, including in split controls.
    if variant in ("entry","fog") and sha256(src.encode()).hexdigest()==_SHA[4]:
        return src
    return builders[variant](src,mode)''')
p.write_text(s)
