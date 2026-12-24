// 07/S5 R6. Insert after city_query. No additional resources or tickets.
// M2 independently gates ALL table queries, even when S5 is absent.
inline bool s5_ray_ok(metal::float3 o, metal::float3 ray, constant Globals& g) {
    const uint optics = as_type<uint>(g.optics.x);
    const metal::float4 sun = g.sun;
    const uint power = as_type<uint>(sun.w);
    if (optics <= 0x3f000000u || optics >= 0x7f800000u ||
        power < 0x00800000u || power >= 0x7f800000u) return false;
    const metal::uint3 mask(0x7fffffffu);
    const metal::uint3 bits = as_type<metal::uint3>(ray);
    const metal::uint3 mag = bits & mask;
    // Mirror the C02 low-sun admission and reject disagreement between
    // the direction profile and the original blocks field selection.
    if (bits.y < as_type<uint>(0.0523f) || bits.y >= 0x40000000u ||
        ((bits.y > 0x3f000000u) != (power > 0x3f000000u)) ||
        (mag.x != 0u && mag.x < 0x00800000u) ||
        (mag.z != 0u && mag.z < 0x00800000u) ||
        metal::any(mag >= metal::uint3(0x40000000u)) ||
        metal::any(bits != as_type<metal::uint3>(sun.xyz)) ||
        metal::any((as_type<metal::uint3>(o) & mask) >= metal::uint3(0x47000000u)))
        return false;
    return metal::abs(metal::dot(ray, ray) - 1.0f) <= 4.0e-6f;
}

inline bool s5_depth07(uint bits) {
    return (bits & 0x7fffffffu) < 0x47800000u;
}

// A valid allMin must lie in (z + 966.15f, hi]. Test for an impossible
// certificate before re-reading any DIR word. A rejection always means
// original city_query, never an inferred miss, hit, or shorter ray.
inline bool s5_window07(float hi, float z, thread float& cut) {
    if (!s5_depth07(as_type<uint>(hi)) || !s5_depth07(as_type<uint>(z))) return false;
    cut = z + 966.15f;
    // S5_PRUNE if (hi <= cut) return false;
    return true;
}

// All readers pass an upper bound on allMin. This is the sole positive
// test for verdict 3. A missing floor never means an empty ray.
inline bool s5_proof07(device const uint* dir, uint address, float ceiling, float cut) {
    const uint word = dir[address];
    const uint bits = word ^ 0xff800000u;
    if (word == 0u || !s5_depth07(bits)) return false;
    const float allMin = as_type<float>(bits);
    return allMin <= ceiling && allMin > cut;
}

