// ============================================================================
// SkyArc · Independent217 · MB
// Hand-written MSL for the reflection chain of the Nora lake (inland water, part 7)
// DRAFT. NOT COMPILED, NOT RUN, NO PERFORMANCE OR PIXEL CLAIMS.
//
// Reference: D=/Volumes/SkyArcStorage/Diagnostics/Sprint217
//   D/baseline/daylight.metal  water_radiance  (line 1949)
//                              scene_ray       (1889)
//                              terrainReturn   (1821)
//                              reliefHit       (1803)
//                              building_light  (1756)
//                              city_ray / city_query (1743 / 1705)
//                              reflectedHit    (noinline; tie-break query)
//                              flying / air_intersection / airHit (1541 / 1467 / 1417)
//                              surface_hit     (1444)
//   Call site: landscape(), part==7 branch
//   ("metal::float3 _eNNN = water_radiance(p_72, mirror_ray, dist_16, ...)", line 5081).
//   WGSL sources: frozen/graphics/shaders/radiance.wgsl:121 water_radiance,
//   frozen/graphics/src/apple/lighting.wgsl scene_ray/city_query/terrainReturn/air_intersection,
//   frozen/graphics/shaders/reflections.wgsl (terrain shading after "let h=p+hi*r;"),
//   frozen/graphics/external_aircraft.rs (144 m^2 bound, nozzle constants).
//
// Insertion point: after the library's own `water_radiance` definition and before
// `landscape(`. It relies on symbols that already exist in the same library:
//   Globals, Bounce, CityHit, type_15, _mslBufferSizes, PERIOD_SUNSET_RIDGES,
//   sat, rotate, noise, snow_coverage, slope_albedo, sky_from, horizon, sunColor,
//   sunset, no_direct_sun, period_has.
// They are reused rather than copied ON PURPOSE. Each period library specializes
// them (daylight: no_direct_sun/period_has/at_night -> false; clear_dusk: literal
// g.sun.w/g.climate.x/g.atmosphere.x). Calling them by name keeps the same
// specialization in this chain.
//
// What is NOT touched: wave packet/swell, gradient, normals, mirror_ray, fresnel,
// exposure, contact, pier/hull AO, foam, the whole sea_fs, rivers' flow math.
// The chain receives the same (p, mirror_ray, dist) and returns the same quantity.
// It does not repeat the 211/217 "wave error" family (const omega, sincos,
// fold a*k): no wave code is rewritten here.
//
// Variant switches (one variable at a time; all default to the conservative value):
//   SKYARC_LAKE_H1   1: hardware intersector hints (opaque + triangle, no triangle_data
//                       on closest-hit intersectors). 0: exact copy of the
//                       intersection.metal / reflected_hit.metal bodies.
//   SKYARC_LAKE_T12  1: shared 12-texel fetch for the terrain normal (bitwise-exact
//                       when the guard holds, generic 20-read path otherwise).
//                    0: five independent bed() calls, as in terrainReturn.
//   SKYARC_LAKE_NOINLINE  attribute applied to lake_water_radiance
//                    (default: empty = let the compiler decide, same as baseline).
// Runtime gate: function constant 41 (skyarc_lake_hand). Undefined => false =>
// the original water_radiance runs. Function constant 42 (skyarc_lake_only)
// restricts the swap to vertices with paint == 0 (Kovik lakes 19.6 / 20.8 m;
// rivers carry paint.x = 0.32, waterfalls paint.w > 0.5).
// ============================================================================

#ifndef SKYARC_LAKE_H1
#define SKYARC_LAKE_H1 0
#endif
#ifndef SKYARC_LAKE_T12
#define SKYARC_LAKE_T12 0
#endif
#ifndef SKYARC_LAKE_NOINLINE
#define SKYARC_LAKE_NOINLINE
#endif

constant bool skyarc_lake_hand [[function_constant(41)]];
constant bool skyarc_lake_only [[function_constant(42)]];
constant bool SKYARC_LAKE_HAND = is_function_constant_defined(skyarc_lake_hand) ? skyarc_lake_hand : false;
constant bool SKYARC_LAKE_ONLY = is_function_constant_defined(skyarc_lake_only) ? skyarc_lake_only : false;

