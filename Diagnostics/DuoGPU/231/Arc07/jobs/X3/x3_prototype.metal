// ============================================================================
// SkyArc Arc07 · X3 Offline MSL Prototype — Visibility-Sample Material Grouping
// ============================================================================
// STATUS: OFFLINE PROTOTYPE ONLY (NOT COMPILED, NOT RUN ON METAL/GPU).
// SCOPE : Main-view opaque facades (part == 3.5) ONLY.
//         Glass (32/37/63), Kovik (54..60), Water (31), planar reflections
//         (facade_clip_fs), terrain, vehicles, map, and preview remain on
//         frozen F (or A if F unavailable).
// FALLBACK: Function constant X3_ENABLED defaults to false; runtime gate checks
//           scene_gen, queue_capacity, and !map && !preview before dispatch.
//           Any violation aborts X3 and executes unmodified frozen F.
// ============================================================================

#include <metal_stdlib>
#include <simd/simd.h>
using namespace metal;

// ----------------------------------------------------------------------------
// 0. Compile-Time Specialization & Constants
// ----------------------------------------------------------------------------
constant bool X3_ENABLED       [[function_constant(0)]]; // Default: false -> fallback F
constant uint X3_BUCKET_ID     [[function_constant(1)]]; // Specialized bucket per PSO
constant bool X3_NOOP_CONTROL  [[function_constant(2)]]; // Fixed-cost passthrough control

constant uint X3_NUM_BUCKETS   = 6u;
constant uint X3_BUCKET_EMISSIVE   = 0u; // raw in {47, 49, 51, 52, 53}
constant uint X3_BUCKET_METAL_TRIM = 1u; // raw in {33, 34, 35}
constant uint X3_BUCKET_WALL_EARLY = 2u; // raw in {42, 43, 44, 45} (wood/metal/louvre)
constant uint X3_BUCKET_WALL_BRICK = 3u; // wall_finish masonry (38..41, 64->39, ULP interior)
constant uint X3_BUCKET_PAVING     = 4u; // district_paving + optional street_contact
constant uint X3_BUCKET_FALLBACK_F = 5u; // glass/kovik/water/unknown -> excluded from X3!

constant uint X3_TG_WIDTH      = 8u;
constant uint X3_TG_HEIGHT     = 8u;
constant uint X3_SHADE_TG_SIZE = 64u; // 2 Apple Silicon SIMD groups (32 lanes each)

// ----------------------------------------------------------------------------
// 1. Shared Data Structures (Aligned to Frozen F Facade Vertex Stride = 24 B)
// ----------------------------------------------------------------------------
struct FacadeVertexPacked {
    packed_float3 p;              // 12 B @ offset 0
    char4         normal_mat;     //  4 B @ offset 12 (xyz=normal, w=material)
    float         u;              //  4 B @ offset 16
    short2        vw;             //  4 B @ offset 20
}; // Total: 24 bytes (matches graphics/src/apple/pipeline.rs FACADE_STRIDE)

struct X3Globals {
    float4x4 vp;
    float4   eye;
    float4   origin;
    float4   sun;
    uint2    viewport_size;       // Balanced internal: 1536 x 1081
    uint     scene_gen;           // Monotonic Dynamic-World snapshot generation
    uint     queue_capacity;      // Hard cap; overflow -> atomic fallback to F
    uint     flags;               // bit0=main_view, bit1=flight_mode, bit2=!map, bit3=!preview
    uint     _pad0;
};

// Visibility Buffer texel payload (8 bytes/pixel, R32G32_UINT or RG32UInt texture):
//   vis.x = (page_id << 24) | (tri_id & 0x00FFFFFF); 0 == uncovered background
//   vis.y = pack_unorm2x16(bary_u, bary_v); bary_w = 1 - u - v
struct X3WorkItem {
    uint  packed_xy;              // (y << 16) | x  (4 B)
    uint  vis_x;                  // page_id + tri_id (4 B)
    uint  vis_y;                  // packed screen-space barycentrics (4 B)
}; // 12 bytes/sample in compacted global worklist

struct X3QueueHeader {
    atomic_uint bucket_counts[X3_NUM_BUCKETS];
    uint        bucket_offsets[X3_NUM_BUCKETS];
    atomic_uint total_enqueued;
    atomic_uint overflow_flag;    // 1 if total_enqueued > queue_capacity
    uint        stamped_scene_gen;// Must equal g.scene_gen on every pass
    uint        fallback_to_f;    // 1 if stale_gen || overflow || !eligible
};

