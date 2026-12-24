#include <metal_stdlib>
#include <metal_raytracing>
using namespace metal;
using namespace metal::raytracing;
metal::float2 nativeAny(
    metal::float3 rayStart_1,
    metal::float3 rayVector_1,
    float rayBound_1,
    float rayBias_1,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_1;
    r.direction = rayVector_1;
    r.min_distance = rayBias_1;
    r.max_distance = metal::max(rayBound_1, rayBias_1 + 0.001f);
    intersector<triangle_data> tracer;
    tracer.accept_any_intersection(true);
    auto hit = tracer.intersect(r, nativeScene);
    if (hit.type == intersection_type::none) return metal::float2(rayBound_1, -1.0f);
    return metal::float2(hit.distance, float(hit.primitive_id));
}

metal::float2 nativeHit(
    metal::float3 rayStart_2,
    metal::float3 rayVector_2,
    float rayBound_2,
    float rayBias_2,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_2;
    r.direction = rayVector_2;
    r.min_distance = rayBias_2;
    r.max_distance = metal::max(rayBound_2, rayBias_2 + 0.001f);
    intersector<triangle_data> tracer;
    auto hit = tracer.intersect(r, nativeScene);
    if (hit.type == intersection_type::none) return metal::float2(rayBound_2, -1.0f);
    return metal::float2(hit.distance, float(hit.primitive_id));
}