// ---------------------------------------------------------------------------
// 1. Hardware queries. Same ray, same bias, same max_distance rule:
//    max(rayBound, rayBias + 0.001f); miss returns (rayBound, -1).
//    H1 relies on graphics/src/apple/ray.rs:197 geometry.set_opaque(true),
//    triangle-only primitive acceleration structures, and no intersection
//    function table being bound. If any of those changes, H1 must be off.
// ---------------------------------------------------------------------------
static inline metal::float2 lake_closest(
    metal::float3 rayStart,
    metal::float3 rayVector,
    float rayBound,
    float rayBias,
    metal::raytracing::primitive_acceleration_structure accel
) {
    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart;
    r.direction = rayVector;
    r.min_distance = rayBias;
    r.max_distance = metal::max(rayBound, rayBias + 0.001f);
#if SKYARC_LAKE_H1
    intersector<> tracer;                                   // barycentrics never read
    tracer.assume_geometry_type(geometry_type::triangle);
    tracer.force_opacity(forced_opacity::opaque);
#else
    intersector<triangle_data> tracer;                      // == intersection.metal
#endif
    auto hit = tracer.intersect(r, accel);
    if (hit.type == intersection_type::none) return metal::float2(rayBound, -1.0f);
    return metal::float2(hit.distance, float(hit.primitive_id));
}

// Nearest building hit with the deterministic coplanar tie-break of
// reflected_hit.metal: candidates within +-0.002 m of the opaque hit are
// re-enumerated as non-opaque, lowest (distance, primitive index) wins.
// The second pass is semantically required and is kept unchanged.
__attribute__((noinline)) metal::float2 lake_reflected_hit(
    metal::float3 rayStart,
    metal::float3 rayVector,
    float rayBound,
    float rayBias,
    metal::raytracing::primitive_acceleration_structure accel
) {
    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart;
    r.direction = rayVector;
    r.min_distance = rayBias;
    r.max_distance = metal::max(rayBound, rayBias + 0.001f);
#if SKYARC_LAKE_H1
    intersector<> opaque;
    opaque.assume_geometry_type(geometry_type::triangle);
    opaque.force_opacity(forced_opacity::opaque);
#else
    intersector<triangle_data> opaque;
#endif
    auto hit = opaque.intersect(r, accel);
    if (hit.type == intersection_type::none) return metal::float2(rayBound, -1.0f);
    r.min_distance = metal::max(rayBias, hit.distance - 0.002f);
    r.max_distance = metal::min(r.max_distance, hit.distance + 0.002f);
    intersection_params params;
    params.assume_geometry_type(geometry_type::triangle);
    params.force_opacity(forced_opacity::non_opaque);
    intersection_query<triangle_data> query;
    query.reset(r, accel, params);
    float closest = hit.distance;
    uint index = hit.primitive_id;
    while (query.next()) {
        float distance = query.get_candidate_triangle_distance();
        uint candidate = query.get_candidate_primitive_id();
        if (distance < closest || (distance == closest && candidate < index)) {
            closest = distance;
            index = candidate;
        }
    }
    return metal::float2(closest, float(index));
}

// ---------------------------------------------------------------------------
// 2. Octahedral face decode, identical to surface_hit.
// ---------------------------------------------------------------------------
static inline CityHit lake_surface_hit(float d, metal::float3 ray, metal::float4 tint) {
    uint packed = static_cast<uint>(tint.w);
    metal::float2 q = (metal::float2(static_cast<float>(packed & 255u), static_cast<float>((packed >> 8u) & 255u)) * 0.007843138) - metal::float2(1.0);
    metal::float3 n = metal::float3(q, (1.0 - metal::abs(q.x)) - metal::abs(q.y));
    if (n.z < 0.0) {
        metal::float2 xy = (metal::float2(1.0) - metal::abs(q.yx)) * metal::select(metal::float2(-1.0), metal::float2(1.0), q >= metal::float2(0.0));
        n = metal::float3(xy, n.z);
    }
    n = metal::normalize(n);
    return CityHit {d, {}, (metal::dot(n, ray) > 0.0) ? -n : n, metal::float4(tint.xyz, static_cast<float>(packed >> 16u) - 2.0)};
}

