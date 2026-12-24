#include <metal_stdlib>
using namespace metal;

constant uint TG_SIZE = 256;

struct Params {
    float4 side[4];     // frustum side planes relative to `origin`
    float4 w_row;       // row 3 of VP matrix relative to `origin`
    float4 eye;         // xyz = camera eye, w = cell_per_meter = tau * cell_mul / lens_scale
    float4 origin;      // xyz = view origin, w = near_dist (0.55)
    float4 anchor;      // xyz = fixed world grid anchor, w = unused
    uint num_tris;
    uint num_blocks;    // ceil(num_tris / 256)
    uint num_super;     // ceil(num_blocks / 256)
    uint mode_flags;    // bit0: frustum, bit1: continuous_h, bit2: collinear, bit3: respect_fixed
};

struct DrawIndexedIndirect {
    uint index_count;
    uint instance_count;
    uint first_index;
    int  base_vertex;
    uint base_instance;
};

static inline bool eval_tri(
    float3 p0,
    float3 p1,
    float3 p2,
    constant Params& c,
    device const uint* fixed_bits,
    uint tid
) {
    if ((c.mode_flags & 1u) != 0u) {
        float3 q0 = p0 - c.origin.xyz;
        float3 q1 = p1 - c.origin.xyz;
        float3 q2 = p2 - c.origin.xyz;
        float w0 = dot(c.w_row.xyz, q0) + c.w_row.w;
        float w1 = dot(c.w_row.xyz, q1) + c.w_row.w;
        float w2 = dot(c.w_row.xyz, q2) + c.w_row.w;
        if (w0 < 0.05f && w1 < 0.05f && w2 < 0.05f) {
            return false;
        }
        for (uint s = 0; s < 4; ++s) {
            float4 pl = c.side[s];
            if (dot(pl.xyz, q0) + pl.w < 0.0f &&
                dot(pl.xyz, q1) + pl.w < 0.0f &&
                dot(pl.xyz, q2) + pl.w < 0.0f) {
                return false;
            }
        }
    }
    if ((c.mode_flags & 8u) != 0u) {
        if (((fixed_bits[tid >> 5] >> (tid & 31u)) & 1u) != 0u) {
            return true;
        }
    }
    float3 d0 = p0 - c.eye.xyz;
    float3 d1 = p1 - c.eye.xyz;
    float3 d2 = p2 - c.eye.xyz;
    float dist2 = min(dot(d0, d0), min(dot(d1, d1), dot(d2, d2)));
    float dist = max(sqrt(dist2), c.origin.w);
    float raw_h = dist * c.eye.w;
    float inv_h;
    if ((c.mode_flags & 2u) != 0u) {
        inv_h = 1.0f / max(raw_h, 1e-5f);
    } else {
        float e = floor(log2(max(raw_h, 1e-5f)));
        inv_h = exp2(-e);
    }
    int3 g0 = int3(floor((p0 - c.anchor.xyz) * inv_h));
    int3 g1 = int3(floor((p1 - c.anchor.xyz) * inv_h));
    int3 g2 = int3(floor((p2 - c.anchor.xyz) * inv_h));
    if (all(g0 == g1) || all(g1 == g2) || all(g2 == g0)) {
        return false;
    }
    if ((c.mode_flags & 4u) != 0u) {
        float3 e1 = float3(g1 - g0);
        float3 e2 = float3(g2 - g0);
        float3 cr = cross(e1, e2);
        if (dot(cr, cr) < 0.25f) {
            return false;
        }
    }
    return true;
}

// Stage 0 helper: reset atomic counter inside the same compute encoder
kernel void k_reset_counter(device uint* counter [[buffer(0)]], uint tid [[thread_position_in_grid]]) {
    if (tid == 0u) {
        counter[0] = 0u;
    }
}

// Stage 1A: Lower bound - read all triangle indices once (12 B/tri)
kernel void k_read_idx(
    device const uint* indices [[buffer(0)]],
    constant Params& c [[buffer(1)]],
    device uint* sink [[buffer(2)]],
    uint tid [[thread_position_in_grid]]
) {
    if (tid >= c.num_tris) return;
    uint o = tid * 3u;
    uint i0 = indices[o];
    uint i1 = indices[o + 1u];
    uint i2 = indices[o + 2u];
    uint acc = i0 ^ i1 ^ i2;
    if (acc == 0xFFFFFFFFu) {
        sink[0] = acc;
    }
}

