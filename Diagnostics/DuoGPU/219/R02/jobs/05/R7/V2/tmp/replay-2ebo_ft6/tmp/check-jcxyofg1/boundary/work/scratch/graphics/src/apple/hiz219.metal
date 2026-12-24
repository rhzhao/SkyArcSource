// Untimed VO only. No main attachments, draw arguments or history are bound.
#include <metal_stdlib>
using namespace metal;

struct VHStep { uint4 src; uint4 dst; }; // width, height, base, control pair
struct VHQuery { uint4 rect; uint4 address; };
struct VHRow { uint4 stamp; uint4 meta; float4 z; };
struct VHFrame { uint4 stamp; uint4 limits; }; // count, words, last control, last shift

static_assert(sizeof(VHStep) == 32 && sizeof(VHQuery) == 32, "V2 input ABI");
static_assert(sizeof(VHFrame) == 32 && sizeof(VHRow) == 48, "V2 frame ABI");

inline float vh_valid(float z) {
    return isfinite(z) && z > 0.0f && z <= 1.0f ? z : 0.0f;
}
inline float vh_min(float a, float b, float c, float d) {
    return min(min(vh_valid(a), vh_valid(b)), min(vh_valid(c), vh_valid(d)));
}

// Each level has its own tracked encoder. Only the previous, disjoint
// region is read. Ignore nonexistent samples only. Clear or invalid *real* samples veto.
kernel void vh_reduce(depth2d<float, access::read> z [[texture(0)]],
                      device float* levels [[buffer(0)]],
                      constant VHStep& step [[buffer(1)]],
                      uint2 gid [[thread_position_in_grid]]) {
    uint4 from = step.src, to = step.dst;
    if (any(gid >= to.xy)) return;
    uint2 p = gid * 2u;
    float m = 0.0f;
    if (all(p + 1u < from.xy)) {
        if (to.z == 0u) {
            m = vh_min(z.read(p), z.read(p + uint2(1,0)),
                       z.read(p + uint2(0,1)), z.read(p + uint2(1,1)));
        } else {
            uint i = from.z + from.x*p.y + p.x;
            m = vh_min(levels[i], levels[i+1], levels[i+from.x], levels[i+from.x+1]);
        }
    }
    else {
        // Bounds are positive and p is inside ceil-divided extents.
        // Repeating the final element is equivalent to min(valid children).
        uint2 q = min(p + 1u, from.xy - 1u);
        if (to.z == 0u) {
            m = vh_min(z.read(p), z.read(uint2(q.x,p.y)),
                       z.read(uint2(p.x,q.y)), z.read(q));
        } else {
            uint i = from.z + from.x*p.y, j = from.z + from.x*q.y;
            m = vh_min(levels[i+p.x], levels[i+q.x], levels[j+p.x], levels[j+q.x]);
        }
    }
    levels[to.z + gid.y*to.x + gid.x] = m;
    // Carry a covered sample and a one-sample hole through every encoder.
    if (all(gid == uint2(0))) {
        float good = 0.75f, bad = 0.0f;
        if (to.z != 0u) { good = levels[from.w]; bad = levels[from.w+1]; }
        // Do not let vh_valid(-1) turn an unwritten bad lane into a pass.
        bool previous = good == 0.75f && bad == 0.0f;
        levels[to.w]   = previous ? vh_min(1.0f, 0.875f, good, 1.0f) : -1.0f;
        levels[to.w+1] = previous ? vh_min(1.0f, 0.875f, bad, 1.0f) : -1.0f;
    }
}

inline float vh_bias(float z) { return max(z * (1.0f/32768.0f), 1.0e-9f); }
inline bool vh_behind(float target, float blocker) {
    return target > 0.0f && target < 1.0f && blocker > target + vh_bias(blocker);
}

kernel void vh_query(device const VHQuery* queries [[buffer(0)]],
                     device const float* levels [[buffer(1)]],
                     device VHRow* results [[buffer(2)]],
                     constant VHFrame& frame [[buffer(3)]],
                     device uint4* control [[buffer(4)]],
                     constant uint4* layers [[buffer(5)]],
                     uint slot [[thread_position_in_grid]]) {
    if (slot >= frame.limits.x) return;
    // No read on a malformed control address, including a bad shift.
    if (frame.limits.w == 0u || frame.limits.w > 13u || frame.limits.y == 0u
        || frame.limits.y > 8388608u
        || frame.limits.z != frame.limits.y + 2u*(frame.limits.w - 1u)
        || any(frame.stamp == uint4(0))) return;
    uint last = frame.limits.z;
    float good = levels[last], bad = levels[last+1];
    bool valid = good == 0.75f && bad == 0.0f && vh_behind(0.5f, good)
                 && !vh_behind(good, good) && !vh_behind(0.5f, bad);
    if (slot == 0u) control[0] = valid ? frame.stamp : uint4(0);
    VHQuery q = queries[slot];
    uint4 r = q.rect, a = q.address;
    VHRow row = {frame.stamp, uint4(slot,0u,0u,a.z), float4(0.0f)};
    if (valid && a.z == 0u) {
        row.meta.z = a.w;
    } else if (valid && a.z >= 1u && a.z <= frame.limits.w && a.z <= 13u) {
        uint4 layer = layers[a.z - 1u];
        if (!(a.x == layer.z && a.y == layer.x && all(layer.xy > 0u)
              && all(layer.xy <= 8192u) && layer.z < layer.w && layer.w <= frame.limits.y
              && layer.w - layer.z == layer.x*layer.y
              && all(r.xy <= r.zw) && all(r.zw - r.xy < 4u)
              && r.z < layer.x && r.w < layer.y)) {
            results[slot] = row; // reason zero invalidates the frame
            return;
        }
        float closest = as_type<float>(a.w);
        float m = 1.0f;
        for (uint y = r.y; y <= r.w; ++y) {
            for (uint x = r.x; x <= r.z; ++x) {
                m = min(m, vh_valid(levels[a.x + y*a.y + x]));
            }
        }
        bool hidden = vh_behind(closest, m);
        row.meta.y = hidden ? 1u : 0u;
        row.meta.z = hidden ? 1u : (m == 0.0f ? 5u : 6u);
        row.z = float4(closest,m,vh_bias(m),0.0f);
    }
    results[slot] = row;
}
