"""Sprint217 FGL - glass reflection: skip work a nearer terrain hit overwrites.

Pure function, no I/O:  apply(src: str, key: str = "lazy") -> str

Input: one of the five hardware-RT translations in
D/stock/proof/M03stable ({hardware,daylight,clear_dusk,nocturnal,night}.metal).
apple.metal and post.metal (no hardware RT) are returned unchanged.
Anything else, or an already patched text, is rejected.

Only scene_ray's glass arm (water_1 == false) changes; `early` also splits
reflectedHit. Rays, origins, biases, bounds, the closest + coplanar candidate
rule, materials, samples and all FP32 expressions of the winning hit are kept.

key "lazy"  (default, no assumption)
    Same queries in the same order with the same arguments. building_light is
    evaluated only after the terrain query, and only if the building is still
    the winner. Originally it ran first and terrainReturn then replaced the
    whole Bounce.

key "early" (lazy + one stated assumption, see report A1)
    After the first closest-hit pass at d1 (> 6.01, ray.y <= 0.78) the terrain
    query the original would issue for bound d1 is traced first. If it hits
    more than 4 mm in front of d1, terrain wins for every outcome of the
    coplanar pass (d2 in [d1-0.002, d1], any index, any material), so the
    narrow candidate query, the material read, the decode and the shading are
    skipped. Otherwise the coplanar pass runs as before and the terrain result
    is reused only when the original query would be bit-identical (d2 == d1
    and the building was accepted); in every other case the original terrain
    query is issued unchanged.
"""
import hashlib

TAG = "/*FGL217*/"
KEYS = ("lazy", "early")

RT_SHA = {
    "bdb82c796c1bb692ade6520dfeff72f4c198567ff6b5640fbe44be697f0fcb9a": "hardware",
    "4425900c05c02f704919b428d71e3be5b0e7a0a0c9fa2d03b2f05dee68b04849": "daylight",
    "614a505ac36186e2e04899332856ab0718509b8b71b7741c339277a0e9880019": "clear_dusk",
    "50ae915b932226f819a8bb5ac4e6266169a09b30626645401dce067e593fda38": "nocturnal",
    "1096c8fb48eebd64114d71f4d3b7ffc915fe7966b2040cd4dca8e88a0f46c89c": "night",
}
PASS_SHA = {
    "ff6733b3f787abbb7874eec6ef1260fd6495519e2afe79a49af4677b610c6475": "apple",
    "799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9": "post",
}

_ARGS_LIGHT = "fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map"
_ARGS_LAND = "water_1, g, noise_tex, repeat_samp, height_tex, ridge_mask"
_FADE = "1.0 - metal::smoothstep(0.8 * reach_5, reach_5, %s)"

# ---- scene_ray: city block + terrain block, verbatim from B -----------------
SCENE_OLD = """    if (!(water_1) || (metal::abs(p_20.z) < 7750.0)) {
        float _e41 = hit_3.d;
        float limit_6 = metal::min(reach_5, _e41);
        CityHit _e43 = city_ray(p_20, r_3, limit_6, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e43.d < limit_6) {
            metal::float3 _e47 = building_light(p_20, r_3, _e43, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
            hit_3 = Bounce {_e43.d, {}, _e47, 1.0 - metal::smoothstep(0.8 * reach_5, reach_5, _e43.d)};
        }
    }
    float _e65 = hit_3.d;
    if (((r_3.y <= 0.78) && (!(water_1) || (r_3.y > 0.0))) && (_e65 > 6.0)) {
        float _e70 = hit_3.d;
        metal::float2 _e72 = reliefHit(p_20, r_3, _e70, 6.0, nativeRelief);
        if ((_e72.y >= 0.0) && (!(water_1) || ((p_20.y + (_e72.x * r_3.y)) > (p_20.y + 0.26)))) {
            Bounce _e89 = terrainReturn(p_20, r_3, _e72.x, water_1, g, noise_tex, repeat_samp, height_tex, ridge_mask);
            hit_3 = _e89;
        }
    }
"""