// Stage 1B: Lower bound - read all triangle indices + 3 vertex positions (float4, 16B aligned)
kernel void k_read_pos_f4(
    device const uint* indices [[buffer(0)]],
    device const float4* positions [[buffer(1)]],
    constant Params& c [[buffer(2)]],
    device uint* sink [[buffer(3)]],
    uint tid [[thread_position_in_grid]]
) {
    if (tid >= c.num_tris) return;
    uint o = tid * 3u;
    uint i0 = indices[o];
    uint i1 = indices[o + 1u];
    uint i2 = indices[o + 2u];
    float3 p0 = positions[i0].xyz;
    float3 p1 = positions[i1].xyz;
    float3 p2 = positions[i2].xyz;
    float s = (p0.x + p1.x + p2.x) + (p0.y + p1.y + p2.y) + (p0.z + p1.z + p2.z);
    if (as_type<uint>(s) == 0x7FFFFFFFu && c.num_tris == 1u) {
        sink[0] = as_type<uint>(s);
    }
}

// Stage 1C: Lower bound - read all triangle indices + 3 vertex positions (packed_float3, 12B)
kernel void k_read_pos_f3(
    device const uint* indices [[buffer(0)]],
    device const packed_float3* positions [[buffer(1)]],
    constant Params& c [[buffer(2)]],
    device uint* sink [[buffer(3)]],
    uint tid [[thread_position_in_grid]]
) {
    if (tid >= c.num_tris) return;
    uint o = tid * 3u;
    uint i0 = indices[o];
    uint i1 = indices[o + 1u];
    uint i2 = indices[o + 2u];
    float3 p0 = float3(positions[i0]);
    float3 p1 = float3(positions[i1]);
    float3 p2 = float3(positions[i2]);
    float s = (p0.x + p1.x + p2.x) + (p0.y + p1.y + p2.y) + (p0.z + p1.z + p2.z);
    if (as_type<uint>(s) == 0x7FFFFFFFu && c.num_tris == 1u) {
        sink[0] = as_type<uint>(s);
    }
}

// Stage 2: Snap + degenerate culling (zero atomic contention, per-threadgroup reduction, 12B packed_float3 positions)
kernel void k_snap_cull(
    device const uint* indices [[buffer(0)]],
    device const packed_float3* positions [[buffer(1)]],
    constant Params& c [[buffer(2)]],
    device uint* block_counts [[buffer(3)]],
    device const uint* fixed_bits [[buffer(4)]],
    uint tid [[thread_position_in_grid]],
    uint tg_id [[threadgroup_position_in_grid]],
    uint sg_id [[simdgroup_index_in_threadgroup]],
    uint lane [[thread_index_in_simdgroup]],
    uint num_sg [[simdgroups_per_threadgroup]]
) {
    bool keep = false;
    if (tid < c.num_tris) {
        uint o = tid * 3u;
        uint i0 = indices[o];
        uint i1 = indices[o + 1u];
        uint i2 = indices[o + 2u];
        float3 p0 = float3(positions[i0]);
        float3 p1 = float3(positions[i1]);
        float3 p2 = float3(positions[i2]);
        keep = eval_tri(p0, p1, p2, c, fixed_bits, tid);
    }
    uint sg_cnt = simd_sum(uint(keep));
    threadgroup uint sg_sums[8];
    if (lane == 0u) {
        sg_sums[sg_id] = sg_cnt;
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);
    if (sg_id == 0u) {
        uint v = (lane < num_sg) ? sg_sums[lane] : 0u;
        uint tot = simd_sum(v);
        if (lane == 0u) {
            block_counts[tg_id] = tot;
        }
    }
}

