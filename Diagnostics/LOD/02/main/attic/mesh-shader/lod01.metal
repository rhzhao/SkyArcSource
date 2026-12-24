// LOD-01: choose clusters on the GPU. Laboratory copy only.
// Built without fast math: a child and its parent evaluate the same sphere
// and must reach the same verdict, or a cut could overlap or leave a gap.
#include <metal_stdlib>
using namespace metal;

struct Cluster {
    float4 bounds, own, parent;
    float error, parentError;
    uint first, count;          // triangles in the index buffer
};
struct Cut {
    float4 side[4];             // view planes relative to `origin`
    float4 eye;                 // absolute position, w = pixels per metre at 1 m / tolerance
    float4 origin;              // w = near distance
    uint clusters, blocks, buckets, capacity;
};
struct Group { float4 sphere; float error, start; uint2 pad; };
struct Draw { uint count, instances, start; int base; uint firstInstance; };
constant uint BLOCK = 512;

static float seen(float4 s, float error, constant Cut& c) {
    if (error == 0.) { return 0.; }     // 0 times an infinite gain
    float3 d = s.xyz - c.eye.xyz;
    float l = sqrt(d.x * d.x + d.y * d.y + d.z * d.z) - s.w;
    return error * c.eye.w / max(l, c.origin.w);
}
// 0. How far each group has changed towards its replacement. Slot 0 is for
// triangles that never change.
kernel void lod_morph(device const Group* group [[buffer(8)]], constant Cut& c [[buffer(1)]],
                      device float* amount [[buffer(9)]], uint i [[thread_position_in_grid]]) {
    device const Group& g = group[i];
    float3 d = g.sphere.xyz - c.eye.xyz;
    float l = sqrt(d.x * d.x + d.y * d.y + d.z * d.z) - g.sphere.w;
    float x = max(l, c.origin.w) / (g.error * c.eye.w);
    amount[i] = i == 0 ? 0. : clamp((x - g.start) / (1. - g.start), 0., 1.);
}
// 1. Indices wanted by each cluster.
kernel void lod_pick(device const Cluster* k [[buffer(0)]], constant Cut& c [[buffer(1)]],
                     device uint* offset [[buffer(2)]], uint i [[thread_position_in_grid]]) {
    device const Cluster& q = k[i];
    bool take = seen(q.own, q.error, c) <= 1. && !(seen(q.parent, q.parentError, c) <= 1.);
    float3 p = q.bounds.xyz - c.origin.xyz;
    for (uint s = 0; s < 4 && take; s++) { take = dot(c.side[s].xyz, p) + c.side[s].w >= -q.bounds.w; }
    offset[i] = take ? q.count * 3 : 0;
}
// 2. to 4. Exclusive prefix sum. Keeps the build order, so that equal depths
// resolve the same way in every frame.
kernel void lod_sum(constant Cut& c [[buffer(1)]], device const uint* offset [[buffer(2)]],
                    device uint* block [[buffer(3)]], uint b [[thread_position_in_grid]]) {
    uint n = 0;
    for (uint i = b * BLOCK; i < min((b + 1) * BLOCK, c.clusters); i++) { n += offset[i]; }
    block[b] = n;
}
kernel void lod_scan(constant Cut& c [[buffer(1)]], device uint* block [[buffer(3)]],
                     uint one [[thread_position_in_grid]]) {
    uint n = 0;
    for (uint b = 0; b < c.blocks; b++) { uint k = block[b]; block[b] = n; n += k; }
    block[c.blocks] = n;
}
kernel void lod_place(constant Cut& c [[buffer(1)]], device uint* offset [[buffer(2)]],
                      device const uint* block [[buffer(3)]], uint b [[thread_position_in_grid]]) {
    uint n = block[b];
    for (uint i = b * BLOCK; i < min((b + 1) * BLOCK, c.clusters); i++) { uint k = offset[i]; offset[i] = n; n += k; }
    if (b + 1 == c.blocks) { offset[c.clusters] = n; }
}
// 5. Copy the chosen indices. An overfull buffer drops everything after the
// limit and reports it through block[blocks]. The draws below stop at the
// same cluster, so unwritten indices are never used.
kernel void lod_copy(device const Cluster* k [[buffer(0)]], constant Cut& c [[buffer(1)]],
                     device const uint* offset [[buffer(2)]], device const uint* source [[buffer(4)]],
                     device uint* out [[buffer(5)]], uint i [[thread_position_in_grid]]) {
    uint a = offset[i], n = offset[i + 1] - a;
    if (n == 0 || a + n > c.capacity) { return; }
    device const uint* s = source + k[i].first * 3;
    for (uint j = 0; j < n; j++) { out[a + j] = s[j]; }
}
// 6. One draw per page and clip state.
kernel void lod_draws(constant Cut& c [[buffer(1)]], device const uint* offset [[buffer(2)]],
                      device const uint* bucket [[buffer(6)]], device Draw* draw [[buffer(7)]],
                      uint b [[thread_position_in_grid]]) {
    // Largest cluster boundary inside the buffer. Offsets never decrease.
    uint lo = bucket[b], hi = bucket[b + 1], first = lo;
    if (offset[hi] > c.capacity) {
        while (lo < hi) { uint m = (lo + hi + 1) / 2; if (offset[m] <= c.capacity) { lo = m; } else { hi = m - 1; } }
    }
    uint a = offset[first], e = offset[hi];
    draw[b] = a < e && e <= c.capacity ? Draw{e - a, 1, a, 0, 0} : Draw{0, 1, 0, 0, 0};
}

// The same three steps for mesh shaders. A cluster is one or more small
// meshes that share vertices. The list holds their numbers, not indices.
kernel void lod_pick_lets(device const Cluster* k [[buffer(0)]], constant Cut& c [[buffer(1)]],
                          device uint* offset [[buffer(2)]], device const uint2* lets [[buffer(10)]],
                          uint i [[thread_position_in_grid]]) {
    device const Cluster& q = k[i];
    bool take = seen(q.own, q.error, c) <= 1. && !(seen(q.parent, q.parentError, c) <= 1.);
    float3 p = q.bounds.xyz - c.origin.xyz;
    for (uint s = 0; s < 4 && take; s++) { take = dot(c.side[s].xyz, p) + c.side[s].w >= -q.bounds.w; }
    offset[i] = take ? lets[i].y : 0;
}
kernel void lod_list(device const uint2* lets [[buffer(10)]], device const uint* offset [[buffer(2)]],
                     constant Cut& c [[buffer(1)]], device uint* out [[buffer(5)]], uint i [[thread_position_in_grid]]) {
    uint a = offset[i], n = offset[i + 1] - a;
    if (n == 0 || a + n > c.capacity) { return; }
    for (uint j = 0; j < n; j++) { out[a + j] = lets[i].x + j; }
}
struct Grid { uint x, y, z, first, unused; };
kernel void lod_grids(constant Cut& c [[buffer(1)]], device const uint* offset [[buffer(2)]],
                      device const uint* bucket [[buffer(6)]], device Grid* grid [[buffer(7)]],
                      uint b [[thread_position_in_grid]]) {
    uint a = offset[bucket[b]], e = offset[bucket[b + 1]];
    grid[b] = Grid{e - a, 1, 1, a, 0};
}
