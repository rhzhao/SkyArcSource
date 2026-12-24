// ============================================================================
// X3 Negative Control 03c: Write to `access::read` Texture in Compute Kernel
// Expected Result: COMPILE FAILURE on iOS 17.0 & iOS 27.3 (Metal 27C47).
// Proves compile-time enforcement of read-only resource protection on inputs.
// ============================================================================
#include <metal_stdlib>
using namespace metal;

kernel void neg_03c_readonly_texture_write(
    texture2d<float, access::read> ro_tex [[texture(0)]],
    uint2 gid                             [[thread_position_in_grid]]
) {
    ro_tex.write(float4(1.0f, 0.0f, 1.0f, 1.0f), gid);
}
