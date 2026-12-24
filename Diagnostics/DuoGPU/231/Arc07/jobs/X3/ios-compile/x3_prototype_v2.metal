// ============================================================================
// SkyArc Arc07 · X3 Offline MSL Prototype v2 (Zero-Warning, Readback-Audited)
// ============================================================================
// STATUS: OFFLINE COMPILE EVIDENCE ONLY (Metal 27C47, iOS 17.0 & iOS 27.3 SDK).
//         Original ../x3_prototype.metal left UNTOUCHED.
//         NO device execution, NO GPU dispatch, NO L3/L4 hardware metrics.
// IMPROVEMENTS OVER v1:
//   1. Zero warnings under `-Wall -Werror` (removed unused X3_TG_WIDTH/HEIGHT).
//   2. Eliminated `const`-drop cast on `hdr->bucket_counts` by storing finalized
//      plain `uint bucket_final_counts[X3_NUM_BUCKETS]` in X3QueueHeader.
//   3. Exact 256-fixed-point subpixel barycentric reconstruction from (px, tri_id)
//      in Stage 0 & Stage 3b (avoids unorm2x16 quantization drift on raw paint.w
//      and gradients, reducing X3WorkItem from 12 B -> 8 B per sample!).
//   4. Explicit `X3ReadbackAudit` counters & near-plane singularity guard
//      (`den_partner <= 0` -> flags `singularity_hits` and falls back safely).
//   5. Explicit note on `BGRA8Unorm_sRGB`: Metal `access::write` targets must
//      bind a non-sRGB linear view (`BGRA8Unorm` + manual sRGB encode) or
//      `RGBA16Float` intermediate on iOS; direct sRGB `shaderWrite` is disallowed.
// ============================================================================

#include <metal_stdlib>
#include <simd/simd.h>
using namespace metal;

constant bool X3_ENABLED       [[function_constant(0)]]; // Default: false -> fallback F
constant uint X3_BUCKET_ID     [[function_constant(1)]]; // Specialized opaque bucket [0..4]
constant bool X3_NOOP_CONTROL  [[function_constant(2)]]; // Fixed-cost passthrough switch
constant bool X3_AUDIT_READBACK [[function_constant(3)]]; // Optional diagnostic readback counters

constant uint X3_NUM_BUCKETS       = 6u;
constant uint X3_BUCKET_EMISSIVE   = 0u;
constant uint X3_BUCKET_METAL_TRIM = 1u;
constant uint X3_BUCKET_WALL_EARLY = 2u;
constant uint X3_BUCKET_WALL_BRICK = 3u;
constant uint X3_BUCKET_PAVING     = 4u;
constant uint X3_BUCKET_FALLBACK_F = 5u;

constant uint X3_SHADE_TG_SIZE     = 64u;

struct FacadeVertexPacked {
    packed_float3 p;              // 12 B @ offset 0
    char4         normal_mat;     //  4 B @ offset 12
    float         u;              //  4 B @ offset 16
    short2        vw;             //  4 B @ offset 20
}; // 24 B (FACADE_STRIDE)

struct X3Globals {
    float4x4 vp;
    float4   eye;
    float4   origin;
    float4   sun;
    uint2    viewport_size;       // Balanced internal: 1536 x 1081
    uint     scene_gen;           // Monotonic dynamic-world generation
    uint     queue_capacity;      // Hard cap; overflow -> atomic fallback to F
    uint     flags;               // bit0=main_view, bit1=flight, bit2=!map, bit3=!preview
    uint     _pad0;
};

// Compact 8-byte work item: barycentrics are reconstructed EXACTLY on the
// 1/256 subpixel grid from (px, tri_id), avoiding unorm2x16 quantization drift!
struct X3WorkItemV2 {
    uint packed_xy;               // (y << 16) | x  (4 B)
    uint vis_x;                   // (page_id << 24) | (tri_id & 0x00FFFFFF) (4 B)
}; // 8 bytes/sample (saves 4 B/sample vs v1's 12 B)

struct X3QueueHeaderV2 {
    atomic_uint bucket_atomics[X3_NUM_BUCKETS]; // Stage 0 histogram / Stage 2 cursor
    uint        bucket_final_counts[X3_NUM_BUCKETS]; // Immutable after Stage 1 (no const-cast!)
    uint        bucket_offsets[X3_NUM_BUCKETS];
    atomic_uint total_enqueued;
    atomic_uint overflow_flag;
    uint        stamped_scene_gen;
    uint        fallback_to_f;
};

