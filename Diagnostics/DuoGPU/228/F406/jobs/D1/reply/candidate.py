"""Append two opt-in guarded fragment entry points. No original symbol changes."""
from hashlib import sha256

F = {
    "daylight": "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
    "clear_dusk": "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc",
}

def transform(src: str, lib: str) -> str:
    if lib not in F:
        return src
    if sha256(src.encode()).hexdigest()!=F[lib]:
        raise ValueError("expected frozen F")
    def part(s,a,b):
        if s.count(a)!=1: raise ValueError(a)
        rest=s[s.index(a):]
        return rest[:rest.index(b)]
    def one(s,a,b):
        if s.count(a)!=1: raise ValueError(a)
        return s.replace(a,b)
    forward=part(src,"inline F1Surface f1_forward(", "\n}\n")+"\n}\n"
    landscape=part(src,"inline metal::float4 f1_landscape(", "\n}\n")+"\n}\n"
    entry=part(src,"fragment facade_fsOutput facade_fs(", "\n}\n")+"\n}\n"
    signature=one(forward.split(") {",1)[0],"f1_forward(","d1_forward(")+") {\n"
    call=part(landscape,"f1_forward(s_22,",";")
    # Six. Exact 33 selects F's metal branch. Keep the hot arithmetic verbatim.
    metal=part(forward,"            metal::float4 _e2427","            if (metal_)")
    metal+=part(forward,"                float _e2480","            } else {")
    metal+=part(forward,"            metal::float3 _e2521","\n        }")+"\n"
    # Nine. Exact zero must still run district_paving and the incomplete tail.
    pave=part(forward,"    metal::float3 _e2526","    if ((((s_22.paint.w >= 24.0)")
    pave+=part(forward,"    return F1Surface { metal::float4(c_23, 0.0), false };","\n}")+"\n"
    template="template<unsigned D1>\n"
    hot=(template+signature+
         "    if ((D1 == 6) && (s_22.paint.w == 33.0)) {\n"
         "        metal::float3 finish = {};\n"+metal+"    }\n"
         "    if ((D1 == 9) && (s_22.paint.w == 0.0)) {\n"+pave+"    }\n"
         "    return "+call+";\n}\n")
    common=one(landscape,"f1_landscape(","d1_landscape(")
    common=one(common,"f1_forward(","d1_forward<D1>(")
    def variant(name,num):
        v=one(entry," facade_fs("," d1_"+name+"_fs(")
        return one(v,"f1_landscape(",f"d1_landscape<{num}>(")
    return src+"\n"+hot+template+common+variant("six",6)+variant("nine",9)
