// ============================================================================
// X3 Negative Control 03a: Illegal Direct Atomic Load on `device const` Header
// Expected Result: COMPILE FAILURE (const-qualified atomic_uint mismatch).
// Proves why v2 removes the const-drop C-style cast from v1 prototype.
// ============================================================================
#include <metal_stdlib>
using namespace metal;

struct BadHeader {
    atomic_uint bucket_counts[6];
};

kernel void neg_03a_illegal_const_atomic(
    device const BadHeader* hdr [[buffer(0)]],
    device uint*            out [[buffer(1)]],
    uint                    tid [[thread_position_in_grid]]
) {
    if (tid == 0u) {
        out[0] = atomic_load_explicit(&hdr->bucket_counts[0], memory_order_relaxed);
    }
}