struct X3IndirectDispatchArgs {
    uint threadgroupsPerGrid[3];  // Matches MTLDispatchThreadgroupsIndirectArguments
};

// ----------------------------------------------------------------------------
// 2. Exact Frozen-F Material Predicate Classifier (NO Vertex-Tag Shortcut!)
// ----------------------------------------------------------------------------
// Preserves raw paint.w exact comparisons vs metal::rint(paint.w) semantics
// from daylight.metal f1_forward() lines 4928-5056 and wall-guard 27 cases.
inline uint x3_classify_bucket(float raw_paint_w) {
    float m = metal::rint(raw_paint_w);

    // 1) Emissive/special exact checks inside [47, 53]
    if ((raw_paint_w >= 47.0f) && (raw_paint_w <= 53.0f)) {
        if ((raw_paint_w == 51.0f) || (raw_paint_w == 52.0f) ||
            (raw_paint_w == 47.0f) || (raw_paint_w == 53.0f) ||
            (raw_paint_w == 49.0f)) {
            return X3_BUCKET_EMISSIVE;
        }
    }

    // 2) material_1 >= 32 branches
    if (m >= 32.0f) {
        if ((raw_paint_w == 33.0f) || (raw_paint_w == 34.0f) || (raw_paint_w == 35.0f)) {
            return X3_BUCKET_METAL_TRIM;
        }
        if (((raw_paint_w >= 38.0f) && (raw_paint_w <= 45.0f)) || (m == 64.0f)) {
            float k2 = (m == 64.0f) ? 39.0f : raw_paint_w;
            if ((k2 == 42.0f) || (k2 == 43.0f) || (k2 == 44.0f) || (k2 == 45.0f)) {
                return X3_BUCKET_WALL_EARLY;
            }
            // Includes 38, 39, 40, 41, 64->39 AND ULP interior drift (e.g. 39.999996, 42.999996)
            return X3_BUCKET_WALL_BRICK;
        }
        // Excluded HW-RT materials MUST route to fallback F (never opaque X3 buckets)
        if ((m >= 54.0f) && (m <= 60.0f)) {
            return X3_BUCKET_FALLBACK_F; // kovik_surface (RT)
        }
        if ((m == 32.0f) || (m == 37.0f) || (m == 63.0f)) {
            return X3_BUCKET_FALLBACK_F; // facade_glass (RT)
        }
    }

    // 3) Water (31) excluded from X3 opaque path (daylight.metal:2909 & :5056)
    if ((raw_paint_w == 31.0f) || (m == 31.0f)) {
        return X3_BUCKET_FALLBACK_F;
    }

    return X3_BUCKET_PAVING;
}

// ----------------------------------------------------------------------------
// 3. Perspective-Correct Attribute & Exact Same-Triangle 2x2 Quad Gradients
// ----------------------------------------------------------------------------
// CRITICAL: Compute shaders have NO 2x2 hardware quad derivatives (dfdx/dfdy).
//   (a) Using simd_shuffle across compacted worklist lanes crosses unrelated
//       pixels and destroys BOTH footprint_1 and district_normal.
//   (b) Even mathematically exact continuous partial derivatives (quotient rule)
//       differ from hardware 2x2 quad finite differences on steep oblique
//       triangles (verified on X1 Nora 325 crop: max |err| > 1.25).
//   (c) Re-associating perspective weights (bc*(1/w) vs bc/w) shifts 1-ULP
//       raw paint.w values across exact-equality branches (33/40/43).
// Therefore X3 evaluates the EXACT same-triangle 2x2 quad partner coordinates
// (px.x ^ 1, px.y) and (px.x, px.y ^ 1) and exact (bc / w) / sum(bc / w).
struct X3Reconstructed {
    float3 p_rel;
    float3 p_world;
    float3 dlocal_dx;
    float3 dlocal_dy;
    float3 normal;
    float3 base_rgb;
    float  raw_paint_w;
    float  footprint;
};