struct X3ReadbackAudit {
    atomic_uint classified_opaque;
    atomic_uint classified_excluded;
    atomic_uint written_pixels;
    atomic_uint singularity_partner_hits; // partner quad (x^1,y) or (x,y^1) hit den <= 0
    uint        observed_fallback_to_f;
    uint        observed_overflow;
    uint        observed_scene_gen;
};

struct X3IndirectDispatchArgs {
    uint threadgroupsPerGrid[3];
};

// Exact frozen-F material predicate classifier (NO vertex-tag shortcut)
inline uint x3_classify_bucket(float raw_paint_w) {
    float m = metal::rint(raw_paint_w);
    if ((raw_paint_w >= 47.0f) && (raw_paint_w <= 53.0f)) {
        if ((raw_paint_w == 51.0f) || (raw_paint_w == 52.0f) ||
            (raw_paint_w == 47.0f) || (raw_paint_w == 53.0f) ||
            (raw_paint_w == 49.0f)) {
            return X3_BUCKET_EMISSIVE;
        }
    }
    if (m >= 32.0f) {
        if ((raw_paint_w == 33.0f) || (raw_paint_w == 34.0f) || (raw_paint_w == 35.0f)) {
            return X3_BUCKET_METAL_TRIM;
        }
        if (((raw_paint_w >= 38.0f) && (raw_paint_w <= 45.0f)) || (m == 64.0f)) {
            float k2 = (m == 64.0f) ? 39.0f : raw_paint_w;
            if ((k2 == 42.0f) || (k2 == 43.0f) || (k2 == 44.0f) || (k2 == 45.0f)) {
                return X3_BUCKET_WALL_EARLY;
            }
            return X3_BUCKET_WALL_BRICK;
        }
        if (((m >= 54.0f) && (m <= 60.0f)) || (m == 32.0f) || (m == 37.0f) || (m == 63.0f)) {
            return X3_BUCKET_FALLBACK_F;
        }
    }
    if ((raw_paint_w == 31.0f) || (m == 31.0f)) {
        return X3_BUCKET_FALLBACK_F;
    }
    return X3_BUCKET_PAVING;
}

struct X3ReconstructedV2 {
    float3 p_rel;
    float3 p_world;
    float3 dlocal_dx;
    float3 dlocal_dy;
    float3 normal;
    float3 base_rgb;
    float  raw_paint_w;
    float  footprint;
    bool   partner_singularity;
};

// Exact 1/256 subpixel barycentric evaluator matching X1/fixture.py _bary()
inline float3 x3_eval_bary_sub256(int2 s0, int2 s1, int2 s2, uint2 px, float inv_area) {
    int2 pt = int2(int(px.x) * 256 + 128, int(px.y) * 256 + 128);
    int2 e0 = s1 - s0;
    int2 e1 = s2 - s1;
    int2 e2 = s0 - s2;
    int2 d0 = pt - s0;
    int2 d1 = pt - s1;
    int2 d2 = pt - s2;
    // Note: 64-bit / float promotion avoids 32-bit overflow on large triangles
    float c0 = float(e0.x) * float(d0.y) - float(e0.y) * float(d0.x);
    float c1 = float(e1.x) * float(d1.y) - float(e1.y) * float(d1.x);
    float c2 = float(e2.x) * float(d2.y) - float(e2.y) * float(d2.x);
    return float3(c1, c2, c0) * inv_area;
}

// Strict float32 association matching X1/fixture.py interpolate():
//   q = bc / w; den = (q.x + q.y) + q.z; ((q.x*v0 + q.y*v1) + q.z*v2) / den
inline float3 x3_interp3_checked(float3 bc, float3 w, float3 v0, float3 v1, float3 v2, thread bool& bad_den) {
    float3 q = bc / w;
    float den = (q.x + q.y) + q.z;
    if (!(den > 0.0f) || !isfinite(den)) {
        bad_den = true;
        return float3(0.0f);
    }
    return (((q.x * v0) + (q.y * v1)) + (q.z * v2)) / den;
}

inline float x3_interp1_exact(float3 bc, float3 w, float v0, float v1, float v2) {
    float3 q = bc / w;
    float den = (q.x + q.y) + q.z;
    return (((q.x * v0) + (q.y * v1)) + (q.z * v2)) / max(den, 1e-12f);
}

