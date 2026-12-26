// Ordered per-page cluster selection for the Dev main view.
// Dispatch lod_pick(ceil(n/128)), lod_scan(1), lod_copy(ceil(n/32)) in order.
// Host validates the complete page before publishing it, including disjoint
// source ranges, verified bounds, finite values and n <= 4 * 65535 clusters.
struct Cluster {
    bounds: vec4<f32>,
    own: vec4<f32>,
    parent: vec4<f32>,
    error: f32,
    parent_error: f32,
    first: u32, // source word offset
    count: u32, // low byte 1..128 triangles, kind at 8..9, aligned base at 10..31
}

struct Cut {
    side: array<vec4<f32>, 4>, // normalized, relative to origin
    eye: vec4<f32>,           // absolute world position and focal scale / tolerance
    origin: vec4<f32>,        // floating origin and positive near distance
    extra: vec4<f32>,         // x: visibility limit, y: inverse horizon distance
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

// Prefix fields cannot carry into one another. A 128-cluster block has
// <= 49152 indices in the low 16 bits, <= 128 active clusters in bits 16..23,
// and <= 128 invalid records in bits 24..31.
const LOW: u32 = 0xffffu;
const LIVE: u32 = 0x10000u;
const BAD: u32 = 0x1000000u;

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
    var packet = 0u;
    if (i < n) {
        let q = clusters[i];
        let limit = arrayLength(&src);
        let count = q.count & 255u;
        let kind = (q.count >> 8u) & 3u;
        let words = select(select(count*3u,(3u*count+1u)/2u,kind==1u),2u*count,kind==2u);
        if (kind == 3u || (kind==0u && q.count!=count) || count==0u || count>128u || q.first>limit || words>limit-q.first) {
            packet = BAD;
        } else if (visible(q.bounds)) {
            if (accepts(q.own, q.error) && !accepts(q.parent, q.parent_error)) {
                packet = LIVE | (3u * count);
            }
        }
    }
    let end = inclusive(lane, packet);
    if ((packet & LIVE) != 0u) {
        // Compact the live teams within this block, in source order. The
        // first word's high byte is filled by lod_scan, after all writes.
        let before = end - packet;
        let slot = (before >> 16u) & 255u;
        offsets[i - lane + slot] = (lane << 16u) | (before & LOW);
    }
    if (lane == 127u) { blocks[i / 128u] = end; }
}

// Each lane owns a contiguous range of blocks. Only its owner reads and
// writes the block totals and first compact word, including on empty frames.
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
        if (k >= BAD) { atomicStore(&invalid, 1u); }
        local += k & LOW;
    }
    // Host dispatch limit bounds the page total to 262140 * 384 indices.
    let end = inclusive(lane, local);
    var base = end - local;
    for (var b = lo; b < hi; b++) {
        let k = blocks[b];
        let active_count = (k >> 16u) & 255u;
        let head = b * 128u;
        if (active_count == 0u) {
            offsets[head] = 0u;
        } else {
            offsets[head] = offsets[head] | (active_count << 24u);
        }
        blocks[b] = base;
        base += k & LOW;
    }
    if (lane == 127u) {
        // A legal empty page has one instance. A bad page has zero instances
        // and zero indices, so B1's geometry trace can flag a fault explicitly.
        let valid = atomicLoad(&invalid) == 0u && end <= arrayLength(&dst);
        let total = select(0u, end, valid);
        blocks[count] = total;
        offsets[n] = total;
        draw = Draw(total, select(0u, 1u, valid), 0u, 0, 0u);
    }
}

@compute @workgroup_size(128)
fn lod_copy(@builtin(workgroup_id) group: vec3<u32>,
            @builtin(local_invocation_index) lane: u32) {
    // Four 32-lane teams per workgroup, up to four workgroups per block.
    // A partial tail has exactly 4, 8, 12 or 16 teams. Each live slot maps
    // to one team irrespective of execution order or the culling pattern.
    let block = group.x / 4u;
    let head = block * 128u;
    let n = arrayLength(&clusters);
    if (head >= n || draw.index_count == 0u) { return; }
    let active_count = offsets[head] >> 24u;
    let team = (group.x % 4u) * 4u + lane / 32u;
    if (team >= active_count) { return; }
    let teams = 4u * ((min(128u, n - head) + 31u) / 32u);
    let block_base = blocks[block];
    for (var slot = team; slot < active_count; slot += teams) {
        let word = offsets[head + slot];
        let i = head + ((word >> 16u) & 127u);
        let base = block_base + (word & LOW);
        unpack_cluster(i, base, lane%32u);
    }
}

// One 32-lane team, one cluster. Writing tightly interleaved complete
// triangles or pairs preserves the exact original index order.
fn unpack_cluster(i:u32, base:u32, lane:u32) {
    let first=clusters[i].first;
    let packet=clusters[i].count;
    let count=packet & 255u;
    let kind=(packet >> 8u) & 3u;
    let origin=(packet >> 8u) & 0xfffffcu;
    if (kind == 1u) {
        let n=count*3u;
        for (var j=lane; j<(n+1u)/2u; j+=32u) {
            let pair=src[first+j];
            dst[base+2u*j]=origin+(pair & 65535u);
            if (2u*j+1u<n) { dst[base+2u*j+1u]=origin+(pair >> 16u); }
        }
    } else if (kind == 2u) {
        for (var j=lane; j<count; j+=32u) {
            let a=src[first+2u*j];
            let b=src[first+2u*j+1u];
            dst[base+3u*j]=origin+(a & 0x1fffffu);
            dst[base+3u*j+1u]=origin+((a >> 21u) | ((b & 1023u) << 11u));
            dst[base+3u*j+2u]=origin+(b >> 10u);
        }
    } else {
        for (var j=lane; j<count*3u; j+=32u) {
            dst[base+j]=src[first+j];
        }
    }
}