// S5_COMPAT_BEGIN
// Only emitted for a legacy S4 without a three-word entry. A native S4
// compact producer already checks these invariants at the source.
struct S07NearMin { uint address; float ceiling, z; };
inline int sun219_residual_min(device const uint* dir, device const uint* pool,
                               metal::float3 o, metal::float3 ray, metal::uint4 frame,
                               thread S07NearMin& outMin) {
    outMin = S07NearMin{};
    S07NearCtx ctx = {};
    const int c = sun219_residual_ctx(dir, pool, o, ray, frame, ctx);
    if (c != 0) return c;
    if (ctx.ci == 0xffffffffu || ctx.nearBase < 36u || (ctx.nearBase & 3u) != 0u ||
        ctx.nearBase >= frame.z || frame.x == 0u || frame.y == 0u || frame.w < 4u) return 0;
    const uint count = (ctx.nearBase - 32u) >> 2u;
    if (ctx.ci >= count || count > frame.z - ctx.nearBase) return 0;
    const uint h = ctx.coarseHiBits, l = ctx.coarseLoBits;
    if (!s5_depth07(h) || !s5_depth07(as_type<uint>(ctx.hi)) ||
        !s5_depth07(as_type<uint>(ctx.z)) || ctx.hi > as_type<float>(h)) return 0;
    float ceiling = ctx.hi;
    if (ctx.state == 2u) {
        if (l != 0xff800000u) return 0;
    } else if (ctx.state == 3u) {
        if (!ctx.lower || !s5_depth07(l) || ((h | l) & 0x7fffffffu) == 0u ||
            as_type<float>(l) > as_type<float>(h)) return 0;
        if (as_type<float>(l) < ceiling) ceiling = as_type<float>(l);
    } else return 0;
    outMin.ceiling = ceiling;
    outMin.z = ctx.z;
    outMin.address = ctx.nearBase + ctx.ci;
    return 0;
}
// S5_COMPACT_BEGIN
// S4 validates NEAR membership, owner and dependencies before exporting
// the absolute word index. Only this lane can consume it, in this call.
inline int s5_lookup_min07(device const uint* dir, device const uint* pool,
                           metal::float3 o, metal::float3 ray, metal::uint4 frame) {
    S07NearMin evidence = {};
    const int c = sun219_residual_min(dir, pool, o, ray, frame, evidence);
    if (c == 1 || c == 2) return c;
    if (c != 0) return -1;
    if (evidence.address < 36u || evidence.address >= frame.z ||
        frame.x == 0u || frame.y == 0u || frame.w < 4u) return 0;
    float cut;
    if (!s5_window07(evidence.ceiling, evidence.z, cut)) return 0;
    return s5_proof07(dir, evidence.address, evidence.ceiling, cut) ? 3 : 0;
}
// S5_FULL_BEGIN
// Both full readers use exactly the same bounds. h/l are the original coarse
// bits. hi is either this lane's validated fine ceiling or the coarse
// ceiling on a complete AUX anti-certificate / intentionally pageless cell.
inline bool s5_floor_at07(device const uint* dir, uint address, uint h, uint l,
                          uint state, bool lower, float hi, float cut) {
    if (!s5_depth07(h) || hi > as_type<float>(h)) return false;
    if (state == 2u) {
        // Only the tagged coarse Upper may carry this metadata.
        if (l != 0xff800000u) return false;
    } else if (state == 3u) {
        if (!lower || !s5_depth07(l) || ((h | l) & 0x7fffffffu) == 0u ||
            as_type<float>(l) > as_type<float>(h)) return false;
        // Cover further limits allMin from above. It is never a substitute
        // for the independent all-caster minimum, even for coplanar faces.
        // S5_PRUNE if (as_type<float>(l) <= cut) return false;
    } else return false;

    const float ceiling = state == 3u && as_type<float>(l) < hi ? as_type<float>(l) : hi;
    return s5_proof07(dir, address, ceiling, cut);
}