def _indent(text):
    return "".join(("    " + line if line.strip() else line) for line in text.splitlines(True))


_WATER_ARM = "    if (water_1) {\n" + _indent(SCENE_OLD) + "    } else {\n"

SCENE_LAZY = TAG + "\n" + _WATER_ARM + """        bool fgl_pending = false;
        CityHit fgl_city = CityHit {0.0, {}, metal::float3(0.0), metal::float4(0.0)};
        float _e41 = hit_3.d;
        float limit_6 = metal::min(reach_5, _e41);
        CityHit _e43 = city_ray(p_20, r_3, limit_6, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e43.d < limit_6) {
            fgl_city = _e43;
            fgl_pending = true;
            hit_3 = Bounce {_e43.d, {}, metal::float3(0.0), %(fade43)s};
        }
        float _e65 = hit_3.d;
        if ((r_3.y <= 0.78) && (_e65 > 6.0)) {
            float _e70 = hit_3.d;
            metal::float2 _e72 = reliefHit(p_20, r_3, _e70, 6.0, nativeRelief);
            if (_e72.y >= 0.0) {
                Bounce _e89 = terrainReturn(p_20, r_3, _e72.x, %(land)s);
                hit_3 = _e89;
                fgl_pending = false;
            }
        }
        if (fgl_pending) {
            metal::float3 _e47 = building_light(p_20, r_3, fgl_city, %(light)s);
            hit_3.rgb = _e47;
        }
    }
""" % {"fade43": _FADE % "_e43.d", "land": _ARGS_LAND, "light": _ARGS_LIGHT}

SCENE_EARLY = TAG + "\n" + _WATER_ARM + """        float _e41 = hit_3.d;
        float limit_6 = metal::min(reach_5, _e41);
        FGLProbe fgl = reflectedHitFGL(p_20, r_3, limit_6, 0.11, nativeScene, r_3.y <= 0.78, nativeRelief);
        if (fgl.state == 2) {
            Bounce _e89 = terrainReturn(p_20, r_3, fgl.relief.x, %(land)s);
            hit_3 = _e89;
        } else {
            bool fgl_pending = false;
            CityHit _e43 = CityHit {limit_6, {}, metal::float3(0.0), metal::float4(0.0)};
            if (!(fgl.city.y < 0.0)) {
                metal::float4 _e44 = material(fgl.city.y, surfaceColors, _buffer_sizes);
                if (!(_e44.w < 0.5)) {
                    CityHit _e49 = surface_hit(fgl.city.x, r_3, _e44);
                    _e43 = _e49;
                }
            }
            if (_e43.d < limit_6) {
                fgl_pending = true;
                hit_3 = Bounce {_e43.d, {}, metal::float3(0.0), %(fade43)s};
            }
            float _e65 = hit_3.d;
            if ((r_3.y <= 0.78) && (_e65 > 6.0)) {
                float _e70 = hit_3.d;
                metal::float2 _e72 = fgl.relief;
                if (!((fgl_pending && (fgl.state == 1)) && (_e70 == fgl.first))) {
                    _e72 = reliefHit(p_20, r_3, _e70, 6.0, nativeRelief);
                }
                if (_e72.y >= 0.0) {
                    Bounce _e89 = terrainReturn(p_20, r_3, _e72.x, %(land)s);
                    hit_3 = _e89;
                    fgl_pending = false;
                }
            }
            if (fgl_pending) {
                metal::float3 _e47 = building_light(p_20, r_3, _e43, %(light)s);
                hit_3.rgb = _e47;
            }
        }
    }
""" % {"fade43": _FADE % "_e43.d", "land": _ARGS_LAND, "light": _ARGS_LIGHT}