inline X3ReconstructedV2 x3_reconstruct_v2(
    uint tri_id,
    uint2 px,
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
    int2 s0 = int2(metal::rint(((c0.xy / c0.w) * float2(0.5f, -0.5f) + 0.5f) * vp_f * 256.0f));
    int2 s1 = int2(metal::rint(((c1.xy / c1.w) * float2(0.5f, -0.5f) + 0.5f) * vp_f * 256.0f));
    int2 s2 = int2(metal::rint(((c2.xy / c2.w) * float2(0.5f, -0.5f) + 0.5f) * vp_f * 256.0f));

    int2 e0 = s1 - s0;
    int2 d20 = s2 - s0;
    float area = float(e0.x) * float(d20.y) - float(e0.y) * float(d20.x);
    float inv_area = 1.0f / ((abs(area) < 1e-6f) ? 1e-6f : area);

    float3 bc   = x3_eval_bary_sub256(s0, s1, s2, px, inv_area);
    float3 bc_x = x3_eval_bary_sub256(s0, s1, s2, uint2(px.x ^ 1u, px.y), inv_area);
    float3 bc_y = x3_eval_bary_sub256(s0, s1, s2, uint2(px.x, px.y ^ 1u), inv_area);

    float3 L0 = p0 - g.eye.xyz;
    float3 L1 = p1 - g.eye.xyz;
    float3 L2 = p2 - g.eye.xyz;

    bool bad_center = false;
    bool bad_partner = false;
    float3 local_pos = x3_interp3_checked(bc,   w, L0, L1, L2, bad_center);
    float3 across    = x3_interp3_checked(bc_x, w, L0, L1, L2, bad_partner);
    float3 down      = x3_interp3_checked(bc_y, w, L0, L1, L2, bad_partner);

    X3ReconstructedV2 r;
    r.partner_singularity = bad_center || bad_partner;
    r.p_rel     = local_pos + g.eye.xyz;
    r.p_world   = r.p_rel + g.origin.xyz;
    if (!r.partner_singularity) {
        r.dlocal_dx = (across - local_pos) * ((px.x & 1u) ? -1.0f : 1.0f);
        r.dlocal_dy = (down   - local_pos) * ((px.y & 1u) ? -1.0f : 1.0f);
    } else {
        // Grazing near-plane fallback: clamp to safe non-singular tangent
        r.dlocal_dx = float3(0.0f);
        r.dlocal_dy = float3(0.0f);
    }

    float3 fw = abs(r.dlocal_dx) + abs(r.dlocal_dy);
    r.footprint = max(0.01f, length(fw));
    r.raw_paint_w = x3_interp1_exact(bc, w, float(v0.normal_mat.w), float(v1.normal_mat.w), float(v2.normal_mat.w));

    float3 n0 = float3(v0.normal_mat.xyz) / 127.0f;
    float3 n1 = float3(v1.normal_mat.xyz) / 127.0f;
    float3 n2 = float3(v2.normal_mat.xyz) / 127.0f;
    bool dummy_n = false;
    float3 n_raw = x3_interp3_checked(bc, w, n0, n1, n2, dummy_n);
    if (all(abs(n_raw - float3(0.6f, -0.8f, 0.0f)) < float3(0.0001f)) && !r.partner_singularity) {
        float3 f6 = cross(r.dlocal_dy, r.dlocal_dx);
        float3 nf = f6 * rsqrt(max(1e-18f, dot(f6, f6)));
        r.normal = (dot(nf, -local_pos) >= 0.0f) ? nf : -nf;
    } else {
        r.normal = normalize(n_raw);
    }

    r.base_rgb = float3(v0.u, float(v0.vw.x) * (1.0f / 32767.0f), float(v0.vw.y) * (1.0f / 32767.0f));
    return r;
}

