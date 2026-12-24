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
// What a frame may ask for has no limit, the index buffer has one. When it
// does not fit, the tolerance of this view grows by the smallest of these
// steps that does, within the same frame.
constant uint STEPS = 48;
struct Fit {
    float gain;                 // pixels per metre at 1 m / tolerance, as used
    uint wanted;                // indices at the tolerance that was asked for
    uint again[3], picks[3], one[3], wants[3]; // second round, no thread groups if it fits
    atomic_int step[STEPS];     // indices that each step adds to the one before
};
static float relaxed(uint k, float gain) {
    // Tolerance zero, the source itself, has no next step. Begin far below
    // a pixel of any view: one pixel is a gain of 500 to 3000.
    gain = min(gain, 2e4);
    for (uint i = 0; i < k; i++) { gain /= 1.05; }
    return gain;
}

static float away(float4 s, constant Cut& c) {
    float3 d = s.xyz - c.eye.xyz;
    return max(sqrt(d.x * d.x + d.y * d.y + d.z * d.z) - s.w, c.origin.w);
}
static bool fine(float error, float away, float gain) {
    return error == 0. || error * gain / away <= 1.; // 0 times an infinite gain
}
static bool inside(float4 s, constant Cut& c) {
    float3 p = s.xyz - c.origin.xyz;
    bool in = true;
    for (uint k = 0; k < 4 && in; k++) { in = dot(c.side[k].xyz, p) + c.side[k].w >= -s.w; }
    return in;
}
kernel void lod_begin(constant Cut& c [[buffer(1)]], device Fit& fit [[buffer(10)]]) { fit.gain = c.eye.w; }
// 0. How far each group has changed towards its replacement. Slot 0 is for
// triangles that never change.
kernel void lod_morph(device const Group* group [[buffer(8)]], constant Cut& c [[buffer(1)]],
                      device float* amount [[buffer(9)]], device const Fit& fit [[buffer(10)]],
                      uint i [[thread_position_in_grid]]) {
    device const Group& g = group[i];
    float x = away(g.sphere, c) / (g.error * fit.gain);
    amount[i] = i == 0 || g.start >= 1. ? 0. : clamp((x - g.start) / (1. - g.start), 0., 1.);
}
// 1. Indices wanted by each cluster.
kernel void lod_pick(device const Cluster* k [[buffer(0)]], constant Cut& c [[buffer(1)]],
                     device uint* offset [[buffer(2)]], device const Fit& fit [[buffer(10)]],
                     uint i [[thread_position_in_grid]]) {
    if (i >= c.clusters) { return; }    // indirect dispatches are rounded up
    device const Cluster& q = k[i];
    bool take = fine(q.error, away(q.own, c), fit.gain) && !fine(q.parentError, away(q.parent, c), fit.gain) && inside(q.bounds, c);
    offset[i] = take ? q.count * 3 : 0;
}
// 2. to 4. Exclusive prefix sum. Keeps the build order, so that equal depths
// resolve the same way in every frame.
kernel void lod_sum(constant Cut& c [[buffer(1)]], device const uint* offset [[buffer(2)]],
                    device uint* block [[buffer(3)]], uint b [[thread_position_in_grid]]) {
    if (b >= c.blocks) { return; }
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
// After the first round: is there room? If not, ask for another one.
kernel void lod_check(constant Cut& c [[buffer(1)]], device const uint* block [[buffer(3)]],
                      device Fit& fit [[buffer(10)]]) {
    fit.wanted = block[c.blocks];
    bool full = fit.wanted > c.capacity;
    uint n[4] = {(c.blocks + 31) / 32, (c.clusters + 31) / 32, 1, (c.clusters + 1023) / 1024};
    for (uint i = 0; i < 3; i++) {
        fit.again[i] = i || full ? (i ? 1 : n[0]) : 0;
        fit.picks[i] = i || full ? (i ? 1 : n[1]) : 0;
        fit.one[i] = i || full ? 1 : 0;
        fit.wants[i] = i || full ? (i ? 1 : n[3]) : 0;
    }
    for (uint i = 0; i < STEPS && full; i++) { atomic_store_explicit(&fit.step[i], 0, memory_order_relaxed); }
}
// Only without room: what every step would draw, by the same comparison.
// Coarser steps only ever accept more, so a cluster is drawn from the first
// step that accepts it until the first that accepts its parent.
constant uint PIECE = 32;
static uint first(float error, float away, thread const float* gain) {
    uint lo = 0, hi = STEPS;
    while (lo < hi) { uint m = (lo + hi) / 2; if (fine(error, away, gain[m])) { hi = m; } else { lo = m + 1; } }
    return lo;
}
kernel void lod_want(device const Cluster* k [[buffer(0)]], constant Cut& c [[buffer(1)]],
                     device Fit& fit [[buffer(10)]], uint b [[thread_position_in_grid]]) {
    if (b * PIECE >= c.clusters) { return; }
    float gain[STEPS];
    int more[STEPS + 1];
    for (uint s = 0; s < STEPS; s++) { gain[s] = relaxed(1, s ? gain[s - 1] : c.eye.w); }
    for (uint s = 0; s <= STEPS; s++) { more[s] = 0; }
    for (uint i = b * PIECE; i < min((b + 1) * PIECE, c.clusters); i++) {
        device const Cluster& q = k[i];
        if (q.count == 0 || !inside(q.bounds, c)) { continue; }
        uint from = first(q.error, away(q.own, c), gain), to = first(q.parentError, away(q.parent, c), gain);
        if (from < to) { more[from] += int(q.count * 3); more[to] -= int(q.count * 3); }
    }
    for (uint s = 0; s < STEPS; s++) {
        if (more[s]) { atomic_fetch_add_explicit(&fit.step[s], more[s], memory_order_relaxed); }
    }
}
kernel void lod_choose(constant Cut& c [[buffer(1)]], device Fit& fit [[buffer(10)]]) {
    uint s = 0;
    int n = atomic_load_explicit(&fit.step[0], memory_order_relaxed);
    while (s + 1 < STEPS && uint(n) > c.capacity) { s++; n += atomic_load_explicit(&fit.step[s], memory_order_relaxed); }
    fit.gain = relaxed(s + 1, c.eye.w);
}
kernel void lod_place(constant Cut& c [[buffer(1)]], device uint* offset [[buffer(2)]],
                      device const uint* block [[buffer(3)]], uint b [[thread_position_in_grid]]) {
    uint n = block[b];
    for (uint i = b * BLOCK; i < min((b + 1) * BLOCK, c.clusters); i++) { uint k = offset[i]; offset[i] = n; n += k; }
    if (b + 1 == c.blocks) { offset[c.clusters] = n; }
}
// 5. Copy the chosen indices. If even the last step had no room, everything
// after the limit is dropped and block[blocks] tells. The draws below stop at
// the same cluster, so unwritten indices are never used.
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
static_assert(__builtin_offsetof(Fit, again) == 8 && __builtin_offsetof(Fit, picks) == 20 && __builtin_offsetof(Fit, one) == 32 && __builtin_offsetof(Fit, wants) == 44 && __builtin_offsetof(Fit, step) == 56 && sizeof(Fit) == 248, "layout");