inline float3 x3_eval_bary_at_px(float2 s0, float2 s1, float2 s2, uint2 px, float inv_area) {
    float2 pt = float2(px) + float2(0.5f);
    float b0 = ((s1.x - pt.x) * (s2.y - pt.y) - (s1.y - pt.y) * (s2.x - pt.x)) * inv_area;
    float b1 = ((s2.x - pt.x) * (s0.y - pt.y) - (s2.y - pt.y) * (s0.x - pt.x)) * inv_area;
    float b2 = 1.0f - b0 - b1;
    return float3(b0, b1, b2);
}

inline float3 x3_interp3(float3 bc, float3 w, float3 v0, float3 v1, float3 v2) {
    float3 q = bc / w;
    float den = (q.x + q.y) + q.z;
    return (((q.x * v0) + (q.y * v1)) + (q.z * v2)) / den;
}

inline float x3_interp1(float3 bc, float3 w, float v0, float v1, float v2) {
    float3 q = bc / w;
    float den = (q.x + q.y) + q.z;
    return (((q.x * v0) + (q.y * v1)) + (q.z * v2)) / den;
}

inline X3Reconstructed x3_reconstruct_sample(
    uint tri_id,
    uint2 px,
    float2 screen_uv,
    constant X3Globals& g,
    device const FacadeVertexPacked* vertices,
    device const uint* indices
) {
    uint i0 = indices[tri_id * 3u + 0u];
    uint i1 = indices[tri_id * 3u + 1u];
    uint i2 = indices[tri_id * 3u + 2u];

    FacadeVertexPacked v0 = vertices[i0];
    FacadeVertexPacked v1 = vertices[i1];
    FacadeVertexPacked v2 = vertices[i2];

    float3 p0 = float3(v0.p) - g.origin.xyz;
    float3 p1 = float3(v1.p) - g.origin.xyz;
    float3 p2 = float3(v2.p) - g.origin.xyz;

    float4 c0 = g.vp * float4(p0, 1.0f);
    float4 c1 = g.vp * float4(p1, 1.0f);
    float4 c2 = g.vp * float4(p2, 1.0f);

    float3 w = float3(c0.w, c1.w, c2.w);
    float2 vp_f = float2(g.viewport_size);
    float2 s0 = ((c0.xy / c0.w) * float2(0.5f, -0.5f) + 0.5f) * vp_f;
    float2 s1 = ((c1.xy / c1.w) * float2(0.5f, -0.5f) + 0.5f) * vp_f;
    float2 s2 = ((c2.xy / c2.w) * float2(0.5f, -0.5f) + 0.5f) * vp_f;

    float area = (s1.x - s0.x) * (s2.y - s0.y) - (s1.y - s0.y) * (s2.x - s0.x);
    float inv_area = 1.0f / ((abs(area) < 1e-8f) ? 1e-8f : area);

    // Exact screen-space barycentrics at (px) and its 2x2 quad partners (px.x^1, px.y) & (px.x, px.y^1)
    float3 bc   = float3(screen_uv.x, screen_uv.y, 1.0f - screen_uv.x - screen_uv.y);
    float3 bc_x = x3_eval_bary_at_px(s0, s1, s2, uint2(px.x ^ 1u, px.y), inv_area);
    float3 bc_y = x3_eval_bary_at_px(s0, s1, s2, uint2(px.x, px.y ^ 1u), inv_area);

    // Perspective-correct local position (for part == 3.5, local == p_rel - eye)
    float3 L0 = p0 - g.eye.xyz;
    float3 L1 = p1 - g.eye.xyz;
    float3 L2 = p2 - g.eye.xyz;
    float3 local_pos = x3_interp3(bc,   w, L0, L1, L2);
    float3 across    = x3_interp3(bc_x, w, L0, L1, L2);
    float3 down      = x3_interp3(bc_y, w, L0, L1, L2);

    X3Reconstructed r;
    r.p_rel     = local_pos + g.eye.xyz;
    r.p_world   = r.p_rel + g.origin.xyz;
    r.dlocal_dx = (across - local_pos) * ((px.x & 1u) ? -1.0f : 1.0f);
    r.dlocal_dy = (down   - local_pos) * ((px.y & 1u) ? -1.0f : 1.0f);

    // Exact fwidth(local) -> footprint_1 (daylight.metal:5108-5109)
    float3 fw = abs(r.dlocal_dx) + abs(r.dlocal_dy);
    r.footprint = max(0.01f, length(fw));

    // Perspective-correct raw paint.w using exact (bc/w)/sum(bc/w) (NO integer snapping!)
    r.raw_paint_w = x3_interp1(bc, w, float(v0.normal_mat.w), float(v1.normal_mat.w), float(v2.normal_mat.w));

    // Normal reconstruction (supports district_normal sentinel (0.6,-0.8,0) via dlocal_dy x dlocal_dx)
    float3 n0 = float3(v0.normal_mat.xyz) / 127.0f;
    float3 n1 = float3(v1.normal_mat.xyz) / 127.0f;
    float3 n2 = float3(v2.normal_mat.xyz) / 127.0f;
    float3 n_raw = x3_interp3(bc, w, n0, n1, n2);
    if (all(abs(n_raw - float3(0.6f, -0.8f, 0.0f)) < float3(0.0001f))) {
        float3 f6 = cross(r.dlocal_dy, r.dlocal_dx);
        float3 nf = f6 * rsqrt(max(1e-18f, dot(f6, f6)));
        r.normal = (dot(nf, -local_pos) >= 0.0f) ? nf : -nf;
    } else {
        r.normal = normalize(n_raw);
    }

    // Simplified base color unpack placeholder (real integration calls unpack_survey)
    r.base_rgb = float3(v0.u, float(v0.vw.x) * (1.0f / 32767.0f), float(v0.vw.y) * (1.0f / 32767.0f));
    return r;
}

