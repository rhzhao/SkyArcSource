// Ordered per-page cluster selection for the Dev main view.
// Dispatch lod_pick(ceil(n/128)), lod_scan(1), lod_copy(ceil(n/4)) in order.
// Host validates the complete page before publishing it, including disjoint
// source ranges, verified bounds, finite values and n <= 4 * 65535 clusters.
struct Cluster {
    bounds: vec4<f32>,
    own: vec4<f32>,
    parent: vec4<f32>,
    error: f32,
    parent_error: f32,
    first: u32, // triangles
    count: u32, // 1..128 triangles
}

struct Cut {
    side: array<vec4<f32>, 4>, // normalized, relative to origin
    eye: vec4<f32>,           // absolute world position and focal scale / tolerance
    origin: vec4<f32>,        // floating origin and positive near distance
    extra: vec4<f32>,         // x = visibility limit in metres, 1e30 for none
}

struct Draw {
    index_count: u32,
    instance_count: u32,
    first_index: u32,
    base_vertex: i32,
    first_instance: u32,
}

@group(0) @binding(0) var<storage, read> clusters: array<Cluster>;
@group(0) @binding(1) var<uniform> cut: Cut;
@group(0) @binding(2) var<storage, read_write> offsets: array<u32>;
@group(0) @binding(3) var<storage, read_write> blocks: array<u32>;
@group(0) @binding(4) var<storage, read> src: array<u32>;
@group(0) @binding(5) var<storage, read_write> dst: array<u32>;
@group(0) @binding(6) var<storage, read_write> draw: Draw;

const SKIP: u32 = 0xffffffffu;
const MAX_BLOCK: u32 = 128u * 128u * 3u;

// One shared predicate for the same group as seen by either side of the cut.
// The CPU maps root error and zero tolerance to finite 1e30 sentinels.
fn accepts(s: vec4<f32>, e: f32) -> bool {
    if (e == 0.0) { return true; }
    if (e >= 1e29 || cut.eye.w > 1e29) { return false; }
    let away = max(length(s.xyz - cut.eye.xyz) - s.w, cut.origin.w);
    let lam = cut.extra.y;
    var eff = away;
    if (lam > 0.0) {
        eff = away / (1.0 + away * lam);
    }
    return e * cut.eye.w <= eff;
}

fn visible(s: vec4<f32>) -> bool {
    let p = s.xyz - cut.origin.xyz;
    for (var j = 0u; j < 4u; j++) {
        let plane = cut.side[j];
        if (dot(plane.xyz, p) + plane.w < -s.w) { return false; }
    }
    if (cut.extra.x <= 1e18) {
        let d = s.xyz - cut.eye.xyz;
        let far = cut.extra.x + s.w;
        if (dot(d, d) > far * far) { return false; }
    }
    return true;
}

// Seven inclusive prefix steps. Each step reads only the previous bank.
// All 128 lanes participate, including padding at the end of a page.
var<workgroup> sums: array<u32, 256>;
fn inclusive(lane: u32, value: u32) -> u32 {
    var total = value;
    var bank = 0u;
    sums[lane] = total;
    for (var step = 1u; step < 128u; step *= 2u) {
        workgroupBarrier();
        if (lane >= step) { total += sums[bank + lane - step]; }
        bank = 128u - bank;
        sums[bank + lane] = total;
    }
    return total;
}

@compute @workgroup_size(128)
fn lod_pick(@builtin(global_invocation_id) gid: vec3<u32>,
            @builtin(local_invocation_index) lane: u32) {
    let i = gid.x;
    let n = arrayLength(&clusters);
    var wanted = 0u;
    if (i < n) {
        let q = clusters[i];
        let triangles = arrayLength(&src) / 3u;
        if (q.count == 0u || q.count > 128u || q.first > triangles || q.count > triangles - q.first) {
            // An invalid range poisons this whole block, even if off screen.
            // Each block stays <= 128 * (MAX_BLOCK + 1), safely below 2^32.
            wanted = MAX_BLOCK + 1u;
        } else if (visible(q.bounds) && accepts(q.own, q.error) && !accepts(q.parent, q.parent_error)) {
            wanted = 3u * q.count;
        }
    }
    let end = inclusive(lane, wanted);
    if (i < n) { offsets[i] = select(SKIP, end - wanted, wanted > 0u); }
    if (lane == 127u) { blocks[i / 128u] = end; }
}

// A lane owns a consecutive range of blocks. Only that lane reads and writes
// its range, so the in-place scan never depends on inter-workgroup ordering.
var<workgroup> invalid: atomic<u32>;
@compute @workgroup_size(128)
fn lod_scan(@builtin(local_invocation_index) lane: u32) {
    let n = arrayLength(&clusters);
    let count = (n + 127u) / 128u;
    let width = (count + 127u) / 128u;
    let lo = lane * width;
    let hi = min(lo + width, count);
    if (lane == 0u) { atomicStore(&invalid, 0u); }
    workgroupBarrier();
    var local = 0u;
    for (var b = lo; b < hi; b++) {
        let k = blocks[b];
        if (k > MAX_BLOCK) { atomicStore(&invalid, 1u); }
        else { local += k; }
    }
    // Host dispatch limit bounds the page total to 262140 * 384 indices.
    let end = inclusive(lane, local);
    var base = end - local;
    for (var b = lo; b < hi; b++) {
        let k = blocks[b];
        blocks[b] = base;
        base += min(k, MAX_BLOCK);
    }
    if (lane == 127u) {
        // Rewrite every field even on an empty frame. Never draw a truncated
        // page or an unwritten index after a source or allocation error.
        let valid = atomicLoad(&invalid) == 0u && end <= arrayLength(&dst);
        let total = select(0u, end, valid);
        blocks[count] = total;
        offsets[n] = total;
        draw = Draw(total, select(0u, 1u, valid), 0u, 0, 0u);
    }
}

@compute @workgroup_size(128)
fn lod_copy(@builtin(global_invocation_id) gid: vec3<u32>) {
    // One contiguous 32-lane team per cluster. Stable destination ranges
    // preserve build order regardless of workgroup completion order.
    let i = gid.x / 32u;
    if (i >= arrayLength(&clusters) || draw.index_count == 0u) { return; }
    let local = offsets[i];
    if (local == SKIP) { return; }
    let base = blocks[i / 128u] + local;
    let first = clusters[i].first * 3u;
    let count = clusters[i].count * 3u;
    for (var j = gid.x % 32u; j < count; j += 32u) {
        dst[base + j] = src[first + j];
    }
}