// Stage 3A: Single-pass snap + cull + threadgroup-aggregated atomic index compaction
kernel void k_compact_atomic(
    device const uint* indices [[buffer(0)]],
    device const packed_float3* positions [[buffer(1)]],
    constant Params& c [[buffer(2)]],
    device atomic_uint* global_count [[buffer(3)]],
    device uint* out_indices [[buffer(4)]],
    device const uint* fixed_bits [[buffer(5)]],
    uint tid [[thread_position_in_grid]],
    uint sg_id [[simdgroup_index_in_threadgroup]],
    uint lane [[thread_index_in_simdgroup]],
    uint num_sg [[simdgroups_per_threadgroup]]
) {
    bool keep = false;
    uint i0 = 0u, i1 = 0u, i2 = 0u;
    if (tid < c.num_tris) {
        uint o = tid * 3u;
        i0 = indices[o];
        i1 = indices[o + 1u];
        i2 = indices[o + 2u];
        float3 p0 = float3(positions[i0]);
        float3 p1 = float3(positions[i1]);
        float3 p2 = float3(positions[i2]);
        keep = eval_tri(p0, p1, p2, c, fixed_bits, tid);
    }
    uint lane_off = simd_prefix_exclusive_sum(uint(keep));
    uint sg_cnt = simd_sum(uint(keep));

    threadgroup uint sg_sums[8];
    threadgroup uint sg_offs[8];
    threadgroup uint tg_base;
    if (lane == 0u) {
        sg_sums[sg_id] = sg_cnt;
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);
    if (sg_id == 0u) {
        uint v = (lane < num_sg) ? sg_sums[lane] : 0u;
        uint off = simd_prefix_exclusive_sum(v);
        uint tot = simd_sum(v);
        if (lane < num_sg) {
            sg_offs[lane] = off;
        }
        if (lane == 0u) {
            tg_base = (tot > 0u)
                ? atomic_fetch_add_explicit(global_count, tot, memory_order_relaxed)
                : 0u;
        }
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);
    if (keep) {
        uint dst = tg_base + sg_offs[sg_id] + lane_off;
        uint out_o = dst * 3u;
        out_indices[out_o]      = i0;
        out_indices[out_o + 1u] = i1;
        out_indices[out_o + 2u] = i2;
    }
}

// Stage 3B (Deterministic order-preserving compaction) - Pass 1: evaluate & write 32-bit mask + block count
kernel void k_mark_blocks(
    device const uint* indices [[buffer(0)]],
    device const packed_float3* positions [[buffer(1)]],
    constant Params& c [[buffer(2)]],
    device uint* bitmasks [[buffer(3)]],
    device uint* block_counts [[buffer(4)]],
    device const uint* fixed_bits [[buffer(5)]],
    uint tid [[thread_position_in_grid]],
    uint tg_id [[threadgroup_position_in_grid]],
    uint sg_id [[simdgroup_index_in_threadgroup]],
    uint lane [[thread_index_in_simdgroup]],
    uint num_sg [[simdgroups_per_threadgroup]]
) {
    bool keep = false;
    if (tid < c.num_tris) {
        uint o = tid * 3u;
        uint i0 = indices[o];
        uint i1 = indices[o + 1u];
        uint i2 = indices[o + 2u];
        float3 p0 = float3(positions[i0]);
        float3 p1 = float3(positions[i1]);
        float3 p2 = float3(positions[i2]);
        keep = eval_tri(p0, p1, p2, c, fixed_bits, tid);
    }
    uint mask = simd_or(keep ? (1u << lane) : 0u);
    uint sg_cnt = popcount(mask);
    threadgroup uint sg_sums[8];
    if (lane == 0u) {
        bitmasks[tg_id * 8u + sg_id] = mask;
        sg_sums[sg_id] = sg_cnt;
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);
    if (sg_id == 0u) {
        uint v = (lane < num_sg) ? sg_sums[lane] : 0u;
        uint tot = simd_sum(v);
        if (lane == 0u) {
            block_counts[tg_id] = tot;
        }
    }
}