// ----------------------------------------------------------------------------
// 4. Stage 0: Visibility Decode, Classify & Per-Bucket Histogram
// ----------------------------------------------------------------------------
kernel void x3_classify_and_count(
    texture2d<uint, access::read>       vis_tex    [[texture(0)]],
    texture2d<uint, access::write>      bucket_tex [[texture(1)]], // 1 B/px R8Uint cached bucket
    constant X3Globals&                 g          [[buffer(0)]],
    device const FacadeVertexPacked*    vertices   [[buffer(1)]],
    device const uint*                  indices    [[buffer(2)]],
    device X3QueueHeader*               hdr        [[buffer(3)]],
    uint2 gid                                      [[thread_position_in_grid]],
    uint  lid                                      [[thread_index_in_threadgroup]]
) {
    threadgroup atomic_uint tg_counts[X3_NUM_BUCKETS];
    if (lid < X3_NUM_BUCKETS) {
        atomic_store_explicit(&tg_counts[lid], 0u, memory_order_relaxed);
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);

    // Hard eligibility & generation gate
    const bool eligible = X3_ENABLED && ((g.flags & 0xFu) == 0xFu) && (hdr->stamped_scene_gen == g.scene_gen);
    if (eligible && gid.x < g.viewport_size.x && gid.y < g.viewport_size.y) {
        uint2 vis = vis_tex.read(gid).xy;
        if (vis.x != 0u) {
            uint tri_id = (vis.x & 0x00FFFFFFu) - 1u;
            float2 bary = unpack_unorm2x16_to_float(vis.y);
            X3Reconstructed rec = x3_reconstruct_sample(tri_id, gid, bary, g, vertices, indices);
            uint b = x3_classify_bucket(rec.raw_paint_w);
            bucket_tex.write(uint4(b, 0u, 0u, 0u), gid);
            atomic_fetch_add_explicit(&tg_counts[b], 1u, memory_order_relaxed);
        } else {
            bucket_tex.write(uint4(255u, 0u, 0u, 0u), gid); // background sentinel
        }
    }

    threadgroup_barrier(mem_flags::mem_threadgroup);
    if (eligible && lid < X3_NUM_BUCKETS) {
        uint c = atomic_load_explicit(&tg_counts[lid], memory_order_relaxed);
        if (c > 0u) {
            atomic_fetch_add_explicit(&hdr->bucket_counts[lid], c, memory_order_relaxed);
            uint prev_total = atomic_fetch_add_explicit(&hdr->total_enqueued, c, memory_order_relaxed);
            if (prev_total + c > g.queue_capacity) {
                atomic_store_explicit(&hdr->overflow_flag, 1u, memory_order_relaxed);
            }
        }
    }
}

