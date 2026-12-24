"""Build 219 R02 / F1 R4 independent JF1-R3-01 vertex control. One frozen 218 A1 source in, one MSL source out.

No reads or writes on import or transform. The host owns packaging and fallback.
"""
import hashlib


_A1 = frozenset((
    "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9",
    "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",
    "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877",
    "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896",
    "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6",
))


def _check(ok, reason):
    if not ok:
        raise ValueError("F1: " + reason)


def _cut(s, anchor):
    _check(s.count(anchor) == 1, "missing/ambiguous anchor " + repr(anchor[:76]))
    return s.split(anchor, 1)


def _once(s, anchor, replacement):
    left, right = _cut(s, anchor)
    return left + replacement + right


def _function(src, signature):
    _, rest = _cut(src, "\n" + signature + "(\n")
    body, end, _ = rest.partition("\n}")
    _check(end and body.count("{") == 1 + body.count("}"), "body of " + signature)
    return signature + "(\n" + body + end


_SIGNATURE = "vertex facade_vsOutput facade_vs"
_STAGE = """    Survey packed_2 = Survey {a_2.p, metal::int4(a_2.normal_material.xyz, 127), a_2.u, {}, a_2.vw, static_cast<float>(a_2.normal_material.w)};
    MeshIn _e12 = unpack_survey(packed_2);
    Surface _e13 = place(_e12, g, repeat_samp, ridge_mask, blocks, _buffer_sizes);
"""
_HELPER = """inline Surface f1_facade_place(
    Facade a_2,
    constant Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    device type_15 const& blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
"""
_CALL = "    Surface _e13 = f1_facade_place(a_2, g, repeat_samp, ridge_mask, blocks, _buffer_sizes);\n"
# The packed sentinel 127 never consumes the material lane. Keep the signed
# material value, original divisions, two ordered subtractions and all varyings.
_LINEAR = """    metal::int3 n_31 = a_2.normal_material.xyz;
    metal::float3 normal_3 = metal::all(n_31 == metal::int3(0)) ? metal::float3(0.6, -0.8, 0.0) : (static_cast<metal::float3>(n_31) / metal::float3(127.0));
    metal::float4 payload = metal::float4(a_2.u, static_cast<metal::float2>(a_2.vw) / metal::float2(1024.0), static_cast<float>(a_2.normal_material.w));
    metal::float4 _e384 = g.origin;
    metal::float3 p_71 = a_2.p - _e384.xyz;
    metal::float4 _e390 = g.eye;
    metal::float3 local_6 = p_71 - _e390.xyz;
    metal::float4x4 _e427 = g.vp;
    return Surface {_e427 * metal::float4(p_71, 1.0), p_71, normal_3, payload, local_6, 3.5, metal::float2(0.0, 0.0)};
"""


def transform(src: str, mode="on") -> str:
    if mode == "off":
        return src
    _check(mode in ("split", "on"), "unknown mode")
    _check(hashlib.sha256(src.encode()).hexdigest() in _A1, "require exact, unmodified A1")
    stage = _function(src, _SIGNATURE)
    unpack = _function(src, "MeshIn unpack_survey")
    place = _function(src, "Surface place")
    _check("(tag_1 == 127) ? 3.5" in unpack and
           _LINEAR.splitlines()[1] in unpack and
           "world_1 = v_16.p;" in place and "normal_1 = v_16.n;" in place and
           "float ridge_1 = 0.0;" in place and
           "(v_16.part == 3.5) ? (p_71 - _e390.xyz)" in place, "fixed-tag dependencies")
    body = _LINEAR if mode == "on" else _STAGE+"    return _e13;\n"
    new = _HELPER+body+"}\n\n"+_once(stage, _STAGE, _CALL)
    value = _once(src,stage,new)
    lang = "// language: metal2.4\n"
    return _once(value,lang,lang+"// duo219 JF1-R3-01 vs_closure "+mode+"\n")