__attribute__((noinline)) metal::float2 reflectedHit(
    metal::float3 rayStart_3,
    metal::float3 rayVector_3,
    float rayBound_3,
    float rayBias_3,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {    // A closest opaque hit may choose either face of a coplanar pair.
    // Keep hardware traversal, but order its triangle candidates by distance
    // then by the immutable index into this snapshot's surface table.
    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_3;
    r.direction = rayVector_3;
    r.min_distance = rayBias_3;
    r.max_distance = metal::max(rayBound_3, rayBias_3 + 0.001f);
    intersector<triangle_data> opaque;
    auto hit = opaque.intersect(r, nativeScene);
    if (hit.type == intersection_type::none) return metal::float2(rayBound_3, -1.0f);
    r.min_distance = metal::max(rayBias_3, hit.distance - 0.002f);
    r.max_distance = metal::min(r.max_distance, hit.distance + 0.002f);
    intersection_params params;
    params.assume_geometry_type(geometry_type::triangle);
    params.force_opacity(forced_opacity::non_opaque);
    intersection_query<triangle_data> query;
    query.reset(r, nativeScene, params);
    float closest = hit.distance;
    uint index = hit.primitive_id;
    // Committing a hit could prune equal-distance candidates.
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

// Q03 · offline ray-queue probe for the captured city reflection rays (G02).
//
// The parent prepends, verbatim and in this order: <metal_stdlib>,
// <metal_raytracing>, nativeAny, nativeHit, reflectedHit (M01 prepare.py cut of
// D/proof/AA/hardware.metal). This file adds only q03_* symbols.
//
// Inputs are the same-frame capture (G02): oa = origin.xyz + raw city limit,
// rb = direction.xyz + tag, refHit = original (distance bits, narrow id).
// A ray exists exactly when tag bit 13 ("actually called city") is set.
//
//   A   q03_direct              one thread per pixel, trace, write own pixel
//   A'  q03_enqueue + q03_drain same queue, key = 0 (original order)
//   B   q03_enqueue + q03_drain key = use class (stable within batch)
//   C   q03_enqueue + q03_drain key = use class * 16 + direction cell
//
// Original order: the screen is cut into 16x16 batches (row-major batch grid,
// row-major pixels inside a batch). A' keeps that order; B and C are stable
// partitions inside each batch, so every order is reproducible bit for bit.
// Each batch owns `cap` queue slots. Rays ranked >= cap are stamped and run
// one by one through the original direct path at the end of the drain.
// All variants call the unmodified reflectedHit with bias 0.11f.
//
// Performance arm (Q03_VERIFY=false): no atomics, no logs, no clears.
// Verification arm (Q03_VERIFY=true): per-pixel visit counters, out-of-range
// and wrong-batch detection; q03_check compares the full frame to refHit.

using namespace metal;
using namespace metal::raytracing;

constant uint Q03_KEYMODE [[function_constant(0)]]; // 0 A', 1 B, 2 C
constant bool Q03_VERIFY  [[function_constant(1)]];
constant uint Q03_INJECT  [[function_constant(2)]]; // self-test only: 0 none, 1 dup, 2 lost, 3 oob

#define Q03_SIDE   16u
#define Q03_BATCH  256u
#define Q03_SIMDS  8u          // 256 threads / 32 lanes; host requires width 32
#define Q03_USES   9u
#define Q03_DIRS   16u
#define Q03_MISS   0xffffffffu
#define Q03_CALLED (1u << 13)
#define Q03_NARROW (1u << 8)

// Stats slot layout (uint index). Must match probe.rs.
#define S_VALID      0u
#define S_LOST       1u
#define S_DUP        2u
#define S_SPURIOUS   3u
#define S_OOB        4u
#define S_DIST_BITS  5u
#define S_DIST_TOL   6u
#define S_MAX_DIFF   7u
#define S_HITMISS    8u
#define S_ID_TIE     9u
#define S_ID_OTHER   10u
#define S_NARROW     11u
#define S_NARROW_ID  12u
#define S_QUEUED     13u
#define S_OVERFLOW   14u
#define S_OVF_BATCH  15u
#define S_MAX_BATCH  16u
#define S_SIG0       17u
#define S_SIG1       18u
#define S_REF_HITS   19u
#define S_USE_VALID  20u   // 9 entries
#define S_USE_BAD    29u   // 9 entries
#define S_WRITTEN    38u

struct Q03Params {
    uint  width;
    uint  height;
    uint  batches_x;
    uint  batches_y;
    uint  cap;      // queue slots per batch, 0..256
    uint  stamp;    // unique per encode, never 0
    uint  queued;   // check: 1 when counts belong to this variant
    uint  keys;     // enqueue: number of keys for Q03_KEYMODE
    float tol;      // check: distance tolerance in metres, 0 = bit exact
    uint  pad0;
    uint  pad1;
    uint  pad2;
};

struct Q03Ray {
    float3 o;
    float  limit;
    float3 d;
    uint   tag;
};

inline Q03Ray q03_load(texture2d<uint, access::read> oa,
                       texture2d<uint, access::read> rb,
                       uint2 p) {
    uint4 a = oa.read(p);
    uint4 b = rb.read(p);
    Q03Ray r;
    r.o = as_type<float3>(a.xyz);
    r.limit = as_type<float>(a.w);
    r.d = as_type<float3>(b.xyz);
    r.tag = b.w;
    return r;
}

inline bool q03_called(uint tag) {
    return tag != 0u && (tag & Q03_CALLED) != 0u;
}

// Use classes from G02 tags. Unknown tags are kept (class 8) so the
// comparison stays full-frame; they get no special treatment.
inline uint q03_use(uint tag) {
    uint t = tag & 255u;
    if (t == 32u || t == 37u || t == 63u) return 0u; // facade
    if (t == 59u)                         return 1u; // Kovik glass
    if (t == 7u)                          return 2u; // lake
    if (t == 31u)                         return 3u; // river
    if (t >= 1u && t <= 5u)               return 4u; // tower
    if (t == 100u)                        return 5u; // procedural windows
    if (t == 108u)                        return 6u; // other glazing
    if (t == 118u)                        return 7u; // sea
    return 8u;
}

// Octahedral 4x4 direction cell. Non-finite directions go to cell 0.
inline uint q03_dir(float3 d) {
    float3 a = abs(d);
    float s = a.x + a.y + a.z;
    if (!(s > 0.0f) || !all(isfinite(d))) return 0u;
    float2 p = d.xy / s;
    if (d.z < 0.0f) {
        p = (1.0f - abs(p.yx)) * select(float2(-1.0f), float2(1.0f), p >= 0.0f);
    }
    uint2 c = uint2(clamp((p * 0.5f + 0.5f) * 4.0f, 0.0f, 3.0f));
    c = min(c, uint2(3u));
    return c.y * 4u + c.x;
}

inline uint q03_key(Q03Ray r) {
    if (Q03_KEYMODE == 0u) return 0u;
    uint use = q03_use(r.tag);
    if (Q03_KEYMODE == 1u) return use;
    return use * Q03_DIRS + q03_dir(r.d);
}

// The original call: reflectedHit(p, ray, limit, 0.11, nativeScene).
inline uint2 q03_trace(float3 o, float3 d, float limit,
                       primitive_acceleration_structure scene) {
    float2 h = reflectedHit(o, d, limit, 0.11f, scene);
    return uint2(as_type<uint>(h.x), h.y < 0.0f ? Q03_MISS : uint(h.y));
}

inline uint q03_batch_of(uint pix, constant Q03Params& P) {
    uint x = pix % P.width;
    uint y = pix / P.width;
    return (y / Q03_SIDE) * P.batches_x + (x / Q03_SIDE);
}

// Real output write-back. `batch` = 0xffffffff skips the batch check.
inline void q03_write(device uint2* out,
                      device atomic_uint* visits,
                      device atomic_uint* stats,
                      constant Q03Params& P,
                      uint pix, uint batch, uint2 r) {
    uint n = P.width * P.height;
    if (Q03_VERIFY) {
        if (pix >= n || (batch != 0xffffffffu && q03_batch_of(pix, P) != batch)) {
            atomic_fetch_add_explicit(&stats[S_OOB], 1u, memory_order_relaxed);
            return;
        }
        atomic_fetch_add_explicit(&visits[pix], 1u, memory_order_relaxed);
    } else if (pix >= n) {
        return; // bounds guard only
    }
    out[pix] = r;
}

// ---------------------------------------------------------------- A
kernel void q03_direct(texture2d<uint, access::read> oa [[texture(0)]],
                       texture2d<uint, access::read> rb [[texture(1)]],
                       device uint2* out                 [[buffer(0)]],
                       constant Q03Params& P             [[buffer(1)]],
                       primitive_acceleration_structure scene [[buffer(2)]],
                       device atomic_uint* visits [[buffer(3), function_constant(Q03_VERIFY)]],
                       device atomic_uint* stats  [[buffer(4), function_constant(Q03_VERIFY)]],
                       uint2 p [[thread_position_in_grid]]) {
    if (p.x >= P.width || p.y >= P.height) return;
    Q03Ray r = q03_load(oa, rb, p);
    if (!q03_called(r.tag)) return;
    // Absent (function-constant) arguments are never read in the perf arm.
    device atomic_uint* vv = Q03_VERIFY ? visits : nullptr;
    device atomic_uint* ss = Q03_VERIFY ? stats : nullptr;
    uint2 h = q03_trace(r.o, r.d, r.limit, scene);
    q03_write(out, vv, ss, P, p.y * P.width + p.x, 0xffffffffu, h);
}

// ---------------------------------------------------------------- A' B C, pass 1
// One threadgroup of 256 threads per 16x16 batch, lid = row-major pixel.
// scratch: cnt[Q03_SIMDS * keys] | total[keys] | base[keys] | sum[1]
kernel void q03_enqueue(texture2d<uint, access::read> oa [[texture(0)]],
                        texture2d<uint, access::read> rb [[texture(1)]],
                        constant Q03Params& P            [[buffer(1)]],
                        device uint4* queue              [[buffer(5)]],
                        device uint*  counts             [[buffer(6)]],
                        device uint*  stamps             [[buffer(7)]],
                        threadgroup uint* scratch        [[threadgroup(0)]],
                        uint2 tg   [[threadgroup_position_in_grid]],
                        uint  lid  [[thread_index_in_threadgroup]],
                        uint  lane [[thread_index_in_simdgroup]],
                        uint  sg   [[simdgroup_index_in_threadgroup]]) {
    const uint K = P.keys;
    threadgroup uint* cnt   = scratch;
    threadgroup uint* total = scratch + Q03_SIMDS * K;
    threadgroup uint* base  = total + K;
    threadgroup uint* sum   = base + K;

    for (uint i = lid; i < Q03_SIMDS * K; i += Q03_BATCH) cnt[i] = 0u;

    uint2 p = tg * Q03_SIDE + uint2(lid % Q03_SIDE, lid / Q03_SIDE);
    bool inside = p.x < P.width && p.y < P.height;
    Q03Ray r;
    r.o = float3(0.0f); r.limit = 0.0f; r.d = float3(0.0f); r.tag = 0u;
    bool valid = false;
    uint key = 0u;
    if (inside) {
        r = q03_load(oa, rb, p);
        valid = q03_called(r.tag);
        if (valid) key = q03_key(r);
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);

    // Stable rank inside the simdgroup: one round per distinct key present.
    uint rank = 0u;
    bool pending = valid;
    for (;;) {
        uint m = uint(static_cast<simd_vote::vote_t>(simd_ballot(pending)));
        if (m == 0u) break;
        ushort first = ushort(ctz(m));
        uint lk = simd_shuffle(key, first);
        bool mine = pending && key == lk;
        uint mm = uint(static_cast<simd_vote::vote_t>(simd_ballot(mine)));
        if (mine) {
            rank = popcount(mm & ((1u << lane) - 1u));
            pending = false;
        }
        if (lane == uint(first)) cnt[sg * K + lk] = popcount(mm);
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);

    // Per key: exclusive prefix over simdgroups (in place), bin totals.
    if (lid < K) {
        uint s = 0u;
        for (uint g = 0u; g < Q03_SIMDS; ++g) {
            uint c = cnt[g * K + lid];
            cnt[g * K + lid] = s;
            s += c;
        }
        total[lid] = s;
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);

    // Exclusive prefix over keys, simdgroup 0.
    if (sg == 0u) {
        uint carry = 0u;
        for (uint b0 = 0u; b0 < K; b0 += 32u) {
            uint k = b0 + lane;
            uint v = k < K ? total[k] : 0u;
            uint ex = simd_prefix_exclusive_sum(v);
            if (k < K) base[k] = carry + ex;
            carry += simd_sum(v);
        }
        if (lane == 0u) sum[0] = carry;
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);

    uint b = tg.y * P.batches_x + tg.x;
    if (valid) {
        uint pos = base[key] + cnt[sg * K + key] + rank;
        uint pix = p.y * P.width + p.x;
        if (pos < P.cap) {
            uint e = (b * P.cap + pos) * 2u;
            queue[e]      = uint4(as_type<uint3>(r.o), as_type<uint>(r.limit));
            queue[e + 1u] = uint4(as_type<uint3>(r.d), pix);
        } else {
            stamps[pix] = P.stamp; // overflow: falls back individually in drain
        }
    }
    if (lid == 0u) counts[b] = sum[0];
}

// ---------------------------------------------------------------- A' B C, pass 2
// One threadgroup per batch. Consecutive queue entries go to consecutive lanes.
kernel void q03_drain(texture2d<uint, access::read> oa [[texture(0)]],
                      texture2d<uint, access::read> rb [[texture(1)]],
                      device uint2* out                 [[buffer(0)]],
                      constant Q03Params& P             [[buffer(1)]],
                      primitive_acceleration_structure scene [[buffer(2)]],
                      device atomic_uint* visits [[buffer(3), function_constant(Q03_VERIFY)]],
                      device atomic_uint* stats  [[buffer(4), function_constant(Q03_VERIFY)]],
                      device const uint4* queue  [[buffer(5)]],
                      device const uint*  counts [[buffer(6)]],
                      device const uint*  stamps [[buffer(7)]],
                      uint2 tg  [[threadgroup_position_in_grid]],
                      uint  lid [[thread_index_in_threadgroup]],
                      uint2 tpg [[threads_per_threadgroup]]) {
    const uint T = tpg.x;
    device atomic_uint* vv = Q03_VERIFY ? visits : nullptr;
    device atomic_uint* ss = Q03_VERIFY ? stats : nullptr;
    uint b = tg.y * P.batches_x + tg.x;
    uint n = counts[b];
    uint q = min(n, P.cap);
    for (uint i = lid; i < q; i += T) {
        if (Q03_VERIFY && Q03_INJECT == 2u && i + 1u == q) continue; // lost
        uint e = (b * P.cap + i) * 2u;
        uint4 e0 = queue[e];
        uint4 e1 = queue[e + 1u];
        uint pix = e1.w;
        if (Q03_VERIFY && Q03_INJECT == 3u && b == 0u && i == 0u) pix = P.width * P.height; // oob
        uint2 h = q03_trace(as_type<float3>(e0.xyz), as_type<float3>(e1.xyz), as_type<float>(e0.w), scene);
        q03_write(out, vv, ss, P, pix, b, h);
        if (Q03_VERIFY && Q03_INJECT == 1u && b == 0u && i == 0u) q03_write(out, vv, ss, P, pix, b, h); // dup
    }
    if (n > P.cap) { // uniform for the threadgroup
        for (uint j = lid; j < Q03_BATCH; j += T) {
            uint2 p = tg * Q03_SIDE + uint2(j % Q03_SIDE, j / Q03_SIDE);
            if (p.x >= P.width || p.y >= P.height) continue;
            uint pix = p.y * P.width + p.x;
            if (stamps[pix] != P.stamp) continue;
            Q03Ray r = q03_load(oa, rb, p);
            uint2 h = q03_trace(r.o, r.d, r.limit, scene);
            q03_write(out, vv, ss, P, pix, b, h);
        }
    }
}

// ---------------------------------------------------------------- verification
inline uint q03_mix(uint h) {
    h ^= h >> 16; h *= 0x85ebca6bu;
    h ^= h >> 13; h *= 0xc2b2ae35u;
    h ^= h >> 16;
    return h;
}

inline void q03_add(device atomic_uint* stats, uint index, uint v) {
    uint s = simd_sum(v);
    if (simd_is_first() && s != 0u) atomic_fetch_add_explicit(&stats[index], s, memory_order_relaxed);
}

inline void q03_max(device atomic_uint* stats, uint index, uint v) {
    uint s = simd_max(v);
    if (simd_is_first() && s != 0u) atomic_fetch_max_explicit(&stats[index], s, memory_order_relaxed);
}

kernel void q03_check(texture2d<uint, access::read> oa  [[texture(0)]],
                      texture2d<uint, access::read> rb  [[texture(1)]],
                      texture2d<uint, access::read> ref [[texture(2)]],
                      device const uint2* out    [[buffer(0)]],
                      constant Q03Params& P      [[buffer(1)]],
                      device const uint* visits  [[buffer(3)]],
                      device atomic_uint* stats  [[buffer(4)]],
                      device const uint* counts  [[buffer(6)]],
                      uint2 p [[thread_position_in_grid]]) {
    bool inside = p.x < P.width && p.y < P.height;
    uint valid = 0u, lost = 0u, dup = 0u, spurious = 0u, written = 0u;
    uint dbits = 0u, dtol = 0u, diffbits = 0u, hitmiss = 0u, idtie = 0u, idother = 0u;
    uint narrow = 0u, narrowid = 0u, refhits = 0u, sig0 = 0u, sig1 = 0u;
    uint use = 0u, bad = 0u;
    uint queued = 0u, overflow = 0u, ovfb = 0u, maxb = 0u;
    if (inside) {
        uint pix = p.y * P.width + p.x;
        uint tag = rb.read(p).w;
        uint v = visits[pix];
        if (!q03_called(tag)) {
            spurious = v != 0u ? 1u : 0u;
        } else {
            valid = 1u;
            use = q03_use(tag);
            uint2 o = out[pix];
            uint2 r = ref.read(p).xy;
            written = v;
            lost = v == 0u ? 1u : 0u;
            dup = v > 1u ? 1u : 0u;
            refhits = r.y != Q03_MISS ? 1u : 0u;
            if (o.x != r.x) dbits = 1u;
            float diff = abs(as_type<float>(o.x) - as_type<float>(r.x));
            if (!(diff <= P.tol)) dtol = 1u;
            if (isfinite(diff)) diffbits = as_type<uint>(diff);
            bool ho = o.y != Q03_MISS, hr = r.y != Q03_MISS;
            if (ho != hr) hitmiss = 1u;
            else if (o.y != r.y) { if (o.x == r.x) idtie = 1u; else idother = 1u; }
            if ((tag & Q03_NARROW) != 0u) {
                narrow = 1u;
                if (o.y != r.y) narrowid = 1u;
            }
            bad = (dbits | dtol | hitmiss | idtie | idother | lost | dup) != 0u ? 1u : 0u;
            uint h = q03_mix(pix * 0x9e3779b1u ^ o.x);
            h = q03_mix(h ^ (o.y * 0x27d4eb2fu));
            sig0 = h;
            sig1 = q03_mix(h + 0x165667b1u) ^ o.y;
        }
        if (P.queued != 0u && pix < P.batches_x * P.batches_y) {
            uint n = counts[pix];
            queued = min(n, P.cap);
            overflow = n > P.cap ? n - P.cap : 0u;
            ovfb = n > P.cap ? 1u : 0u;
            maxb = n;
        }
    }
    q03_add(stats, S_VALID, valid);
    q03_add(stats, S_LOST, lost);
    q03_add(stats, S_DUP, dup);
    q03_add(stats, S_SPURIOUS, spurious);
    q03_add(stats, S_DIST_BITS, dbits);
    q03_add(stats, S_DIST_TOL, dtol);
    q03_max(stats, S_MAX_DIFF, diffbits);
    q03_add(stats, S_HITMISS, hitmiss);
    q03_add(stats, S_ID_TIE, idtie);
    q03_add(stats, S_ID_OTHER, idother);
    q03_add(stats, S_NARROW, narrow);
    q03_add(stats, S_NARROW_ID, narrowid);
    q03_add(stats, S_QUEUED, queued);
    q03_add(stats, S_OVERFLOW, overflow);
    q03_add(stats, S_OVF_BATCH, ovfb);
    q03_max(stats, S_MAX_BATCH, maxb);
    q03_add(stats, S_SIG0, sig0);
    q03_add(stats, S_SIG1, sig1);
    q03_add(stats, S_REF_HITS, refhits);
    q03_add(stats, S_WRITTEN, written);
    for (uint u = 0u; u < Q03_USES; ++u) {
        q03_add(stats, S_USE_VALID + u, (valid != 0u && use == u) ? 1u : 0u);
        q03_add(stats, S_USE_BAD + u, (bad != 0u && use == u) ? 1u : 0u);
    }
}

// =============================================================================
// QX03 additions. Everything above this line is K/Q03/probe.metal byte for
// byte, so q_A, q_Ap, q_B, q_C, q_empty, all and selftest compile the same
// q03_* functions. Only qx_* symbols follow (O03 F1, F3, F4, F5).
//
//   A16  qx_a16    16x16 batch, T-thread loop over the batch in row-major
//                  pixel order, no compaction, no queue (shape of A' drain)
//   Ac   qx_ac     A16 + threadgroup-memory compaction in original order,
//                  then the same consecutive-lane loop; no device queue
//   null qx_null   one-thread dispatch, valid timestamps (fixed cost)
//   qx_compare     untimed, atomic-free, per-batch partial sums:
//                  sentinel check of a performance-PSO result, or census
//   qx_audit       untimed, atomic-free order audit of the A'/B/C queue
//   qx_spoil       negative control: corrupt output before qx_compare
//   qx_swap        negative control: swap queue slots 0/1 before qx_audit
//
// Q03Params pads are used here only: pad0 = QX flags, pad1 = audit keymode.
// =============================================================================

#define QX_NONE     0xffffffffu
#define QX_SENT     0xeeeeeeeeu
#define QX_FLAG_SENTINEL 1u
#define QX_SIMD_MAX 8u          // 256 threads / 32 lanes

// qx_compare per-batch slot (uint). Must match probe.rs QC_*.
#define QC_VALID    0u
#define QC_LOST     1u          // valid pixel still holds the sentinel
#define QC_DBITS    2u          // distance bits differ from refHit
#define QC_ID       3u          // both hit, id differs
#define QC_HITMISS  4u
#define QC_SPUR     5u          // pixel without ray no longer holds the sentinel
#define QC_WATER    6u          // lake + sea rays
#define QC_USE      7u          // 9 entries
#define QC_SLOT     16u

// qx_audit per-batch slot (uint). Must match probe.rs QA_*.
#define QA_VALID    0u          // rays in the batch, from the textures
#define QA_COUNT    1u          // counts[b] as written by q03_enqueue
#define QA_BADSLOT  2u          // expected slot holds another ray or other bits
#define QA_BADOVF   3u          // expected overflow ray without this stamp
#define QA_REPREV   4u          // slot differs from the previous rung (B: A', C: B)
#define QA_REORIG   5u          // slot differs from the original order
#define QA_SIG      6u          // order-dependent signature of the queue
#define QA_SLOT     8u

// Runtime key (audit only), same classes as q03_key.
inline uint qx_key(Q03Ray r, uint keymode) {
    if (keymode == 0u) return 0u;
    uint use = q03_use(r.tag);
    if (keymode == 1u) return use;
    return use * Q03_DIRS + q03_dir(r.d);
}

inline Q03Ray qx_none() {
    Q03Ray r;
    r.o = float3(0.0f); r.limit = 0.0f; r.d = float3(0.0f); r.tag = 0u;
    return r;
}

// ---------------------------------------------------------------- A16
// One threadgroup of T threads per 16x16 batch (grid = batch grid, like the
// drain). Thread lid handles batch pixels lid, lid + T, ... in row-major
// order. Pixels without a ray leave their lane idle.
kernel void qx_a16(texture2d<uint, access::read> oa [[texture(0)]],
                   texture2d<uint, access::read> rb [[texture(1)]],
                   device uint2* out                 [[buffer(0)]],
                   constant Q03Params& P             [[buffer(1)]],
                   primitive_acceleration_structure scene [[buffer(2)]],
                   device atomic_uint* visits [[buffer(3), function_constant(Q03_VERIFY)]],
                   device atomic_uint* stats  [[buffer(4), function_constant(Q03_VERIFY)]],
                   uint2 tg  [[threadgroup_position_in_grid]],
                   uint  lid [[thread_index_in_threadgroup]],
                   uint2 tpg [[threads_per_threadgroup]]) {
    const uint T = tpg.x;
    device atomic_uint* vv = Q03_VERIFY ? visits : nullptr;
    device atomic_uint* ss = Q03_VERIFY ? stats : nullptr;
    uint b = tg.y * P.batches_x + tg.x;
    for (uint j = lid; j < Q03_BATCH; j += T) {
        uint2 p = tg * Q03_SIDE + uint2(j % Q03_SIDE, j / Q03_SIDE);
        if (p.x >= P.width || p.y >= P.height) continue;
        Q03Ray r = q03_load(oa, rb, p);
        if (!q03_called(r.tag)) continue;
        uint2 h = q03_trace(r.o, r.d, r.limit, scene);
        q03_write(out, vv, ss, P, p.y * P.width + p.x, b, h);
    }
}

// ---------------------------------------------------------------- Ac
// A16 plus compaction in threadgroup memory. Chunks of T pixels are read in
// row-major order; rays are packed in that order (the order A' gets from its
// device queue with key 0), then consecutive entries go to consecutive lanes.
// T is a multiple of 32 (host checks SIMD width 32), 256 % T == 0.
kernel void qx_ac(texture2d<uint, access::read> oa [[texture(0)]],
                  texture2d<uint, access::read> rb [[texture(1)]],
                  device uint2* out                 [[buffer(0)]],
                  constant Q03Params& P             [[buffer(1)]],
                  primitive_acceleration_structure scene [[buffer(2)]],
                  device atomic_uint* visits [[buffer(3), function_constant(Q03_VERIFY)]],
                  device atomic_uint* stats  [[buffer(4), function_constant(Q03_VERIFY)]],
                  uint2 tg   [[threadgroup_position_in_grid]],
                  uint  lid  [[thread_index_in_threadgroup]],
                  uint  lane [[thread_index_in_simdgroup]],
                  uint  sg   [[simdgroup_index_in_threadgroup]],
                  uint2 tpg  [[threads_per_threadgroup]]) {
    threadgroup uint4 ent[2u * Q03_BATCH];   // 8 KiB: (o, limit), (d, pix)
    threadgroup uint  cnt[QX_SIMD_MAX];
    const uint T = tpg.x;
    const uint G = T / 32u;
    device atomic_uint* vv = Q03_VERIFY ? visits : nullptr;
    device atomic_uint* ss = Q03_VERIFY ? stats : nullptr;
    uint b = tg.y * P.batches_x + tg.x;
    uint n = 0u; // uniform running count
    for (uint c = 0u; c < Q03_BATCH; c += T) {
        uint j = c + lid;
        uint2 p = tg * Q03_SIDE + uint2(j % Q03_SIDE, j / Q03_SIDE);
        Q03Ray r = qx_none();
        bool valid = false;
        if (j < Q03_BATCH && p.x < P.width && p.y < P.height) {
            r = q03_load(oa, rb, p);
            valid = q03_called(r.tag);
        }
        uint m = uint(static_cast<simd_vote::vote_t>(simd_ballot(valid)));
        uint rank = popcount(m & ((1u << lane) - 1u));
        if (lane == 0u) cnt[sg] = popcount(m);
        threadgroup_barrier(mem_flags::mem_threadgroup);
        uint before = 0u;
        uint total = 0u;
        for (uint g = 0u; g < G; ++g) {
            uint v = cnt[g];
            before += g < sg ? v : 0u;
            total += v;
        }
        if (valid) {
            uint pos = n + before + rank;
            ent[2u * pos]      = uint4(as_type<uint3>(r.o), as_type<uint>(r.limit));
            ent[2u * pos + 1u] = uint4(as_type<uint3>(r.d), p.y * P.width + p.x);
        }
        n += total;
        threadgroup_barrier(mem_flags::mem_threadgroup);
    }
    for (uint i = lid; i < n; i += T) {
        uint4 e0 = ent[2u * i];
        uint4 e1 = ent[2u * i + 1u];
        uint2 h = q03_trace(as_type<float3>(e0.xyz), as_type<float3>(e1.xyz), as_type<float>(e0.w), scene);
        q03_write(out, vv, ss, P, e1.w, b, h);
    }
}

// ---------------------------------------------------------------- null
// One thread. Writes only for an impossible width, so it cannot be removed.
kernel void qx_null(device uint2* out       [[buffer(0)]],
                    constant Q03Params& P   [[buffer(1)]],
                    uint t [[thread_position_in_grid]]) {
    if (P.width == 0u) out[t] = uint2(P.stamp, 0u);
}

// ---------------------------------------------------------------- compare
// Untimed, no atomics. One threadgroup of 256 threads per batch, lid =
// row-major pixel. Sentinel flag: compare `out` (pre-filled with 0xEE by the
// host outside timing, then written by the performance PSO) against refHit.
// Without the flag only the census columns are filled and `out` is not read.
kernel void qx_compare(texture2d<uint, access::read> rb  [[texture(1)]],
                       texture2d<uint, access::read> ref [[texture(2)]],
                       device const uint2* out  [[buffer(0)]],
                       constant Q03Params& P    [[buffer(1)]],
                       device uint* res         [[buffer(9)]],
                       uint2 tg   [[threadgroup_position_in_grid]],
                       uint  lid  [[thread_index_in_threadgroup]],
                       uint  lane [[thread_index_in_simdgroup]],
                       uint  sg   [[simdgroup_index_in_threadgroup]]) {
    threadgroup uint part[QX_SIMD_MAX * QC_SLOT];
    uint v[QC_SLOT];
    for (uint k = 0u; k < QC_SLOT; ++k) v[k] = 0u;
    bool sentinel = (P.pad0 & QX_FLAG_SENTINEL) != 0u;
    uint b = tg.y * P.batches_x + tg.x;
    uint2 p = tg * Q03_SIDE + uint2(lid % Q03_SIDE, lid / Q03_SIDE);
    if (p.x < P.width && p.y < P.height) {
        uint pix = p.y * P.width + p.x;
        uint tag = rb.read(p).w;
        bool called = q03_called(tag);
        if (sentinel) {
            uint2 o = out[pix];
            bool untouched = o.x == QX_SENT && o.y == QX_SENT;
            if (!called) {
                v[QC_SPUR] = untouched ? 0u : 1u;
            } else if (untouched) {
                v[QC_LOST] = 1u;
            } else {
                uint2 r = ref.read(p).xy;
                v[QC_DBITS] = o.x != r.x ? 1u : 0u;
                bool ho = o.y != Q03_MISS, hr = r.y != Q03_MISS;
                if (ho != hr) v[QC_HITMISS] = 1u;
                else if (o.y != r.y) v[QC_ID] = 1u;
            }
        }
        if (called) {
            uint u = q03_use(tag);
            v[QC_VALID] = 1u;
            v[QC_USE + u] = 1u;
            v[QC_WATER] = (u == 2u || u == 7u) ? 1u : 0u;
        }
    }
    for (uint k = 0u; k < QC_SLOT; ++k) {
        uint s = simd_sum(v[k]);
        if (lane == 0u) part[sg * QC_SLOT + k] = s;
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);
    if (lid < QC_SLOT) {
        uint s = 0u;
        for (uint g = 0u; g < QX_SIMD_MAX; ++g) s += part[g * QC_SLOT + lid];
        res[b * QC_SLOT + lid] = s;
    }
}

// ---------------------------------------------------------------- audit
// Untimed, no atomics. One threadgroup of 256 threads per batch, lid =
// row-major pixel. Every ray computes the slot q03_enqueue must have given
// it: the stable order by (key, lid), i.e. the number of rays in the batch
// with a smaller key, or the same key and a smaller lid. Slots < min(n, cap)
// must hold exactly this ray (pixel and all ray bits); slots >= cap must be
// stamped with this variant's stamp. Also counts rays whose slot differs from
// the previous rung (B vs A', C vs B) and from the original order, and an
// order-dependent signature of the queue as stored (stability across runs).
kernel void qx_audit(texture2d<uint, access::read> oa [[texture(0)]],
                     texture2d<uint, access::read> rb [[texture(1)]],
                     constant Q03Params& P            [[buffer(1)]],
                     device const uint4* queue        [[buffer(5)]],
                     device const uint*  counts       [[buffer(6)]],
                     device const uint*  stamps       [[buffer(7)]],
                     device uint*        res          [[buffer(9)]],
                     uint2 tg   [[threadgroup_position_in_grid]],
                     uint  lid  [[thread_index_in_threadgroup]],
                     uint  lane [[thread_index_in_simdgroup]],
                     uint  sg   [[simdgroup_index_in_threadgroup]]) {
    threadgroup uint kk[Q03_BATCH];
    threadgroup uint kp[Q03_BATCH];
    threadgroup uint part[QX_SIMD_MAX * QA_SLOT];
    const uint km = P.pad1;
    const uint pm = km == 0u ? 0u : km - 1u;
    uint b = tg.y * P.batches_x + tg.x;
    uint2 p = tg * Q03_SIDE + uint2(lid % Q03_SIDE, lid / Q03_SIDE);
    Q03Ray r = qx_none();
    bool valid = false;
    if (p.x < P.width && p.y < P.height) {
        r = q03_load(oa, rb, p);
        valid = q03_called(r.tag);
    }
    kk[lid] = valid ? qx_key(r, km) : QX_NONE;
    kp[lid] = valid ? qx_key(r, pm) : QX_NONE;
    threadgroup_barrier(mem_flags::mem_threadgroup);

    uint v[QA_SLOT];
    for (uint k = 0u; k < QA_SLOT; ++k) v[k] = 0u;
    uint n = counts[b];
    uint q = min(n, P.cap);
    if (valid) {
        uint key = kk[lid];
        uint keyp = kp[lid];
        uint pos = 0u, posp = 0u, pos0 = 0u;
        for (uint j = 0u; j < Q03_BATCH; ++j) {
            uint a = kk[j];
            if (a == QX_NONE) continue;
            uint c = kp[j];
            bool lower = j < lid;
            pos  += (a < key  || (a == key  && lower)) ? 1u : 0u;
            posp += (c < keyp || (c == keyp && lower)) ? 1u : 0u;
            pos0 += lower ? 1u : 0u;
        }
        uint pix = p.y * P.width + p.x;
        v[QA_VALID] = 1u;
        if (pos < q) {
            uint e = (b * P.cap + pos) * 2u;
            uint4 e0 = queue[e];
            uint4 e1 = queue[e + 1u];
            bool same = e1.w == pix
                && all(e0.xyz == as_type<uint3>(r.o)) && e0.w == as_type<uint>(r.limit)
                && all(e1.xyz == as_type<uint3>(r.d));
            v[QA_BADSLOT] = same ? 0u : 1u;
        } else if (pos >= P.cap) {
            v[QA_BADOVF] = stamps[pix] == P.stamp ? 0u : 1u;
        } else {
            v[QA_BADSLOT] = 1u; // counts[b] is short of the rays present
        }
        v[QA_REPREV] = pos != posp ? 1u : 0u;
        v[QA_REORIG] = pos != pos0 ? 1u : 0u;
    }
    if (lid < q) {
        uint e = (b * P.cap + lid) * 2u;
        v[QA_SIG] = q03_mix((b * 0x9e3779b1u) ^ q03_mix(lid * 0x27d4eb2fu ^ queue[e + 1u].w));
    }
    if (lid == 0u) v[QA_COUNT] = n;
    for (uint k = 0u; k < QA_SLOT; ++k) {
        uint s = simd_sum(v[k]);
        if (lane == 0u) part[sg * QA_SLOT + k] = s;
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);
    if (lid < QA_SLOT) {
        uint s = 0u;
        for (uint g = 0u; g < QX_SIMD_MAX; ++g) s += part[g * QA_SLOT + lid];
        res[b * QA_SLOT + lid] = s;
    }
}

// ---------------------------------------------------------------- negative controls
// Never in a performance or verification PSO; the host labels such runs
// `negctl`. One thread per batch.
// spoil: restore the sentinel on the first ray pixel of every batch (lost)
// and flip the lowest distance bit of the last one when it differs (dist).
kernel void qx_spoil(texture2d<uint, access::read> rb [[texture(1)]],
                     device uint2* out                [[buffer(0)]],
                     constant Q03Params& P            [[buffer(1)]],
                     uint2 bb [[thread_position_in_grid]]) {
    if (bb.x >= P.batches_x || bb.y >= P.batches_y) return;
    uint first = QX_NONE, last = QX_NONE;
    for (uint j = 0u; j < Q03_BATCH; ++j) {
        uint2 p = bb * Q03_SIDE + uint2(j % Q03_SIDE, j / Q03_SIDE);
        if (p.x >= P.width || p.y >= P.height) continue;
        if (!q03_called(rb.read(p).w)) continue;
        uint pix = p.y * P.width + p.x;
        if (first == QX_NONE) first = pix;
        last = pix;
    }
    if (first == QX_NONE) return;
    out[first] = uint2(QX_SENT, QX_SENT);
    if (last != first) {
        uint2 o = out[last];
        o.x ^= 1u;
        out[last] = o;
    }
}

// swap: exchange queue slots 0 and 1 of every batch holding >= 2 entries.
kernel void qx_swap(constant Q03Params& P     [[buffer(1)]],
                    device uint4* queue       [[buffer(5)]],
                    device const uint* counts [[buffer(6)]],
                    uint2 bb [[thread_position_in_grid]]) {
    if (bb.x >= P.batches_x || bb.y >= P.batches_y) return;
    uint b = bb.y * P.batches_x + bb.x;
    if (min(counts[b], P.cap) < 2u) return;
    uint e = b * P.cap * 2u;
    uint4 a0 = queue[e];
    uint4 a1 = queue[e + 1u];
    uint4 c0 = queue[e + 2u];
    uint4 c1 = queue[e + 3u];
    queue[e]      = c0;
    queue[e + 1u] = c1;
    queue[e + 2u] = a0;
    queue[e + 3u] = a1;
}
