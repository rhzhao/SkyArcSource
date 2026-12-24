// ============================================================================
// SkyArc Arc07 · X3 Round-3 Metal Prototype (Near-Full-Frame GPU Timing)
// ============================================================================
// PURPOSE:
//   Measure pure GPU execution time (via MTLCommandBuffer GPUStartTime/GPUEndTime)
//   of X3 Phase-1 fixed cost at near-full-frame resolution (default 12x11 tiles of
//   X1 Nora 325 128x96 sample = 1536x1056 = 1,622,016 px, 97.69% of 1536x1081):
//     Arm A (`direct`):  clear dst_rgba + 1-pass direct passthrough read/write.
//     Arm B (`x3_noop`): clear dst_rgba + queue/indirect header clear +
//                        classify_and_count + prefix_sum_and_indirect +
//                        compact_worklist + indirect per-bucket noop writeback.
//   Both arms produce BIT-FOR-BIT IDENTICAL output textures when eligible.
//   Queue overflow (`total_enqueued > queue_capacity`) or stale `scene_gen`
//   atomically aborts X3 (`fallback_to_f = 1`, all indirect TGs = 0).
//
// COMPILE MODE:
//   Host MUST set `CompileOptions::set_fast_math_enabled(false)` so IEEE float32
//   `metal::rint` and exact equality predicates match CPU/F.
//   Does NOT represent full frozen F shading or iPhone A20 Pro performance.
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

struct X3R3Globals {
    uint width;             // offset 0  (default 1536)
    uint height;            // offset 4  (default 1056)
    uint scene_gen;         // offset 8
    uint stamped_scene_gen; // offset 12
    uint queue_capacity;    // offset 16 (overflow -> atomic fallback_to_f = 1)
    uint flags;             // offset 20 (0xF = main_view|flight|!map|!preview)
    uint _pad0;             // offset 24
    uint _pad1;             // offset 28
}; // 32 bytes