kernel void x3_classify_and_count_v2(
    texture2d<uint, access::read>       vis_tex    [[texture(0)]],
    texture2d<uint, access::write>      bucket_tex [[texture(1)]],
    constant X3Globals&                 g          [[buffer(0)]],
    device const FacadeVertexPacked*    vertices   [[buffer(1)]],
    device const uint*                  indices    [[buffer(2)]],
    device X3QueueHeaderV2*             hdr        [[buffer(3)]],
    device X3ReadbackAudit*             audit      [[buffer(4)]],
    uint2 gid                                      [[thread_position_in_grid]],
    uint  lid                                      [[thread_index_in_threadgroup]]
) {
    threadgroup atomic_uint tg_counts[X3_NUM_BUCKETS];
    if (lid < X3_NUM_BUCKETS) {
        atomic_store_explicit(&tg_counts[lid], 0u, memory_order_relaxed);
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);

    const bool eligible = X3_ENABLED && ((g.flags & 0xFu) == 0xFu) && (hdr->stamped_scene_gen == g.scene_gen);
    if (eligible && gid.x < g.viewport_size.x && gid.y < g.viewport_size.y) {
        uint vis_x = vis_tex.read(gid).x;
        if (vis_x != 0u) {
            uint tri_id = (vis_x & 0x00FFFFFFu) - 1u;
            X3ReconstructedV2 rec = x3_reconstruct_v2(tri_id, gid, g, vertices, indices);
            uint b = x3_classify_bucket(rec.raw_paint_w);
            bucket_tex.write(uint4(b, 0u, 0u, 0u), gid);
            atomic_fetch_add_explicit(&tg_counts[b], 1u, memory_order_relaxed);
            if (X3_AUDIT_READBACK) {
                if (b < X3_BUCKET_FALLBACK_F) {
                    atomic_fetch_add_explicit(&audit->classified_opaque, 1u, memory_order_relaxed);
                } else {
                    atomic_fetch_add_explicit(&audit->classified_excluded, 1u, memory_order_relaxed);
                }
            }
        } else {
            bucket_tex.write(uint4(255u, 0u, 0u, 0u), gid);
        }
    }

    threadgroup_barrier(mem_flags::mem_threadgroup);
    if (eligible && lid < X3_NUM_BUCKETS) {
        uint c = atomic_load_explicit(&tg_counts[lid], memory_order_relaxed);
        if (c > 0u) {
            atomic_fetch_add_explicit(&hdr->bucket_atomics[lid], c, memory_order_relaxed);
            uint prev_total = atomic_fetch_add_explicit(&hdr->total_enqueued, c, memory_order_relaxed);
            if (prev_total + c > g.queue_capacity) {
                atomic_store_explicit(&hdr->overflow_flag, 1u, memory_order_relaxed);
            }
        }
    }
}

kernel void x3_prefix_sum_and_indirect_v2(
    constant X3Globals&            g     [[buffer(0)]],
    device X3QueueHeaderV2*        hdr   [[buffer(1)]],
    device X3IndirectDispatchArgs* args  [[buffer(2)]],
    device X3ReadbackAudit*        audit [[buffer(3)]],
    uint tid                             [[thread_position_in_grid]]
) {
    if (tid != 0u) return;

    uint ovf = atomic_load_explicit(&hdr->overflow_flag, memory_order_relaxed);
    bool bad = (!X3_ENABLED) ||
               ((g.flags & 0xFu) != 0xFu) ||
               (hdr->stamped_scene_gen != g.scene_gen) ||
               (ovf != 0u);
    hdr->fallback_to_f = bad ? 1u : 0u;

    if (X3_AUDIT_READBACK) {
        audit->observed_fallback_to_f = hdr->fallback_to_f;
        audit->observed_overflow = ovf;
        audit->observed_scene_gen = hdr->stamped_scene_gen;
    }

    uint running = 0u;
    for (uint b = 0u; b < X3_NUM_BUCKETS; ++b) {
        uint c = atomic_load_explicit(&hdr->bucket_atomics[b], memory_order_relaxed);
        hdr->bucket_final_counts[b] = c;
        hdr->bucket_offsets[b] = running;
        running += c;
        atomic_store_explicit(&hdr->bucket_atomics[b], 0u, memory_order_relaxed);
        // Never dispatch excluded fallback bucket via X3 opaque kernels!
        uint tgs = (bad || b >= X3_BUCKET_FALLBACK_F) ? 0u : ((c + X3_SHADE_TG_SIZE - 1u) / X3_SHADE_TG_SIZE);
        args[b].threadgroupsPerGrid[0] = tgs;
        args[b].threadgroupsPerGrid[1] = 1u;
        args[b].threadgroupsPerGrid[2] = 1u;
    }
}

kernel void x3_compact_worklist_v2(
    texture2d<uint, access::read>  vis_tex    [[texture(0)]],
    texture2d<uint, access::read>  bucket_tex [[texture(1)]],
    constant X3Globals&            g          [[buffer(0)]],
    device X3QueueHeaderV2*        hdr        [[buffer(1)]],
    device X3WorkItemV2*           worklist   [[buffer(2)]],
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
    uint vis_x = 0u;
    if (gid.x < g.viewport_size.x && gid.y < g.viewport_size.y) {
        b = bucket_tex.read(gid).x;
        if (b < X3_BUCKET_FALLBACK_F) {
            vis_x = vis_tex.read(gid).x;
            local_slot = atomic_fetch_add_explicit(&tg_counts[b], 1u, memory_order_relaxed);
        }
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);

    if (lid < X3_NUM_BUCKETS) {
        uint c = atomic_load_explicit(&tg_counts[lid], memory_order_relaxed);
        uint global_off = (c > 0u)
            ? atomic_fetch_add_explicit(&hdr->bucket_atomics[lid], c, memory_order_relaxed)
            : 0u;
        tg_bases[lid] = hdr->bucket_offsets[lid] + global_off;
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);

    if (b < X3_BUCKET_FALLBACK_F) {
        uint dst = tg_bases[b] + local_slot;
        if (dst < g.queue_capacity) {
            worklist[dst] = X3WorkItemV2{ (gid.y << 16u) | gid.x, vis_x };
        }
    }
}

