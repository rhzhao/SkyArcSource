// ============================================================================
// X3 Negative Control 02: simd_shuffle_xor Gradient Proxy on Compacted Queue
// Expected Result: SILENT COMPILE SUCCESS (0 errors, 0 warnings), proving the
// compiler CANNOT catch semantic cross-pixel gradient corruption after grouping.
// On X1 Nora 325 crop, cross-lane differencing corrupts 9,469/9,781 pixels!
// ============================================================================
#include <metal_stdlib>
#include <simd/simd.h>
using namespace metal;

kernel void neg_02_compacted_simd_shuffle_grad(
    device const float3* compacted_local [[buffer(0)]],
    device float3*       normal_out      [[buffer(1)]],
    device float*        fp_out          [[buffer(2)]],
    uint                 tid             [[thread_position_in_grid]],
    uint                 lane            [[thread_index_in_simdgroup]]
) {
    float3 p = compacted_local[tid];
    // Semantic bug: adjacent compacted lanes come from unrelated screen pixels!
    float3 px = metal::simd_shuffle_xor(p, 1u);
    float3 py = metal::simd_shuffle_xor(p, 2u);
    float3 dx = (px - p) * ((lane & 1u) ? -1.0f : 1.0f);
    float3 dy = (py - p) * ((lane & 2u) ? -1.0f : 1.0f);
    float3 n  = cross(dy, dx);
    normal_out[tid] = n * rsqrt(max(1e-18f, dot(n, n)));
    fp_out[tid] = max(0.01f, length(abs(dx) + abs(dy)));
}