// ----------------------------------------------------------------------------
// 5. Stage 1: Exclusive Prefix Sum & Indirect Dispatch Argument Generation
// ----------------------------------------------------------------------------
kernel void x3_prefix_sum_and_indirect(
    constant X3Globals&         g        [[buffer(0)]],
    device X3QueueHeader*       hdr      [[buffer(1)]],
    device X3IndirectDispatchArgs* args  [[buffer(2)]],
    uint tid                             [[thread_position_in_grid]]
) {
    if (tid != 0u) return;

    bool bad = (!X3_ENABLED) ||
               ((g.flags & 0xFu) != 0xFu) ||
               (hdr->stamped_scene_gen != g.scene_gen) ||
               (atomic_load_explicit(&hdr->overflow_flag, memory_order_relaxed) != 0u);
    hdr->fallback_to_f = bad ? 1u : 0u;

    uint running = 0u;
    for (uint b = 0u; b < X3_NUM_BUCKETS; ++b) {
        uint c = atomic_load_explicit(&hdr->bucket_counts[b], memory_order_relaxed);
        hdr->bucket_offsets[b] = running;
        running += c;
        // Reset bucket_counts to act as atomic write cursor during compaction pass
        atomic_store_explicit(&hdr->bucket_counts[b], 0u, memory_order_relaxed);
        uint tgs = bad ? 0u : ((c + X3_SHADE_TG_SIZE - 1u) / X3_SHADE_TG_SIZE);
        args[b].threadgroupsPerGrid[0] = tgs;
        args[b].threadgroupsPerGrid[1] = 1u;
        args[b].threadgroupsPerGrid[2] = 1u;
    }
}

// ----------------------------------------------------------------------------
// 6. Stage 2: Stream Compaction into Contiguous Per-Bucket Worklist
// ----------------------------------------------------------------------------
kernel void x3_compact_worklist(
    texture2d<uint, access::read>  vis_tex    [[texture(0)]],
    texture2d<uint, access::read>  bucket_tex [[texture(1)]],
    constant X3Globals&            g          [[buffer(0)]],
    device X3QueueHeader*          hdr        [[buffer(1)]],
    device X3WorkItem*             worklist   [[buffer(2)]],
    uint2 gid                                 [[thread_position_in_grid]],
    uint  lid                                 [[thread_index_in_threadgroup]]
) {
    if (hdr->fallback_to_f != 0u) return;

    threadgroup atomic_uint tg_counts[X3_NUM_BUCKETS];
    threadgroup uint        tg_bases[X3_NUM_BUCKETS];
    if (lid < X3_NUM_BUCKETS) {
        atomic_store_explicit(&tg_counts[lid], 0u, memory_order_relaxed);
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);

    uint b = 255u;
    uint local_slot = 0u;
    uint2 vis = uint2(0u);
    if (gid.x < g.viewport_size.x && gid.y < g.viewport_size.y) {
        b = bucket_tex.read(gid).x;
        if (b < X3_NUM_BUCKETS) {
            vis = vis_tex.read(gid).xy;
            local_slot = atomic_fetch_add_explicit(&tg_counts[b], 1u, memory_order_relaxed);
        }
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);

    // One global atomic per bucket per 8x8 tile (reduces contention 64x vs per-pixel atomic)
    if (lid < X3_NUM_BUCKETS) {
        uint c = atomic_load_explicit(&tg_counts[lid], memory_order_relaxed);
        uint global_off = (c > 0u)
            ? atomic_fetch_add_explicit(&hdr->bucket_counts[lid], c, memory_order_relaxed)
            : 0u;
        tg_bases[lid] = hdr->bucket_offsets[lid] + global_off;
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);

    if (b < X3_NUM_BUCKETS) {
        uint dst = tg_bases[b] + local_slot;
        if (dst < g.queue_capacity) {
            worklist[dst] = X3WorkItem{ (gid.y << 16u) | gid.x, vis.x, vis.y };
        }
    }
}

