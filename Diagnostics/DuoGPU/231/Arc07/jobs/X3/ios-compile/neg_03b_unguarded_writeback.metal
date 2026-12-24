// ============================================================================
// X3 Negative Control 03b: Unguarded / Unmasked Writeback + Missing Readback Gate
// Expected Result: COMPILE SUCCESS (0 errors), proving Metal does NOT enforce
// scene_gen, overflow, or excluded-bucket masks — runtime readback checks MUST.
// ============================================================================
#include <metal_stdlib>
using namespace metal;

struct UnsafeItem {
    uint packed_xy;
    uint bucket;
};

kernel void neg_03b_unguarded_writeback(
    texture2d<float, access::write> color_out [[texture(0)]],
    device const UnsafeItem*        items     [[buffer(0)]],
    device atomic_uint*             audit_cnt [[buffer(1)]],
    uint                            tid       [[thread_position_in_grid]]
) {
    // Deliberately omits: X3_ENABLED, fallback_to_f, bucket < 5, bounds check
    UnsafeItem it = items[tid];
    uint2 px = uint2(it.packed_xy & 0xFFFFu, it.packed_xy >> 16u);
    color_out.write(float4(1.0f, 0.0f, 1.0f, 1.0f), px);
    atomic_fetch_add_explicit(audit_cnt, 1u, memory_order_relaxed);
}