// ---------------------------------------------------------------------------
// 3. Aircraft in the reflection (flying + air_intersection, stock constants).
//    Drift guard (wiring): the library's flying() must contain ">= 128.0" and
//    air_intersection() "6.29", "6.81", "0.66"; otherwise refuse to insert.
// ---------------------------------------------------------------------------
static inline Bounce lake_air(
    uint id, metal::float3 o, metal::float3 r, metal::float3 sun, Bounce best,
    constant Globals& g,
    device type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle
) {
    if ((g.flap.w > 0.5) && (id > 0u)) return best;
    float center = -(metal::dot(o, r)) / metal::max(metal::dot(r, r), 0.00001);
    float start = metal::max(0.0, center - 15.0);
    float span = metal::min(center + 15.0, best.d) - start;
    if (span <= 0.035) return best;
    uint group = (id >= 8u) ? (id - 5u) : id;          // id < 3 here; kept for parity
    metal::float4 boxA = vehicleColors[2u * group];
    if (boxA.w < 0.5) return best;
    metal::float3 safe = metal::select(r, metal::float3(0.0000001), metal::abs(r) < metal::float3(0.0000001));
    metal::float3 a = (boxA.xyz - o) / safe;
    metal::float4 boxB = vehicleColors[(2u * group) + 1u];
    metal::float3 b = (boxB.xyz - o) / safe;
    metal::float3 lo = metal::min(a, b);
    metal::float3 hi = metal::max(a, b);
    if (metal::max(start, metal::max(metal::max(lo.x, lo.y), lo.z)) > metal::min(start + span, metal::min(metal::min(hi.x, hi.y), hi.z))) return best;
    metal::float2 h = lake_closest((o + (r * start)) + metal::float3(static_cast<float>(group) * 64.0, 0.0, 0.0), r, span, 0.035, nativeVehicle);
    if (h.y < 0.0) return best;
    float d = start + h.x;
    metal::float4 data = vehicleColors[18u + static_cast<uint>(h.y)];
    CityHit face = lake_surface_hit(d, r, data);
    metal::float3 n = face.face;
    metal::float3 paint = data.xyz;
    float edge = metal::pow(1.0 - sat(-(metal::dot(r, n))), 4.0);
    float gloss = metal::pow(sat(metal::dot(metal::reflect(r, n), sun)), 76.0);
    metal::float3 color = ((paint * (metal::float3(0.19, 0.245, 0.31) + (sunColor(g) * sat(metal::dot(n, sun))))) + (horizon(g) * (0.046 + (0.27 * edge)))) + (sunColor(g) * gloss);
    color = color + (((paint * metal::float3(0.047, 0.098, 0.135)) * sat(-(face.face.y))) + metal::float3(0.009, 0.023, 0.032));
    if (id == 0u) {
        metal::float3 q = o + (r * d);
        float radial = metal::max(metal::abs(metal::abs(q.x) - 0.925), metal::abs(q.y) * 2.78);
        if (((q.z > 6.29) && (q.z < 6.81)) && (radial < 0.66)) {
            color = color + (metal::float3(1.0, 0.237, 0.046) * (2.15 * g.power.z));
        }
    }
    return Bounce {d, {}, color, 1.0};
}