struct X3R3QueueHeader {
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

struct X3R3IndirectArgs {
    uint threadgroups_per_grid[3]; // 12 bytes
};

struct X3R3WorkItem {
    uint packed_xy; // (y << 16) | x
    uint vis_id;    // 1-based triangle ID from tiled X1/sample.npz
}; // 8 bytes

inline uint x3_r3_classify_bucket(float raw_paint_w) {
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
// Clear for Direct Arm: Reset dst_rgba to poison sentinel (+ write_count if audit)
// ----------------------------------------------------------------------------
kernel void x3_r3_clear_dst(
    texture2d<float, access::read>  poison_in   [[texture(0)]],
    texture2d<float, access::write> dst_rgba    [[texture(1)]],
    constant X3R3Globals&           g           [[buffer(0)]],
    device atomic_uint*             write_count [[buffer(1)]],
    uint2 gid                                   [[thread_position_in_grid]]
) {
    if (gid.x < g.width && gid.y < g.height) {
        dst_rgba.write(poison_in.read(gid), gid);
        if (X3_AUDIT_WRITE_MASK) {
            uint linear = gid.y * g.width + gid.x;
            atomic_store_explicit(&write_count[linear], 0u, memory_order_relaxed);
        }
    }
}

// ----------------------------------------------------------------------------
// Clear for X3 Arm (INCLUDED in timed CB!): Reset dst_rgba + QueueHeader + IndirectArgs
// ----------------------------------------------------------------------------
kernel void x3_r3_clear_all(
    texture2d<float, access::read>  poison_in   [[texture(0)]],
    texture2d<float, access::write> dst_rgba    [[texture(1)]],
    constant X3R3Globals&           g           [[buffer(0)]],
    device X3R3QueueHeader*         hdr         [[buffer(1)]],
    device X3R3IndirectArgs*        args        [[buffer(2)]],
    device atomic_uint*             write_count [[buffer(3)]],
    device atomic_uint*             audit_total [[buffer(4)]],
    uint2 gid                                   [[thread_position_in_grid]]
) {
    if (gid.x < g.width && gid.y < g.height) {
        dst_rgba.write(poison_in.read(gid), gid);
        if (X3_AUDIT_WRITE_MASK) {
            uint linear = gid.y * g.width + gid.x;
            atomic_store_explicit(&write_count[linear], 0u, memory_order_relaxed);
        }
    }
    if (gid.x == 0u && gid.y == 0u) {
        for (uint b = 0u; b < X3_NUM_BUCKETS; ++b) {
            atomic_store_explicit(&hdr->bucket_atomics[b], 0u, memory_order_relaxed);
            hdr->bucket_final_counts[b] = 0u;
            hdr->bucket_offsets[b] = 0u;
            args[b].threadgroups_per_grid[0] = 0u;
            args[b].threadgroups_per_grid[1] = 1u;
            args[b].threadgroups_per_grid[2] = 1u;
        }
        atomic_store_explicit(&hdr->total_enqueued, 0u, memory_order_relaxed);
        atomic_store_explicit(&hdr->overflow_flag, 0u, memory_order_relaxed);
        hdr->stamped_scene_gen = g.stamped_scene_gen;
        hdr->fallback_to_f = 0u;
        atomic_store_explicit(&hdr->audit_written_pixels, 0u, memory_order_relaxed);
        atomic_store_explicit(&hdr->audit_excluded_pixels, 0u, memory_order_relaxed);
        if (X3_AUDIT_WRITE_MASK) {
            atomic_store_explicit(audit_total, 0u, memory_order_relaxed);
        }
    }
}

// ----------------------------------------------------------------------------
// Arm A (Direct Baseline): 1-Pass Passthrough Read/Write (No Queue / No Compact)
// ----------------------------------------------------------------------------
kernel void x3_r3_direct_copy(
    texture2d<uint,  access::read>  vis_id_tex  [[texture(0)]],
    texture2d<float, access::read>  raw_w_tex   [[texture(1)]],
    texture2d<float, access::read>  src_rgba    [[texture(2)]],
    texture2d<float, access::write> dst_rgba    [[texture(3)]],
    constant X3R3Globals&           g           [[buffer(0)]],
    device atomic_uint*             write_count [[buffer(1)]],
    uint2 gid                                   [[thread_position_in_grid]]
) {
    if (gid.x >= g.width || gid.y >= g.height) return;
    uint tid = vis_id_tex.read(gid).x;
    if (tid == 0u) return;
    float raw_w = raw_w_tex.read(gid).x;
    uint b = x3_r3_classify_bucket(raw_w);
    if (b >= X3_BUCKET_FALLBACK_F) return;

    dst_rgba.write(src_rgba.read(gid), gid);
    if (X3_AUDIT_WRITE_MASK) {
        uint linear = gid.y * g.width + gid.x;
        atomic_fetch_add_explicit(&write_count[linear], 1u, memory_order_relaxed);
    }
}

// ----------------------------------------------------------------------------
// Arm B Stage 0: Visibility Decode, Exact paint.w Classification & Histogram
// ----------------------------------------------------------------------------
kernel void x3_r3_classify_and_count(
    texture2d<uint,  access::read>  vis_id_tex [[texture(0)]],
    texture2d<float, access::read>  raw_w_tex  [[texture(1)]],
    texture2d<uint,  access::write> bucket_tex [[texture(2)]],
    constant X3R3Globals&           g          [[buffer(0)]],
    device X3R3QueueHeader*         hdr        [[buffer(1)]],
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
                uint b = x3_r3_classify_bucket(raw_w);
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
// Arm B Stage 1: Exclusive Prefix Sum, Fallback Gate & Indirect Dispatch Args
// ----------------------------------------------------------------------------
kernel void x3_r3_prefix_sum_and_indirect(
    constant X3R3Globals&    g    [[buffer(0)]],
    device X3R3QueueHeader*  hdr  [[buffer(1)]],
    device X3R3IndirectArgs* args [[buffer(2)]],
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
// Arm B Stage 2: Two-Level Stream Compaction into Contiguous Per-Bucket Queue
// ----------------------------------------------------------------------------
kernel void x3_r3_compact_worklist(
    texture2d<uint, access::read> vis_id_tex [[texture(0)]],
    texture2d<uint, access::read> bucket_tex [[texture(1)]],
    constant X3R3Globals&         g          [[buffer(0)]],
    device X3R3QueueHeader*       hdr        [[buffer(1)]],
    device X3R3WorkItem*          worklist   [[buffer(2)]],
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
            worklist[dst] = X3R3WorkItem{ (gid.y << 16u) | gid.x, vis_id };
        }
    }
}

// ----------------------------------------------------------------------------
// Arm B Stage 3: Indirect Per-Bucket Noop Passthrough Writeback
// ----------------------------------------------------------------------------
kernel void x3_r3_noop_writeback(
    texture2d<float, access::read>  src_rgba    [[texture(0)]],
    texture2d<float, access::write> dst_rgba    [[texture(1)]],
    constant X3R3Globals&           g           [[buffer(0)]],
    device const X3R3QueueHeader*   hdr         [[buffer(1)]],
    device const X3R3WorkItem*      worklist    [[buffer(2)]],
    device atomic_uint*             write_count [[buffer(3)]],
    device atomic_uint*             audit_total [[buffer(4)]],
    uint tid                                    [[thread_position_in_grid]]
) {
    if (!X3_ENABLED || (hdr->fallback_to_f != 0u) || (X3_BUCKET_ID >= X3_BUCKET_FALLBACK_F)) {
        return;
    }
    uint count = hdr->bucket_final_counts[X3_BUCKET_ID];
    if (tid >= count) return;

    X3R3WorkItem item = worklist[hdr->bucket_offsets[X3_BUCKET_ID] + tid];
    uint2 px = uint2(item.packed_xy & 0xFFFFu, item.packed_xy >> 16u);
    float4 c = src_rgba.read(px);
    dst_rgba.write(c, px);

    if (X3_AUDIT_WRITE_MASK) {
        uint linear = px.y * g.width + px.x;
        atomic_fetch_add_explicit(&write_count[linear], 1u, memory_order_relaxed);
        atomic_fetch_add_explicit(audit_total, 1u, memory_order_relaxed);
    }
}
