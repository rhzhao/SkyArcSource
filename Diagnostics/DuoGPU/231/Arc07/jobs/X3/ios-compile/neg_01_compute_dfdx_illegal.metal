// ============================================================================
// X3 Negative Control 01: Hardware dfdx/dfdy/fwidth inside Compute Kernel
// Expected Result: COMPILE FAILURE on iOS 17.0 & current SDK (Metal 27C47).
// Proves compute-based X3 CANNOT invoke hardware 2x2 quad implicit derivatives.
// ============================================================================
#include <metal_stdlib>
using namespace metal;

kernel void neg_01_compute_dfdx_illegal(
    device const float3* local_in  [[buffer(0)]],
    device float*        fp_out    [[buffer(1)]],
    uint                 tid       [[thread_position_in_grid]]
) {
    float3 p = local_in[tid];
    float3 dx = metal::dfdx(p);
    float3 dy = metal::dfdy(p);
    float3 fw = metal::fwidth(p);
    fp_out[tid] = max(0.01f, length(abs(dx) + abs(dy) + fw));
}
