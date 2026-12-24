// ============================================================================
// SkyArc Arc07 · X3 Round-2 Metal Prototype (Phase-1 Fixed-Cost Microbench)
// ============================================================================
// PURPOSE:
//   Measure X3 Phase-1 fixed cost ONLY (classify + histogram + prefix sum +
//   stream compaction + indirect dispatch + noop passthrough writeback) against
//   a same-input direct passthrough baseline on X1/sample.npz (128x96 crop).
//   Explicitly does NOT attempt to represent full frozen F shading or full
//   1536x1081 main-scene GPU performance.
//
// COMPILE MODE:
//   Host MUST set `CompileOptions::set_fast_math_enabled(false)` to preserve
//   exact IEEE-754 float32 `rint` & equality predicates on `raw_paint_w`.
//
// FALLBACK CONTRACT:
//   `X3_ENABLED` defaults false; runtime checks `flags == 0xF`,
//   `stamped_scene_gen == scene_gen`, and `total_enqueued <= queue_capacity`.
//   Any violation zeroes all indirect dispatches and sets `fallback_to_f = 1`.
//   Excluded HW-RT materials (glass 32/37/63, kovik 54..60, water 31) route to
//   `B5_FALLBACK_F` and are NEVER enqueued or written by X3 opaque kernels.
// ============================================================================

#include <metal_stdlib>
#include <simd/simd.h>
using namespace metal;

constant bool X3_ENABLED          [[function_constant(0)]];
constant uint X3_BUCKET_ID        [[function_constant(1)]];
constant bool X3_AUDIT_WRITE_MASK [[function_constant(2)]];

constant uint X3_NUM_BUCKETS       = 6u;
constant uint X3_BUCKET_EMISSIVE   = 0u;
constant uint X3_BUCKET_METAL_TRIM = 1u;
constant uint X3_BUCKET_WALL_EARLY = 2u;
constant uint X3_BUCKET_WALL_BRICK = 3u;
constant uint X3_BUCKET_PAVING     = 4u;
constant uint X3_BUCKET_FALLBACK_F = 5u;

constant uint X3_SHADE_TG_SIZE     = 64u;

struct X3R2Globals {
    uint width;             // offset 0
    uint height;            // offset 4
    uint scene_gen;         // offset 8
    uint stamped_scene_gen; // offset 12
    uint queue_capacity;    // offset 16
    uint flags;             // offset 20 (bit0=main_view, bit1=flight, bit2=!map, bit3=!preview)
    uint _pad0;             // offset 24
    uint _pad1;             // offset 28
}; // 32 bytes

struct X3R2QueueHeader {
    atomic_uint bucket_atomics[X3_NUM_BUCKETS];      // offset  0..24
    uint        bucket_final_counts[X3_NUM_BUCKETS]; // offset 24..48
    uint        bucket_offsets[X3_NUM_BUCKETS];      // offset 48..72
    atomic_uint total_enqueued;                      // offset 72
    atomic_uint overflow_flag;                       // offset 76
    uint        stamped_scene_gen;                   // offset 80
    uint        fallback_to_f;                       // offset 84
    atomic_uint audit_written_pixels;                // offset 88
    atomic_uint audit_excluded_pixels;               // offset 92
}; // 96 bytes

struct X3R2IndirectArgs {
    uint threadgroups_per_grid[3]; // 12 bytes (matches MTLDispatchThreadgroupsIndirectArguments)
};

struct X3R2WorkItem {
    uint packed_xy; // (y << 16) | x
    uint vis_id;    // 1-based triangle ID from X1/sample.npz
}; // 8 bytes

