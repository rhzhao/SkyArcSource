"""H04 | Sprint217. One patch per pristine M03stable program."""
from hashlib import sha256

KEYS = ('shade', 'decode')
SHA = {
    'hardware': '909b0d731ccdcc2eb97f24c457deef017dc63df2db8660d8afba75bb1ca1361a',
    'daylight': 'e312480f2438e47838093572b08475987f0b3e21530d366dbc619f364737894a',
    'clear_dusk': '6dcaa77721ff839609842e60b3ad0039d881b34b07dd3eb41ec740c8c50d4c34',
    'nocturnal': '01fbe86d9bfd5b4b7a94444bb51f62463270cc5dcce93a6c62286518aaa74931',
    'night': 'f537edea2d1c3a2d2b9d2cb1a18ffdd06d520094f8b82ec4af7e7431fd0a647a',
}

DECODE = """    // H04: same 8+8+8 encoding, including the invalid-record gate.
    const metal::float4 tintH04 = surfaceColors[static_cast<uint>(_e39.y)];
    if (tintH04.w < 0.5) return miss;
    const uint bitsH04 = static_cast<uint>(tintH04.w);
    const metal::float2 uvH04 = (metal::float2(static_cast<float>(bitsH04 & 255u), static_cast<float>((bitsH04 >> 8u) & 255u)) * 0.007843138) - metal::float2(1.0);
    const metal::float2 magH04 = metal::abs(uvH04);
    const float zH04 = (1.0 - magH04.x) - magH04.y;
    const metal::float2 foldH04 = (metal::float2(1.0) - magH04.yx) * metal::select(metal::float2(-1.0), metal::float2(1.0), uvH04 >= metal::float2(0.0));
    const metal::float3 nH04 = metal::normalize(metal::float3((zH04 < 0.0) ? foldH04 : uvH04, zH04));
    const float idH04 = static_cast<float>(bitsH04 >> 16u) - 2.0;
    return CityHit {_e39.x, {}, (metal::dot(nH04, ray_3) > 0.0) ? -nH04 : nH04, metal::float4(tintH04.xyz, idH04)};"""

SHADE = """    // H04: share incident radiance and keep hit position local to the wall.
    const float finishH04 = hit_2.color.w;
    const float sunH04 = sunset(g) ? 0.0 : sat(metal::dot(hit_2.face, g.sun.xyz));
    const metal::float3 directH04 = (0.95 * sunH04) * sunColor(g);
    const metal::float3 wallH04 = hit_2.color.xyz * (metal::float3(0.135, 0.167, 0.215) + directH04);
    if (finishH04 < 0.0) return wallH04;
    metal::float3 result = wallH04;
    if (metal::abs(hit_2.face.y) < 0.5) {
        const metal::float3 qH04 = o_1 + (ray_5 * hit_2.d);
        const metal::float2 uvH04 = metal::float2(metal::dot(qH04.xz, metal::float2(hit_2.face.z, -hit_2.face.x)), qH04.y) / metal::float2(3.4, 3.65);
        const metal::float2 windowH04 = metal::abs(metal::fract(uvH04) - metal::float2(0.5));
        const metal::float2 bandH04 = metal::float2(1.0) - metal::smoothstep(metal::float2(0.245, 0.232), metal::float2(0.351, 0.37), windowH04);
        if ((finishH04 >= 1.0) && (finishH04 <= 5.0)) {
            const metal::float3 tintH04 = (finishH04 == 3.0) ? metal::float3(0.293, 0.124, 0.073) : metal::float3(0.35, 0.323, 0.275);
            result = metal::mix(wallH04, tintH04 * (metal::float3(0.15, 0.167, 0.215) + directH04), 0.64);
        }
        const float filteredH04 = metal::mix(bandH04.x * bandH04.y, 0.35, metal::smoothstep(0.48, 2.7, fp * (1.0 + (hit_2.d / metal::max(12.0, dist_2)))));
        const metal::float3 skyH04 = sky_from(qH04, metal::reflect(ray_5, hit_2.face), g, noise_tex, repeat_samp, twilight_map);
        const metal::float3 glazingH04 = metal::float3(0.022, 0.048, 0.072) + (skyH04 * 0.19);
        result = metal::mix(result, glazingH04, filteredH04 * ((finishH04 > 0.0) ? 0.91 : 0.51));
    } else {
        result = metal::mix(wallH04, metal::float3(0.21, 0.236, 0.247) * (0.29 + (0.69 * sunH04)), 0.51);
    }
"""

def apply(src: str, keys=None) -> str:
    if sha256(src.encode()).hexdigest() not in SHA.values():
        raise ValueError('H04 requires a pristine B program')
    chosen = KEYS if keys is None else ((keys,) if isinstance(keys, str) else tuple(keys))
    if set(chosen) - set(KEYS) or len(set(chosen)) != len(chosen):
        raise ValueError('H04 keys')
    for key, head, start, end, replacement in (
        ('decode', '\nCityHit city_query(\n', '    metal::float4 _e44 = material(_e39.y,', '\n}', DECODE),
        ('shade', '\nmetal::float3 building_light(\n', '    metal::float3 result = {};', '    float _e154 = ', SHADE),
    ):
        if key not in chosen:
            continue
        if src.count(head) != 1:
            raise ValueError(head)
        fn = src.index(head)
        body = src[fn:src.index('\n}', fn) + 2]
        if body.count(start) != 1 or body.count(end) != 1:
            raise ValueError(key)
        i, j = body.index(start), body.index(end)
        old = body[i:j]
        if i >= j or src.count(old) != 1:
            raise ValueError(key)
        src = src[:fn+i] + replacement + src[fn+j:]
    return src