static inline Bounce lake_flying(
    metal::float3 p, metal::float3 r, Bounce hit,
    constant Globals& g,
    device type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle
) {
    Bounce best = hit;
    metal::float3 diff = p - g.origin.xyz;
    metal::float3 near = diff + (r * metal::clamp(-(metal::dot(diff, r)), 0.0, best.d));
    if (metal::dot(near, near) >= 128.0) return best;                // stock bound
    metal::float3x3 inv = metal::transpose(metal::float3x3(g.body[0].xyz, g.body[1].xyz, g.body[2].xyz));
    for (uint id = 0u; id < 3u; id++) {
        metal::float3 a = inv * diff;
        metal::float3 b = inv * r;
        metal::float3 l = inv * g.sun.xyz;
        if ((id == 1u) || (id == 2u)) {
            float angle = -(g.tail[id - 1u]);
            a = metal::float3(a.x, rotate(a.yz - g.tail.zw, angle) + g.tail.zw);
            b = metal::float3(b.x, rotate(b.yz, angle));
            l = metal::float3(l.x, rotate(l.yz, angle));
        }
        best = lake_air(id, a, b, l, best, g, vehicleColors, nativeVehicle);
    }
    return best;
}

// ---------------------------------------------------------------------------
// 4. Building return (building_light), unchanged arithmetic.
// ---------------------------------------------------------------------------
static inline metal::float3 lake_building_light(
    metal::float3 o, metal::float3 ray, CityHit hit, float fp, float dist,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    metal::float3 q = o + (ray * hit.d);
    float sun = sunset(g) ? 0.0 : sat(metal::dot(hit.face, g.sun.xyz));
    metal::float3 wall = hit.color.xyz * (metal::float3(0.135, 0.167, 0.215) + ((0.95 * sun) * sunColor(g)));
    if (hit.color.w < 0.0) return wall;
    metal::float3 result = wall;
    if (metal::abs(hit.face.y) < 0.5) {
        metal::float2 uv = metal::float2(metal::dot(q.xz, metal::float2(hit.face.z, -(hit.face.x))), q.y) / metal::float2(3.4, 3.65);
        metal::float2 window = metal::abs(metal::fract(uv) - metal::float2(0.5));
        metal::float2 band = metal::float2(1.0) - metal::smoothstep(metal::float2(0.245, 0.232), metal::float2(0.351, 0.37), window);
        if ((hit.color.w >= 1.0) && (hit.color.w <= 5.0)) {
            metal::float3 finish = (hit.color.w == 3.0) ? metal::float3(0.293, 0.124, 0.073) : metal::float3(0.35, 0.323, 0.275);
            result = metal::mix(wall, finish * (metal::float3(0.15, 0.167, 0.215) + ((0.95 * sun) * sunColor(g))), 0.64);
        }
        float filtered = metal::mix(band.x * band.y, 0.35, metal::smoothstep(0.48, 2.7, fp * (1.0 + (hit.d / metal::max(12.0, dist)))));
        metal::float3 glazing = metal::float3(0.022, 0.048, 0.072) + (sky_from(q, metal::reflect(ray, hit.face), g, noise_tex, repeat_samp, twilight_map) * 0.19);
        result = metal::mix(result, glazing, filtered * ((hit.color.w > 0.0) ? 0.91 : 0.51));
    } else {
        result = metal::mix(wall, metal::float3(0.21, 0.236, 0.247) * (0.29 + (0.69 * sun)), 0.51);
    }
    float haze = metal::exp(-(hit.d) * (0.00075 + (0.0006 * g.climate.x)));
    return metal::mix(horizon(g), result, haze);
}

// ---------------------------------------------------------------------------
// 5. Terrain normal. bed() == barycentric lerp of a 2x2 texel cell of the
//    16 m height grid (NODES = 2*24576/16+1, edge/49152 = 1/16 exactly).
//    The +-16 m neighbours of terrainReturn are, in exact arithmetic, the
//    +-1 texel cells. Each call still computes ITS OWN uv, m and fract (no
//    derived coordinates: see report counterexample C3). Only the texel
//    loads are shared, and only when all five m agree with the cross
//    pattern. Texel reads are deterministic, so results are bitwise equal
//    to five independent bed() calls whenever the guard is true, and the
//    generic path runs when it is false (clamped edges, rounding at a
//    texel boundary).  20 reads -> 12 reads in the regular case.
// ---------------------------------------------------------------------------
struct LakeBed { float level; float dx; float dz; };