// Exact frozen-F f1_forward() predicate classifier on per-pixel interpolated paint.w
inline uint x3_r2_classify_bucket(float raw_paint_w) {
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

// ----------------------------------------------------------------------------
// Helper: Reset destination to poison sentinel + zero header & write_count
// ----------------------------------------------------------------------------
kernel void x3_r2_clear_poison(
    texture2d<float, access::read>  poison_in   [[texture(0)]],
    texture2d<float, access::write> dst_rgba    [[texture(1)]],
    constant X3R2Globals&           g           [[buffer(0)]],
    device X3R2QueueHeader*         hdr         [[buffer(1)]],
    device atomic_uint*             write_count [[buffer(2)]],
    uint2 gid                                   [[thread_position_in_grid]]
) {
    if (gid.x < g.width && gid.y < g.height) {
        dst_rgba.write(poison_in.read(gid), gid);
        uint linear = gid.y * g.width + gid.x;
        atomic_store_explicit(&write_count[linear], 0u, memory_order_relaxed);
    }
    if (gid.x == 0u && gid.y == 0u) {
        for (uint b = 0u; b < X3_NUM_BUCKETS; ++b) {
            atomic_store_explicit(&hdr->bucket_atomics[b], 0u, memory_order_relaxed);
            hdr->bucket_final_counts[b] = 0u;
            hdr->bucket_offsets[b] = 0u;
        }
        atomic_store_explicit(&hdr->total_enqueued, 0u, memory_order_relaxed);
        atomic_store_explicit(&hdr->overflow_flag, 0u, memory_order_relaxed);
        hdr->stamped_scene_gen = g.stamped_scene_gen;
        hdr->fallback_to_f = 0u;
        atomic_store_explicit(&hdr->audit_written_pixels, 0u, memory_order_relaxed);
        atomic_store_explicit(&hdr->audit_excluded_pixels, 0u, memory_order_relaxed);
    }
}

// ----------------------------------------------------------------------------
// Baseline Control: Direct 1-Pass Passthrough Copy (No Queue / No Compaction)
// ----------------------------------------------------------------------------
kernel void x3_r2_direct_copy(
    texture2d<uint,  access::read>  vis_id_tex  [[texture(0)]],
    texture2d<float, access::read>  raw_w_tex   [[texture(1)]],
    texture2d<float, access::read>  src_rgba    [[texture(2)]],
    texture2d<float, access::write> dst_rgba    [[texture(3)]],
    constant X3R2Globals&           g           [[buffer(0)]],
    device atomic_uint*             write_count [[buffer(1)]],
    uint2 gid                                   [[thread_position_in_grid]]
) {
    if (gid.x >= g.width || gid.y >= g.height) return;
    uint tid = vis_id_tex.read(gid).x;
    if (tid == 0u) return;
    float raw_w = raw_w_tex.read(gid).x;
    uint b = x3_r2_classify_bucket(raw_w);
    if (b >= X3_BUCKET_FALLBACK_F) return;

    dst_rgba.write(src_rgba.read(gid), gid);
    if (X3_AUDIT_WRITE_MASK) {
        uint linear = gid.y * g.width + gid.x;
        atomic_fetch_add_explicit(&write_count[linear], 1u, memory_order_relaxed);
    }
}

// ----------------------------------------------------------------------------
// Stage 0: Visibility Decode, Exact paint.w Classification & Bucket Histogram
// ----------------------------------------------------------------------------
kernel void x3_r2_classify_and_count(
    texture2d<uint,  access::read>  vis_id_tex [[texture(0)]],
    texture2d<float, access::read>  raw_w_tex  [[texture(1)]],
    texture2d<uint,  access::write> bucket_tex [[texture(2)]],
    constant X3R2Globals&           g          [[buffer(0)]],
    device X3R2QueueHeader*         hdr        [[buffer(1)]],
    uint2 gid                                  [[thread_position_in_grid]],
    uint  lid                                  [[thread_index_in_threadgroup]]
) {
    threadgroup atomic_uint tg_counts[X3_NUM_BUCKETS];
    if (lid < X3_NUM_BUCKETS) {
        atomic_store_explicit(&tg_counts[lid], 0u, memory_order_relaxed);
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);

    const bool eligible = X3_ENABLED && ((g.flags & 0xFu) == 0xFu) && (hdr->stamped_scene_gen == g.scene_gen);
    if (gid.x < g.width && gid.y < g.height) {
        if (eligible) {
            uint tid = vis_id_tex.read(gid).x;
            if (tid != 0u) {
                float raw_w = raw_w_tex.read(gid).x;
                uint b = x3_r2_classify_bucket(raw_w);
                bucket_tex.write(uint4(b, 0u, 0u, 0u), gid);
                atomic_fetch_add_explicit(&tg_counts[b], 1u, memory_order_relaxed);
            } else {
                bucket_tex.write(uint4(255u, 0u, 0u, 0u), gid);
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
            if (lid < X3_BUCKET_FALLBACK_F) {
                uint prev = atomic_fetch_add_explicit(&hdr->total_enqueued, c, memory_order_relaxed);
                if (prev + c > g.queue_capacity) {
                    atomic_store_explicit(&hdr->overflow_flag, 1u, memory_order_relaxed);
                }
            } else {
                atomic_fetch_add_explicit(&hdr->audit_excluded_pixels, c, memory_order_relaxed);
            }
        }
    }
}

// ----------------------------------------------------------------------------
// Stage 1: Exclusive Prefix Sum, Fallback Gate & Indirect Dispatch Arguments
// ----------------------------------------------------------------------------
kernel void x3_r2_prefix_sum_and_indirect(
    constant X3R2Globals&    g    [[buffer(0)]],
    device X3R2QueueHeader*  hdr  [[buffer(1)]],
    device X3R2IndirectArgs* args [[buffer(2)]],
    uint tid                      [[thread_position_in_grid]]
) {
    if (tid != 0u) return;

    uint ovf = atomic_load_explicit(&hdr->overflow_flag, memory_order_relaxed);
    bool bad = (!X3_ENABLED) ||
               ((g.flags & 0xFu) != 0xFu) ||
               (hdr->stamped_scene_gen != g.scene_gen) ||
               (ovf != 0u);
    hdr->fallback_to_f = bad ? 1u : 0u;

    uint running = 0u;
    for (uint b = 0u; b < X3_NUM_BUCKETS; ++b) {
        uint c = atomic_load_explicit(&hdr->bucket_atomics[b], memory_order_relaxed);
        hdr->bucket_final_counts[b] = c;
        hdr->bucket_offsets[b] = running;
        if (b < X3_BUCKET_FALLBACK_F) {
            running += c;
        }
        atomic_store_explicit(&hdr->bucket_atomics[b], 0u, memory_order_relaxed);
        uint tgs = (bad || b >= X3_BUCKET_FALLBACK_F) ? 0u : ((c + X3_SHADE_TG_SIZE - 1u) / X3_SHADE_TG_SIZE);
        args[b].threadgroups_per_grid[0] = tgs;
        args[b].threadgroups_per_grid[1] = 1u;
        args[b].threadgroups_per_grid[2] = 1u;
    }
}

// ----------------------------------------------------------------------------
// Stage 2: Two-Level Stream Compaction into Contiguous Per-Bucket Worklist
// ----------------------------------------------------------------------------
kernel void x3_r2_compact_worklist(
    texture2d<uint, access::read> vis_id_tex [[texture(0)]],
    texture2d<uint, access::read> bucket_tex [[texture(1)]],
    constant X3R2Globals&         g          [[buffer(0)]],
    device X3R2QueueHeader*       hdr        [[buffer(1)]],
    device X3R2WorkItem*          worklist   [[buffer(2)]],
    uint2 gid                                [[thread_position_in_grid]],
    uint  lid                                [[thread_index_in_threadgroup]]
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
    uint vis_id = 0u;
    if (gid.x < g.width && gid.y < g.height) {
        b = bucket_tex.read(gid).x;
        if (b < X3_BUCKET_FALLBACK_F) {
            vis_id = vis_id_tex.read(gid).x;
            local_slot = atomic_fetch_add_explicit(&tg_counts[b], 1u, memory_order_relaxed);
        }
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);

    if (lid < X3_BUCKET_FALLBACK_F) {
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
            worklist[dst] = X3R2WorkItem{ (gid.y << 16u) | gid.x, vis_id };
        }
    }
}

// ----------------------------------------------------------------------------
// Stage 3: Indirect Per-Bucket Noop Passthrough Writeback (Phase-1 Fixed Cost)
// ----------------------------------------------------------------------------
kernel void x3_r2_noop_writeback(
    texture2d<float, access::read>  src_rgba    [[texture(0)]],
    texture2d<float, access::write> dst_rgba    [[texture(1)]],
    constant X3R2Globals&           g           [[buffer(0)]],
    device const X3R2QueueHeader*   hdr         [[buffer(1)]],
    device const X3R2WorkItem*      worklist    [[buffer(2)]],
    device atomic_uint*             write_count [[buffer(3)]],
    device atomic_uint*             audit_total [[buffer(4)]],
    uint tid                                    [[thread_position_in_grid]]
) {
    if (!X3_ENABLED || (hdr->fallback_to_f != 0u) || (X3_BUCKET_ID >= X3_BUCKET_FALLBACK_F)) {
        return;
    }
    uint count = hdr->bucket_final_counts[X3_BUCKET_ID];
    if (tid >= count) return;

    X3R2WorkItem item = worklist[hdr->bucket_offsets[X3_BUCKET_ID] + tid];
    uint2 px = uint2(item.packed_xy & 0xFFFFu, item.packed_xy >> 16u);
    float4 c = src_rgba.read(px);
    dst_rgba.write(c, px);

    if (X3_AUDIT_WRITE_MASK) {
        uint linear = px.y * g.width + px.x;
        atomic_fetch_add_explicit(&write_count[linear], 1u, memory_order_relaxed);
        atomic_fetch_add_explicit(audit_total, 1u, memory_order_relaxed);
    }
}
