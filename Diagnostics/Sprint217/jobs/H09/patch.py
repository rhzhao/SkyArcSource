"""H09, stand-alone FP32 height consumers. Pass an unmodified B library."""
from hashlib import sha256

KEYS = ('height_only',)
B = {
'hardware':'909b0d731ccdcc2eb97f24c457deef017dc63df2db8660d8afba75bb1ca1361a',
'daylight':'e312480f2438e47838093572b08475987f0b3e21530d366dbc619f364737894a',
'clear_dusk':'6dcaa77721ff839609842e60b3ad0039d881b34b07dd3eb41ec740c8c50d4c34',
'nocturnal':'01fbe86d9bfd5b4b7a94444bb51f62463270cc5dcce93a6c62286518aaa74931',
'night':'f537edea2d1c3a2d2b9d2cb1a18ffdd06d520094f8b82ec4af7e7431fd0a647a'}
HEIGHT = """// H09 height-only consumers
inline float h09_packet(metal::float2 p_1, float t_1, metal::float4 amplitude,
                        metal::float4 kx, metal::float4 kz, metal::float4 phase) {
    metal::float4 theta = (((kx * p_1.x) + (kz * p_1.y)) - (metal::sqrt(9.81 * metal::sqrt((kx * kx) + (kz * kz))) * t_1)) + phase;
    metal::float4 s_24 = metal::sin(theta);
    return metal::dot(amplitude, s_24 + (0.22 * ((s_24 * s_24) - metal::float4(0.5))));
}

inline float h09_height(metal::float2 xz, constant Globals& g) {
    float t_2 = g.eye.w;
    float u_3 = metal::dot(xz, metal::float2(0.009, -0.018)) + (0.114 * t_2);
    float v_21 = metal::dot(xz, metal::float2(0.029, 0.013)) - (0.193 * t_2);
    metal::float2 p_72 = xz + metal::float2((7.2 * metal::sin(u_3)) + (2.3 * metal::cos(v_21)), (4.8 * metal::sin(v_21)) - (5.3 * metal::cos(u_3)));
    float a = h09_packet(p_72, t_2, metal::float4(0.382, 0.222, 0.153, 0.091), metal::float4(0.07, 0.098, 0.137, 0.178), metal::float4(0.032, 0.027, -0.024, 0.115), metal::float4(0.0, 1.36, 3.41, 5.235));
    float b = h09_packet(p_72, t_2, metal::float4(0.041, 0.037, 0.026, 0.018), metal::float4(-0.066, 0.24, 0.169, 0.045), metal::float4(0.132, 0.042, -0.133, 0.203), metal::float4(4.68, 1.1, 2.65, 3.92));
    float h = (a + b) * 2.2432432;
    bool strong = period_has(PERIOD_STRONG_WAVES, g);
    return h * (strong ? 1.38 : 1.0);
}

"""
ANCHOR = "metal::float3 surface_swell(\n"
EDITS = (
('metal::float3 _e374 = surface_swell(metal::rint(v_16.p.xz / metal::float2(10.0)) * 10.0, g);',
 'float _e374 = h09_height(metal::rint(v_16.p.xz / metal::float2(10.0)) * 10.0, g);'),
('world_1.y = _e378 + (_e374.x * 0.5);','world_1.y = _e378 + (_e374 * 0.5);'),
('metal::float3 _e2122 = surface_swell(p_77.xz, g);','float _e2122 = h09_height(p_77.xz, g);'),
('float waterline = ((_e2122.x * 0.36)', 'float waterline = ((_e2122 * 0.36)'),
('metal::float3 _e156 = ocean(xz_10 + _e152.xz, 0.0, g);\n    float level_2 = _e156.x;',
 'float _e156 = h09_height(xz_10 + _e152.xz, g);\n    float level_2 = _e156 * swell_fade(0.0);'))
def apply(src: str) -> str:
    if 'h09_' in src or sha256(src.encode()).hexdigest() not in B.values():
        raise ValueError('expected pristine Sprint217 B')
    for old, new in ((ANCHOR, HEIGHT+ANCHOR), *EDITS):
        if src.count(old) != 1:
            raise ValueError(old)
        src = src.replace(old, new)
    return src