static inline metal::float2 lake_bed_uv(metal::float2 xz, float edge) {
    return metal::clamp((xz * (edge / 49152.0)) + metal::float2(0.5 * edge), metal::float2(0.0), metal::float2(edge - 0.001));
}
static inline float lake_bed_tri(float a, float b, float c, float e, metal::float2 d) {
    return ((d.x + d.y) > 1.0) ? ((e + ((c - e) * (1.0 - d.x))) + ((b - e) * (1.0 - d.y))) : ((a + ((b - a) * d.x)) + ((c - a) * d.y));
}
static inline float lake_texel(metal::texture2d<float, metal::access::sample> height_tex, metal::int2 m) {
    return height_tex.read(metal::uint2(m), 0).x;
}
static inline float lake_bed_one(metal::float2 uv, metal::texture2d<float, metal::access::sample> height_tex) {
    metal::int2 m = static_cast<metal::int2>(uv);
    metal::float2 d = metal::fract(uv);
    return lake_bed_tri(lake_texel(height_tex, m), lake_texel(height_tex, m + metal::int2(1, 0)),
                        lake_texel(height_tex, m + metal::int2(0, 1)), lake_texel(height_tex, m + metal::int2(1)), d);
}

static inline LakeBed lake_bed_cross(metal::float2 h, metal::texture2d<float, metal::access::sample> height_tex) {
    float edge = static_cast<float>(metal::uint2(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 step = metal::float2(16.0, 0.0);
    metal::float2 u0 = lake_bed_uv(h, edge);
    metal::float2 u1 = lake_bed_uv(h + step, edge);
    metal::float2 u2 = lake_bed_uv(h - step, edge);
    metal::float2 u3 = lake_bed_uv(h + step.yx, edge);
    metal::float2 u4 = lake_bed_uv(h - step.yx, edge);
#if SKYARC_LAKE_T12
    metal::int2 m0 = static_cast<metal::int2>(u0);
    metal::int2 m1 = static_cast<metal::int2>(u1);
    metal::int2 m2 = static_cast<metal::int2>(u2);
    metal::int2 m3 = static_cast<metal::int2>(u3);
    metal::int2 m4 = static_cast<metal::int2>(u4);
    bool regular = metal::all(m1 == m0 + metal::int2(1, 0)) && metal::all(m2 == m0 - metal::int2(1, 0)) &&
                   metal::all(m3 == m0 + metal::int2(0, 1)) && metal::all(m4 == m0 - metal::int2(0, 1));
    if (regular) {
        // m2 >= 0 and m4 >= 0 come from clamped uv, so every load below is a
        // texel that the original five bed() calls also load.
        float t00 = lake_texel(height_tex, m0);
        float t10 = lake_texel(height_tex, m0 + metal::int2(1, 0));
        float t01 = lake_texel(height_tex, m0 + metal::int2(0, 1));
        float t11 = lake_texel(height_tex, m0 + metal::int2(1, 1));
        float t20 = lake_texel(height_tex, m0 + metal::int2(2, 0));
        float t21 = lake_texel(height_tex, m0 + metal::int2(2, 1));
        float tm0 = lake_texel(height_tex, m0 + metal::int2(-1, 0));
        float tm1 = lake_texel(height_tex, m0 + metal::int2(-1, 1));
        float t02 = lake_texel(height_tex, m0 + metal::int2(0, 2));
        float t12 = lake_texel(height_tex, m0 + metal::int2(1, 2));
        float t0m = lake_texel(height_tex, m0 + metal::int2(0, -1));
        float t1m = lake_texel(height_tex, m0 + metal::int2(1, -1));
        float level = lake_bed_tri(t00, t10, t01, t11, metal::fract(u0));
        float xp    = lake_bed_tri(t10, t20, t11, t21, metal::fract(u1));
        float xm    = lake_bed_tri(tm0, t00, tm1, t01, metal::fract(u2));
        float zp    = lake_bed_tri(t01, t11, t02, t12, metal::fract(u3));
        float zm    = lake_bed_tri(t0m, t1m, t00, t10, metal::fract(u4));
        return LakeBed {level, xp - xm, zp - zm};
    }
#endif
    float level = lake_bed_one(u0, height_tex);
    float xp = lake_bed_one(u1, height_tex);
    float xm = lake_bed_one(u2, height_tex);
    float zp = lake_bed_one(u3, height_tex);
    float zm = lake_bed_one(u4, height_tex);
    return LakeBed {level, xp - xm, zp - zm};
}

// ---------------------------------------------------------------------------
// 6. Terrain return (terrainReturn with water == true).
// ---------------------------------------------------------------------------
static inline Bounce lake_terrain(
    metal::float3 p, metal::float3 r, float hi,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> ridge_mask
) {
    metal::float3 h = p + (hi * r);
    LakeBed b = lake_bed_cross(h.xz, height_tex);
    float level = b.level;
    metal::float3 n = metal::normalize(metal::float3(-(b.dx), 32.0, -(b.dz)));
    float rock = metal::smoothstep(0.1, 0.58, 1.0 - n.y);
    float variation = noise(h.xz * 0.0059, noise_tex, repeat_samp) + (0.46 * noise(h.xz * 0.023, noise_tex, repeat_samp));
    float snow = snow_coverage(h.xz, level, noise_tex, repeat_samp);
    metal::float3 albedo = metal::mix(metal::mix(slope_albedo(h.xz, metal::min(970.0, level), noise_tex, repeat_samp), metal::float3(0.173, 0.162, 0.161), rock), metal::float3(0.73, 0.81, 0.87), snow);
    float sun = no_direct_sun(g) ? 0.0 : sat(metal::dot(n, g.sun.xyz));
    // water == true: a lit lake may reflect a slope in the lee of another ridge.
    if (period_has(PERIOD_SUNSET_RIDGES, g) && (sun > 0.0)) {
        metal::float2 dim = static_cast<metal::float2>(metal::uint2(ridge_mask.get_width(), ridge_mask.get_height()));
        metal::float2 uv = ((metal::clamp((h.xz / metal::float2(49152.0)) + metal::float2(0.5), metal::float2(0.0), metal::float2(1.0)) * (dim - metal::float2(1.0))) + metal::float2(0.5)) / dim;
        sun = sun * (1.0 - (0.97 * ridge_mask.sample(repeat_samp, uv, metal::level(0.0)).x));
    }
    metal::float3 shade = (albedo * (metal::float3(0.145, 0.194, 0.25) + (sunColor(g) * sun))) * (0.73 + (0.39 * variation));
    if (level < 0.2) {
        shade = metal::mix(metal::float3(0.015, 0.079, 0.109), horizon(g), 0.29 * metal::pow(1.0 - sat(-(r.y)), 3.0));
    }
    float urban = 1.0 - metal::smoothstep(0.71, 1.22, metal::length((h.xz - metal::float2(2160.0, -2430.0)) / metal::float2(1730.0, 3370.0)));
    if (((level > 0.2) && (level < 90.0)) && (urban > 0.0)) {
        float block = noise(h.xz * 0.013, noise_tex, repeat_samp) + (0.38 * noise(h.xz * 0.09, noise_tex, repeat_samp));
        metal::float3 paving = metal::mix(metal::float3(0.071, 0.117, 0.104), metal::float3(0.262, 0.269, 0.271), metal::smoothstep(0.24, 0.66, block));
        shade = metal::mix(shade, paving * (0.31 + (0.61 * sun)), urban);
    }
    float haze = metal::exp(-(hi) * (0.000092 + (0.00024 * g.climate.x)));
    return Bounce {hi, {}, metal::mix(horizon(g), shade, haze), 1.0 - metal::smoothstep(8200.0, 12600.0, hi)};
}

// ---------------------------------------------------------------------------
// 7. scene_ray specialised for water == true, entered only from
//    lake_water_radiance, which has already established
//    g.optics.x >= 0.5, g.origin.w <= 0.5, dist < 3900, r.y > 0.
//    Order kept: aircraft -> buildings (bounded by aircraft) -> terrain
//    (bounded by the current nearest). Shore rule kept literally:
//    (p.y + t*r.y) > (p.y + 0.26)   -- do NOT simplify, see C1.
// ---------------------------------------------------------------------------
static inline Bounce lake_scene_ray(
    metal::float3 p, metal::float3 r, float fp, float dist,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    device type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask
) {
    Bounce hit = Bounce {12600.0, {}, metal::float3(0.0), 0.0};
    // g.optics.x < 0.5 cannot reach here (caller returned sky).
    if (g.canopy_origin.z < 0.5) {
        hit = lake_flying(p, r, hit, g, vehicleColors, nativeVehicle);
    }
    float reach = metal::mix(500.0, 1100.0, 1.0 - metal::smoothstep(650.0, 2450.0, dist));
    if (metal::abs(p.z) < 7750.0) {                                   // water == true
        float limit = metal::min(reach, hit.d);
        // city_query(shadow=false): optics.x >= 0.5 already known.
        metal::float2 c = lake_reflected_hit(p, r, limit, 0.11, nativeScene);
        if (c.y >= 0.0) {
            metal::float4 tint = surfaceColors[static_cast<uint>(c.y)];
            if (!(tint.w < 0.5)) {
                CityHit b = lake_surface_hit(c.x, r, tint);
                if (b.d < limit) {
                    hit = Bounce {b.d, {}, lake_building_light(p, r, b, fp, dist, g, noise_tex, repeat_samp, twilight_map), 1.0 - metal::smoothstep(0.8 * reach, reach, b.d)};
                }
            }
        }
    }
    // water == true and r.y > 0 (guaranteed by caller): keep r.y <= 0.78 and d > 6.
    if ((r.y <= 0.78) && (hit.d > 6.0)) {
        metal::float2 t = lake_closest(p, r, hit.d, 6.0, nativeRelief);
        if ((t.y >= 0.0) && ((p.y + (t.x * r.y)) > (p.y + 0.26))) {
            hit = lake_terrain(p, r, t.x, g, noise_tex, repeat_samp, height_tex, ridge_mask);
        }
    }
    float extinction = (g.atmosphere.x > 0.0) ? (3.912 / metal::max(1.0, g.atmosphere.x)) : 0.000035;
    hit.weight = hit.weight * metal::exp(-(hit.d) * extinction);
    return hit;
}

// ---------------------------------------------------------------------------
// 8. Drop-in replacement for water_radiance. SAME parameter list, so the call
//    site only changes its callee (behind the function constant).
// ---------------------------------------------------------------------------
SKYARC_LAKE_NOINLINE metal::float3 lake_water_radiance(
    metal::float3 p,
    metal::float3 r,
    float dist,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    device type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 sky = sky_from(p, metal::float3(r.x, metal::max(0.018, r.y), r.z), g, noise_tex, repeat_samp, twilight_map);
    if ((((g.optics.x < 0.5) || (g.origin.w > 0.5)) || (dist >= 3900.0)) || (r.y <= 0.0)) {
        return sky;                    // RT off, mirror pass, far water, downward ray
    }
    Bounce hit = lake_scene_ray(p + metal::float3(0.0, 0.04, 0.0), r, dist * 0.001, dist, g, noise_tex, repeat_samp, height_tex, twilight_map,
                                vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask);
    return metal::mix(sky, metal::float3(hit.rgb), hit.weight * (1.0 - metal::smoothstep(2350.0, 3900.0, dist)));
}

// ---------------------------------------------------------------------------
// 9. Call-site form inside landscape(), part == 7 branch (names are taken
//    from the actual library by the wiring step, never hard-coded):
//
//    metal::float3 _eNNN = (SKYARC_LAKE_HAND && (!SKYARC_LAKE_ONLY ||
//            ((S.paint.x == 0.0) && (S.paint.w == 0.0))))
//        ? lake_water_radiance(ARGS)
//        : water_radiance(ARGS);
//
//    S = landscape's Surface parameter (s_22 in D/baseline/daylight.metal),
//    ARGS = the exact argument list of the original call.
//    district (k == 31) and sea_fs are NOT rewired.
// ---------------------------------------------------------------------------