// Stage 3B - Pass 2: scan up to 256*256 = 65536 block_counts into block_offsets + super_counts
kernel void k_scan_level1(
    device const uint* block_counts [[buffer(0)]],
    device uint* block_offsets [[buffer(1)]],
    device uint* super_counts [[buffer(2)]],
    constant Params& c [[buffer(3)]],
    uint bid [[thread_position_in_grid]],
    uint tg_id [[threadgroup_position_in_grid]],
    uint sg_id [[simdgroup_index_in_threadgroup]],
    uint lane [[thread_index_in_simdgroup]],
    uint num_sg [[simdgroups_per_threadgroup]]
) {
    uint val = (bid < c.num_blocks) ? block_counts[bid] : 0u;
    uint lane_off = simd_prefix_exclusive_sum(val);
    uint sg_cnt = simd_sum(val);

    threadgroup uint sg_sums[8];
    threadgroup uint sg_offs[8];
    if (lane == 0u) {
        sg_sums[sg_id] = sg_cnt;
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);
    if (sg_id == 0u) {
        uint v = (lane < num_sg) ? sg_sums[lane] : 0u;
        uint off = simd_prefix_exclusive_sum(v);
        uint tot = simd_sum(v);
        if (lane < num_sg) {
            sg_offs[lane] = off;
        }
        if (lane == 0u) {
            super_counts[tg_id] = tot;
        }
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);
    if (bid < c.num_blocks) {
        block_offsets[bid] = sg_offs[sg_id] + lane_off;
    }
}

// Stage 3B - Pass 3: scan up to 256 super_counts into super_offsets + indirect draw arguments
kernel void k_scan_level2(
    device const uint* super_counts [[buffer(0)]],
    device uint* super_offsets [[buffer(1)]],
    device uint* out_total [[buffer(2)]],
    device DrawIndexedIndirect* indirect [[buffer(3)]],
    constant Params& c [[buffer(4)]],
    uint lid [[thread_position_in_threadgroup]],
    uint sg_id [[simdgroup_index_in_threadgroup]],
    uint lane [[thread_index_in_simdgroup]],
    uint num_sg [[simdgroups_per_threadgroup]]
) {
    uint val = (lid < c.num_super) ? super_counts[lid] : 0u;
    uint lane_off = simd_prefix_exclusive_sum(val);
    uint sg_cnt = simd_sum(val);

    threadgroup uint sg_sums[8];
    threadgroup uint sg_offs[8];
    if (lane == 0u) {
        sg_sums[sg_id] = sg_cnt;
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);
    if (sg_id == 0u) {
        uint v = (lane < num_sg) ? sg_sums[lane] : 0u;
        uint off = simd_prefix_exclusive_sum(v);
        uint tot = simd_sum(v);
        if (lane < num_sg) {
            sg_offs[lane] = off;
        }
        if (lane == 0u) {
            out_total[0] = tot;
            indirect[0] = DrawIndexedIndirect { tot * 3u, 1u, 0u, 0, 0u };
        }
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);
    if (lid < c.num_super) {
        super_offsets[lid] = sg_offs[sg_id] + lane_off;
    }
}

// Stage 3B - Pass 4: scatter compacted indices in exact input triangle order
kernel void k_scatter_ordered(
    device const uint* indices [[buffer(0)]],
    device const uint* bitmasks [[buffer(1)]],
    device const uint* block_offsets [[buffer(2)]],
    device const uint* super_offsets [[buffer(3)]],
    device uint* out_indices [[buffer(4)]],
    constant Params& c [[buffer(5)]],
    uint tid [[thread_position_in_grid]],
    uint tg_id [[threadgroup_position_in_grid]],
    uint sg_id [[simdgroup_index_in_threadgroup]],
    uint lane [[thread_index_in_simdgroup]],
    uint num_sg [[simdgroups_per_threadgroup]]
) {
    uint mask = bitmasks[tg_id * 8u + sg_id];
    threadgroup uint sg_sums[8];
    threadgroup uint sg_offs[8];
    threadgroup uint block_base;
    if (lane == 0u) {
        sg_sums[sg_id] = popcount(mask);
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);
    if (sg_id == 0u) {
        uint v = (lane < num_sg) ? sg_sums[lane] : 0u;
        uint off = simd_prefix_exclusive_sum(v);
        if (lane < num_sg) {
            sg_offs[lane] = off;
        }
        if (lane == 0u) {
            block_base = super_offsets[tg_id >> 8] + block_offsets[tg_id];
        }
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);
    bool keep = (tid < c.num_tris) && (((mask >> lane) & 1u) != 0u);
    if (keep) {
        uint lane_off = popcount(mask & ((1u << lane) - 1u));
        uint dst = block_base + sg_offs[sg_id] + lane_off;
        uint in_o = tid * 3u;
        uint out_o = dst * 3u;
        out_indices[out_o]      = indices[in_o];
        out_indices[out_o + 1u] = indices[in_o + 1u];
        out_indices[out_o + 2u] = indices[in_o + 2u];
    }
}