# ---- reflectedHit, verbatim from B ------------------------------------------
HIT_HEAD = """__attribute__((noinline)) metal::float2 reflectedHit(
    metal::float3 rayStart_3,
    metal::float3 rayVector_3,
    float rayBound_3,
    float rayBias_3,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {    // A closest opaque hit may choose either face of a coplanar pair.
"""
HIT_NONE = """    auto hit = opaque.intersect(r, nativeScene);
    if (hit.type == intersection_type::none) return metal::float2(rayBound_3, -1.0f);
    r.min_distance = metal::max(rayBias_3, hit.distance - 0.002f);
"""
HIT_TAIL = """    return metal::float2(closest, float(index));
}
"""

HIT_HEAD_NEW = TAG + """
struct FGLProbe {
    metal::float2 city;
    metal::float2 relief;
    float first;
    int state;
};

metal::float2 reliefHit(
    metal::float3 rayStart_4,
    metal::float3 rayVector_4,
    float rayBound_4,
    float rayBias_4,
    metal::raytracing::primitive_acceleration_structure nativeRelief
);

__attribute__((noinline)) FGLProbe reflectedHitFGL(
    metal::float3 rayStart_3,
    metal::float3 rayVector_3,
    float rayBound_3,
    float rayBias_3,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    bool fglProbe,
    metal::raytracing::primitive_acceleration_structure nativeRelief
) {    // A closest opaque hit may choose either face of a coplanar pair.
"""
HIT_NONE_NEW = """    auto hit = opaque.intersect(r, nativeScene);
    FGLProbe fgl = FGLProbe {metal::float2(rayBound_3, -1.0f), metal::float2(0.0f, -1.0f), 0.0f, 0};
    if (hit.type == intersection_type::none) return fgl;
    if (fglProbe && (hit.distance > 6.01f)) {
        // The terrain query scene_ray issues when the building is accepted
        // at exactly this distance.
        fgl.first = hit.distance;
        fgl.relief = reliefHit(rayStart_3, rayVector_3, hit.distance, 6.0, nativeRelief);
        fgl.state = 1;
        if ((fgl.relief.y >= 0.0f) && (fgl.relief.x < (hit.distance - 0.004f))) {
            // Terrain is nearer than every distance the coplanar pass can
            // return (>= hit.distance - 0.002), so the index cannot matter.
            fgl.city = metal::float2(hit.distance, float(hit.primitive_id));
            fgl.state = 2;
            return fgl;
        }
    }
    r.min_distance = metal::max(rayBias_3, hit.distance - 0.002f);
"""
HIT_TAIL_NEW = """    fgl.city = metal::float2(closest, float(index));
    return fgl;
}

metal::float2 reflectedHit(
    metal::float3 rayStart_3,
    metal::float3 rayVector_3,
    float rayBound_3,
    float rayBias_3,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {
    FGLProbe fgl = reflectedHitFGL(rayStart_3, rayVector_3, rayBound_3, rayBias_3, nativeScene, false, nativeScene);
    return fgl.city;
}
"""


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _once(src, old, new, what):
    if src.count(old) != 1:
        raise ValueError("FGL: anchor %s occurs %d times" % (what, src.count(old)))
    return src.replace(old, new)


def apply(src: str, key: str = "lazy") -> str:
    if not isinstance(src, str):
        raise TypeError("FGL: src must be str")
    if key not in KEYS:
        raise ValueError("FGL: unknown key %r, expected one of %r" % (key, KEYS))
    if "FGL217" in src or "fgl_" in src or "FGLProbe" in src:
        raise ValueError("FGL: already applied")
    digest = _sha(src)
    if digest in PASS_SHA:
        return src
    if digest not in RT_SHA:
        raise ValueError("FGL: input is not a D/stock/proof/M03stable translation (%s)" % digest[:16])
    if key == "lazy":
        return _once(src, SCENE_OLD, SCENE_LAZY, "scene_ray")
    out = _once(src, SCENE_OLD, SCENE_EARLY, "scene_ray")
    out = _once(out, HIT_HEAD, HIT_HEAD_NEW, "reflectedHit head")
    out = _once(out, HIT_NONE, HIT_NONE_NEW, "reflectedHit first pass")
    out = _once(out, HIT_TAIL, HIT_TAIL_NEW, "reflectedHit tail")
    return out