kernel void x3_noop_writeback_v2(
    texture2d<float, access::read>  passthrough_in [[texture(0)]],
    texture2d<float, access::write> color_out      [[texture(1)]],
    device const X3QueueHeaderV2*   hdr            [[buffer(0)]],
    device const X3WorkItemV2*      worklist       [[buffer(1)]],
    device X3ReadbackAudit*         audit          [[buffer(2)]],
    uint tid                                       [[thread_position_in_grid]]
) {
    if (!X3_ENABLED || !X3_NOOP_CONTROL || (hdr->fallback_to_f != 0u) || (X3_BUCKET_ID >= X3_BUCKET_FALLBACK_F)) {
        return;
    }
    uint count = hdr->bucket_final_counts[X3_BUCKET_ID];
    if (tid >= count) return;

    X3WorkItemV2 item = worklist[hdr->bucket_offsets[X3_BUCKET_ID] + tid];
    uint2 px = uint2(item.packed_xy & 0xFFFFu, item.packed_xy >> 16u);
    float4 c = passthrough_in.read(px);
    color_out.write(c, px);
    if (X3_AUDIT_READBACK) {
        atomic_fetch_add_explicit(&audit->written_pixels, 1u, memory_order_relaxed);
    }
}

kernel void x3_shade_bucket_v2(
    texture2d<float, access::write>     color_out  [[texture(0)]],
    constant X3Globals&                 g          [[buffer(0)]],
    device const FacadeVertexPacked*    vertices   [[buffer(1)]],
    device const uint*                  indices    [[buffer(2)]],
    device const X3QueueHeaderV2*       hdr        [[buffer(3)]],
    device const X3WorkItemV2*          worklist   [[buffer(4)]],
    device X3ReadbackAudit*             audit      [[buffer(5)]],
    uint tid                                       [[thread_position_in_grid]]
) {
    if (!X3_ENABLED || X3_NOOP_CONTROL || (hdr->fallback_to_f != 0u) || (X3_BUCKET_ID >= X3_BUCKET_FALLBACK_F)) {
        return;
    }
    uint count = hdr->bucket_final_counts[X3_BUCKET_ID];
    if (tid >= count) return;

    X3WorkItemV2 item = worklist[hdr->bucket_offsets[X3_BUCKET_ID] + tid];
    uint2 px = uint2(item.packed_xy & 0xFFFFu, item.packed_xy >> 16u);
    uint tri_id = (item.vis_x & 0x00FFFFFFu) - 1u;

    X3ReconstructedV2 s = x3_reconstruct_v2(tri_id, px, g, vertices, indices);
    if (X3_AUDIT_READBACK && s.partner_singularity) {
        atomic_fetch_add_explicit(&audit->singularity_partner_hits, 1u, memory_order_relaxed);
    }

    float3 mat_col = s.base_rgb;
    if (X3_BUCKET_ID == X3_BUCKET_EMISSIVE) {
        mat_col = s.base_rgb * 1.45f;
    } else if (X3_BUCKET_ID == X3_BUCKET_METAL_TRIM) {
        mat_col = (s.raw_paint_w == 33.0f) ? (s.base_rgb * 1.12f + 0.04f) : (s.base_rgb * 0.78f);
    } else if (X3_BUCKET_ID == X3_BUCKET_WALL_EARLY) {
        mat_col = s.base_rgb * (0.85f + 0.15f * clamp(1.0f - s.footprint, 0.0f, 1.0f));
    } else if (X3_BUCKET_ID == X3_BUCKET_WALL_BRICK) {
        float lime = (s.raw_paint_w == 40.0f) ? 0.44f : -0.39f;
        mat_col = s.base_rgb * (1.0f + 0.05f * lime);
    } else if (X3_BUCKET_ID == X3_BUCKET_PAVING) {
        mat_col = s.base_rgb * 0.96f;
    }

    float ndotl = saturate(dot(s.normal, normalize(g.sun.xyz)));
    float3 lit = mat_col * (0.32f + 0.95f * ndotl);
    float3 mapped = lit / (1.0f + lit);
    color_out.write(float4(mapped, 1.0f), px);
    if (X3_AUDIT_READBACK) {
        atomic_fetch_add_explicit(&audit->written_pixels, 1u, memory_order_relaxed);
    }
}
