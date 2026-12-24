// V-B proposal ONLY. The executed indirect buffer is immutable and bound
// read-only. Never compact or scatter counts into another geometry slot.
#include <metal_stdlib>
using namespace metal;
struct V3Row { uint4 stamp; uint4 meta; float4 z; };
struct V3Args { uint count, instances, first; int baseVertex; uint baseInstance; };
struct V3Batch { uint4 stamp; uint4 limits; };
static_assert(sizeof(V3Args) == 20, "indexed indirect ABI");
static_assert(sizeof(V3Row) == 48, "V2 row ABI");
kernel void v3_propose(device const V3Args *original [[buffer(0)]],
                       device V3Args *proposal [[buffer(1)]],
                       device const V3Row *rows [[buffer(2)]],
                       constant V3Batch &batch [[buffer(3)]],
                       uint i [[thread_position_in_grid]]) {
    if (i >= batch.limits.x) return;
    V3Row r = rows[i];
    float nearZ = r.z.x, farZ = r.z.y, bias = r.z.z;
    // limits.yz is the half-open span of protected u16 slots. The table
    // is never submitted. Even a damaged Hi-Z row cannot zero this span.
    bool eligible = batch.limits.y <= batch.limits.z && batch.limits.z <= batch.limits.x
                 && (i < batch.limits.y || i >= batch.limits.z);
    bool hidden = eligible && all(r.stamp == batch.stamp) && all(batch.stamp != 0u)
               && r.meta.x == i && r.meta.y == 1u && r.meta.z == 1u
               && r.meta.w >= 1u && r.meta.w <= 13u
               && nearZ > 0.f && nearZ < 1.f && farZ <= 1.f
               && bias == max(farZ*(1.f/32768.f),1.e-9f) && farZ > nearZ+bias && r.z.w == 0.f;
    proposal[i].count = hidden ? 0u : original[i].count;
}