// S5_CTX_BEGIN
// Private to one m2_lookup07 call. S4 already validated this exact DIR,
// sun, ticket, column extent, page metadata and the lane's coarse item.
inline bool s5_checked_floor_ctx(
    device const uint* dir, metal::uint4 frame, int cert, thread const S07NearCtx& ctx
) {
    float cut;
    if (cert != 0 || ctx.ci == 0xffffffffu || !s5_window07(ctx.hi, ctx.z, cut)) return false;
    if (frame.x == 0u || frame.y == 0u ||
        frame.w < 4u || ctx.nearBase < 36u || ctx.nearBase >= frame.z ||
        (ctx.nearBase & 3u) != 0u) return false;
    // The first tail starts immediately after one four-word entry per
    // coarse cell. Keep even a bad index out of AUX, SUPER and alignment.
    const uint count = (ctx.nearBase - 32u) >> 2u;
    if (ctx.ci >= count || count > frame.z - ctx.nearBase) return false;
    return s5_floor_at07(dir, ctx.nearBase + ctx.ci, ctx.coarseHiBits,
                         ctx.coarseLoBits, ctx.state, ctx.lower, ctx.hi, cut);
}
// S5_RECHECK_BEGIN
// Fallback reader when context sharing is disabled. S4 still establishes
// the lane and its valid unresolved result, including a complete AUX exit.
inline bool s5_checked_floor(
    device const uint* dir, metal::uint4 frame, int cert, uint ci, float hi, float z
) {
    float cut;
    if (cert != 0 || ci == 0xffffffffu || !s5_window07(hi, z, cut)) return false;
    if (frame.x == 0u || frame.y == 0u ||
        frame.z < 32u || frame.w < 4u) return false;

    // Logical capacity is independent of padding in the real POOL binding.
    // In particular a zero-capacity pool with a four-word binding is legal.
    const uint base = dir[26], cap = dir[21];
    if (base == 0u || dir[16] != frame.x || dir[17] != frame.y ||
        dir[20] != 0x07219001u || dir[22] != 132u ||
        (dir[23] & ~1u) != 2u || cap > frame.w / 132u) return false;
    const uint cw = dir[18], ch = dir[19];
    if (cw == 0u || ch == 0u || cw > 2048u || ch > 2048u) return false;
    const uint count = cw * ch;
    if (ci >= count || base != 32u + 4u * count || dir[24] != base) return false;

    // Validate all offsets before reading even one NEAR word. Never read
    // a SUPER/AUX value to establish a lower bound. 2048^2 cells max.
    const uint aux = dir[27], mode = dir[29], superBase = dir[30];
    // P1 v4: AUX_SOLO is a modifier on a real day/dusk mask. It never
    // supplies NEAR by itself, and a dropped page has a zero NEAR word.
    const uint kind = mode & 3u;
    const uint ry = dir[1];
    if ((mode & ~7u) != 0u || ry < 0x00800000u || ry >= 0x40000000u ||
        (kind == 2u && (dir[23] & 1u) == 0u) ||
        (aux == 0u) != (mode == 0u) ||
        (aux != 0u && (aux != base + count ||
                       kind != (ry > 0x3f000000u ? 1u : 2u)))) return false;
    const uint afterAux = base + count + (aux == 0u ? 0u : 4u * count);
    if (superBase != 0u && superBase != afterAux) return false;
    const uint tiles = ((cw + 3u) >> 2u) * ((ch + 3u) >> 2u);
    const uint end = afterAux + (superBase == 0u ? 0u : 4u * tiles);
    if (end > frame.z || dir[28] != end) return false;

    device const uint* entry = dir + 32u + 4u * ci;
    const uint page = entry[2], seal = entry[3];
    const uint state = seal & 3u, code = seal >> 2u;
    const uint h = entry[0], l = entry[1];
    if (page > cap || (page == 0u) != (code == 0u)) return false;
    if (page == 0u && h != as_type<uint>(hi)) return false;
    return s5_floor_at07(dir, base + ci, h, l, state, (dir[23] & 1u) != 0u, hi, cut);
}
// S5_READ_END

// Only the compact C02 verdict crosses the lookup/RT boundary. All other
// arguments are the original shadow query inputs, with the origin lifted once.
inline float s5_distance(
    metal::float3 o, metal::float3 ray, int cert,
    constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    constant _mslBufferSizes& _buffer_sizes
) {
    if (cert == 3 && s5_ray_ok(o, ray, g)) {
        const metal::float2 hit = nativeHit(o, ray, 1150.0, 0.58, nativeScene);
        const uint raw = as_type<uint>(hit.x);
        const uint id = as_type<uint>(hit.y);
        // Preserve the miss pair and distinguish it from a hit at tMax.
        // The 218 primitive AS is capped at 2^24 entries (exact float IDs).
        if (id == as_type<uint>(-1.0f)) {
            if (raw == as_type<uint>(1150.0f)) return hit.x;
        } else if (id < as_type<uint>(16777216.0f) &&
                   raw > as_type<uint>(0.84f * 1150.0f) && raw <= as_type<uint>(1150.0f)) {
            // A near result contradicts the certificate. A malformed result
            // also defers to the original. Never clamp to a projected bound.
            if (as_type<uint>(float(uint(hit.y))) == id) return hit.x;
        }
    }
    return city_query(o, ray, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes).d;
}