// ----------------------------------------------------------------------------
// 7a. Stage 3a (Fixed-Cost Control): Passthrough Queue-and-Writeback Only
// ----------------------------------------------------------------------------
// Measures pure queue + compact + sync + scatter writeback fixed cost with zero
// shading arithmetic. If this fixed cost alone exceeds available shading savings,
// X3 is rejected without touching full material kernels.
kernel void x3_noop_writeback_kernel(
    texture2d<float, access::read>  passthrough_in [[texture(0)]],
    texture2d<float, access::write> color_out      [[texture(1)]],
    constant X3Globals&             g              [[buffer(0)]],
    device const X3QueueHeader*     hdr            [[buffer(1)]],
    device const X3WorkItem*        worklist       [[buffer(2)]],
    uint tid                                       [[thread_position_in_grid]]
) {
    if (hdr->fallback_to_f != 0u) return;
    uint count = atomic_load_explicit((device atomic_uint*)&hdr->bucket_counts[X3_BUCKET_ID], memory_order_relaxed);
    if (tid >= count) return;

    X3WorkItem item = worklist[hdr->bucket_offsets[X3_BUCKET_ID] + tid];
    uint2 px = uint2(item.packed_xy & 0xFFFFu, item.packed_xy >> 16u);
    float4 c = passthrough_in.read(px);
    color_out.write(c, px);
}

// ----------------------------------------------------------------------------
// 7b. Stage 3b: Specialized Per-Bucket Shading & Masked Writeback
// ----------------------------------------------------------------------------
// One PSO per opaque bucket via X3_BUCKET_ID function constant.
// X3_BUCKET_FALLBACK_F is NEVER dispatched here — those pixels remain on F!
kernel void x3_shade_bucket_kernel(
    texture2d<float, access::write>     color_out  [[texture(0)]],
    constant X3Globals&                 g          [[buffer(0)]],
    device const FacadeVertexPacked*    vertices   [[buffer(1)]],
    device const uint*                  indices    [[buffer(2)]],
    device const X3QueueHeader*         hdr        [[buffer(3)]],
    device const X3WorkItem*            worklist   [[buffer(4)]],
    uint tid                                       [[thread_position_in_grid]]
) {
    if (!X3_ENABLED || (hdr->fallback_to_f != 0u) || (X3_BUCKET_ID >= X3_BUCKET_FALLBACK_F)) {
        return;
    }
    uint count = atomic_load_explicit((device atomic_uint*)&hdr->bucket_counts[X3_BUCKET_ID], memory_order_relaxed);
    if (tid >= count) return;

    X3WorkItem item = worklist[hdr->bucket_offsets[X3_BUCKET_ID] + tid];
    uint2 px = uint2(item.packed_xy & 0xFFFFu, item.packed_xy >> 16u);
    uint tri_id = (item.vis_x & 0x00FFFFFFu) - 1u;
    float2 bary = unpack_unorm2x16_to_float(item.vis_y);

    // Reconstruct attributes + exact same-triangle 2x2 quad gradients (NO quad dfdx/dfdy!)
    X3Reconstructed s = x3_reconstruct_sample(tri_id, px, bary, g, vertices, indices);

    // Compile-time dead-code elimination: ONLY X3_BUCKET_ID branch survives in PSO
    float3 mat_col = s.base_rgb;
    if (X3_BUCKET_ID == X3_BUCKET_EMISSIVE) {
        mat_col = s.base_rgb * 1.45f; // Prototype stub; real integration binds f1_forward emissive path
    } else if (X3_BUCKET_ID == X3_BUCKET_METAL_TRIM) {
        mat_col = (s.raw_paint_w == 33.0f) ? (s.base_rgb * 1.12f + 0.04f) : (s.base_rgb * 0.78f);
    } else if (X3_BUCKET_ID == X3_BUCKET_WALL_EARLY) {
        // Real integration invokes wall_finish early branches (42/43/44/45) with s.raw_paint_w & s.footprint
        mat_col = s.base_rgb * (0.85f + 0.15f * clamp(1.0f - s.footprint, 0.0f, 1.0f));
    } else if (X3_BUCKET_ID == X3_BUCKET_WALL_BRICK) {
        // Real integration invokes wall_finish masonry branch preserving s.raw_paint_w (40 vs 39.999996!)
        float lime = (s.raw_paint_w == 40.0f) ? 0.44f : -0.39f;
        mat_col = s.base_rgb * (1.0f + 0.05f * lime);
    } else if (X3_BUCKET_ID == X3_BUCKET_PAVING) {
        mat_col = s.base_rgb * 0.96f;
    }

    // Prototype daylight proxy; real integration calls land_radiance/ground_radiance + fog + tonemap
    float ndotl = saturate(dot(s.normal, normalize(g.sun.xyz)));
    float3 lit = mat_col * (0.32f + 0.95f * ndotl);
    float3 mapped = lit / (1.0f + lit);
    color_out.write(float4(mapped, 1.0f), px);
}
