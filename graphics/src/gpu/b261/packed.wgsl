// Arc07 Dev. Dispatch lod_groups, lod_pick, lod_scan, lod_copy in this order.
// The host materializes three constant-specialized kernels from this source.
const COMPACT: bool = true;
const PACKED: bool = true;

struct Cluster {
    bounds: vec4<f32>,
    own: u32,
    parent: u32,
    first: u32,
    count: u32,
}

struct Receipt {
    first: u32, // word address in either format
    count: u32, // low byte triangle count, kind at 8..9, vertex origin at 10..31
    leaf: u32,  // index cursor before this cluster in the all-leaf cut
    own: u32,
    parent: u32,
}

struct Rule { x: f32, y: f32, z: f32, radius: f32, error: f32 }
struct Cut {
    side: array<vec4<f32>, 4>,
    eye: vec4<f32>,
    origin: vec4<f32>,
    extra: vec4<f32>,
}
struct Draw {
    index_count: u32,
    instance_count: u32,
    first_index: u32,
    base_vertex: i32,
    first_instance: u32,
}
struct Commands { args: Draw, status: u32, recovered: u32, rejected: u32, flags: u32, first: u32 }

@group(0) @binding(0) var<storage, read> clusters: array<Cluster>;
@group(0) @binding(1) var<uniform> cut: Cut;
@group(0) @binding(2) var<storage, read_write> offsets: array<u32>;
@group(0) @binding(3) var<storage, read_write> blocks: array<u32>;
@group(0) @binding(4) var<storage, read> src: array<u32>;
@group(0) @binding(5) var<storage, read_write> dst: array<u32>;
@group(0) @binding(6) var<storage, read_write> command: Commands;
@group(0) @binding(7) var<storage, read> receipts: array<Receipt>;
@group(0) @binding(8) var<storage, read> rules: array<Rule>;

const LOW: u32 = 0xffffu;
const LIVE: u32 = 0x10000u;
const SKIP: u32 = 0xffffffffu;
// Bits 0, 1 and 3 request a full verified leaf copy. Bit 2 forbids every
// source access because even the immutable recovery stream is unusable.
const CORRUPT: u32 = 1u;
const OVERFLOW: u32 = 2u;
const UNSAFE: u32 = 4u;
const INVERTED: u32 = 8u;
const HIDDEN_INVERSION: u32 = 16u;

// A short binding invalidates the entire cut. This predicate is constant
// across the dispatch. All lanes return together before the first barrier.
fn scratch_ready() -> bool {
    let n = arrayLength(&clusters);
    return arrayLength(&offsets) >= n + 1u + arrayLength(&rules)
        && arrayLength(&blocks) > (n + 127u) / 128u;
}

fn sound(s: vec4<f32>) -> bool {
    let b = bitcast<vec4<u32>>(s) & vec4<u32>(0x7fffffffu);
    return all(b <= vec4<u32>(bitcast<u32>(1e8f))) && s.w >= 0.0;
}

// Page 00 has a second, explicitly tagged form of the control tail.
// Records still describe ordinary leaves and one optional replacement per
// source tile. A queue write makes the two decisions visible together.
fn reach_shape(n: u32, count: u32) -> bool {
    let tail = n + 1u + count;
    return receipts[n].parent == (n + count + 31u) / 32u &&
           arrayLength(&offsets) == tail + receipts[n].parent;
}
fn reach_bit(n: u32, count: u32, id: u32) -> bool {
    return (offsets[n + 1u + count + id / 32u] & (1u << (id % 32u))) != 0u;
}
fn reach_visible(s: vec4<f32>) -> bool {
    // The original tile already owns the distance/fog cut. Only add a
    // conservative subcluster side-plane test. Never tighten that cut.
    let p = s.xyz - cut.origin.xyz;
    for (var j = 0u; j < 4u; j++) {
        let plane = cut.side[j];
        if (dot(plane.xyz, p) + plane.w < -s.w) { return false; }
    }
    return true;
}

// A shared group is evaluated exactly once at exactly one call site.
// Its consumers read this integer only in a subsequent dispatch.
@compute @workgroup_size(128)
fn lod_groups(@builtin(global_invocation_id) gid: vec3<u32>) {
    if (!scratch_ready()) { return; }
    let id = gid.x;
    if (id >= arrayLength(&rules)) { return; }
    let dst_id = arrayLength(&clusters) + 1u + id;
    if (id < 2u) {
        offsets[dst_id] = 1u - id; // leaf accepts, root rejects
        return;
    }
    let g = rules[id];
    let s = vec4<f32>(g.x, g.y, g.z, g.radius);
    if (!sound(s) || bitcast<u32>(g.error) > bitcast<u32>(1e8f) || g.error <= 0.0) {
        offsets[dst_id] = 2u;
        return;
    }
    let n = arrayLength(&clusters);
    if (arrayLength(&receipts) == n + 1u && receipts[n].own == 0x52453434u) {
        let r = arrayLength(&rules);
        if (!reach_shape(n, r)) {
            offsets[dst_id] = 2u;
            return;
        }
        offsets[dst_id] = select(0u, 1u, reach_bit(n, r, n + id));
        return;
    }
    // Packed mixed-page guard. Tail bits are never part of the scan region.
    let count = arrayLength(&rules);
    let tail = arrayLength(&clusters) + 1u + count;
    if (arrayLength(&offsets) > tail) {
        if (arrayLength(&offsets) != tail + (count + 31u) / 32u) {
            offsets[dst_id] = 2u;
            return;
        }
        if ((offsets[tail + id / 32u] & (1u << (id % 32u))) != 0u) {
            offsets[dst_id] = 0u;
            return;
        }
    }
    if (cut.eye.w > 1e29) {
        offsets[dst_id] = 0u;
        return;
    }
    let away = max(length(s.xyz - cut.eye.xyz) - s.w, cut.origin.w);
    let lam = cut.extra.y;
    var eff = away;
    if (lam > 0.0) {
        eff = away / (1.0 + away * lam);
    }
    offsets[dst_id] = select(0u, 1u, g.error * cut.eye.w <= eff);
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

// Validate the recovery program independently of the live records, including
// both endpoints of every range. The sentinel carries the exact source and
// leaf extents. These checks prohibit overlapping fallback writes even when
// the regular records are corrupt. No operation trusts an unchecked count.
fn safe(i: u32, n: u32, r: Receipt) -> bool {
    let count = r.count & 255u;
    if (count == 0u || count > 128u || r.own == 1u || r.parent == 0u ||
        r.own >= arrayLength(&rules) || r.parent >= arrayLength(&rules)) { return false; }
    let kind = (r.count >> 8u) & 3u;
    if (kind == 3u || ((!PACKED || kind == 0u) && r.count != count)) { return false; }
    let vertices = receipts[n].count;
    if (((r.count >> 8u) & 0xfffffcu) >= vertices) { return false; }
    let words = select(select(count*3u, (count*3u+1u)/2u, kind==1u), count*2u, kind==2u);
    let limit = arrayLength(&src);
    if (i == 0u && (r.first != 0u || r.leaf != 0u)) { return false; }
    if (r.first > limit || words > limit - r.first || r.leaf > n * 384u) { return false; }
    let next = receipts[i + 1u];
    return next.first == r.first + words &&
        next.leaf == r.leaf + select(0u, 3u * count, r.own == 0u);
}

var<workgroup> sums: array<u32, 256>;
var<workgroup> faults: atomic<u32>;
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
    if (!scratch_ready()) { return; }
    let i = gid.x;
    let n = arrayLength(&clusters);
    if (lane == 0u) { atomicStore(&faults, 0u); }
    workgroupBarrier();
    var packet = 0u;
    if (i < n && arrayLength(&receipts) == n + 1u) {
        let q = clusters[i];
        let r = receipts[i];
        if (!safe(i, n, r)) {
            atomicOr(&faults, UNSAFE);
        } else if (q.first != r.first || q.count != r.count || q.own != r.own ||
                   q.parent != r.parent || !sound(q.bounds)) {
            atomicOr(&faults, CORRUPT);
        } else {
            let own = offsets[n + 1u + q.own];
            let parent = offsets[n + 1u + q.parent];
            if (own > 1u || parent > 1u) {
                atomicOr(&faults, CORRUPT);
            } else if (own < parent) {
                // Nested spheres and monotone error imply parent <= own in
                // exact arithmetic. Never trust an inverted floating-point cut.
                atomicOr(&faults, select(HIDDEN_INVERSION, INVERTED, visible(q.bounds)));
            } else if (own > parent) {
                if (receipts[n].own == 0x52453434u) {
                    let count = arrayLength(&rules);
                    if (!reach_shape(n, count)) {
                        atomicOr(&faults, CORRUPT);
                    } else if (reach_bit(n, count, i) && reach_visible(q.bounds)) {
                        packet = LIVE | (3u * (q.count & 255u));
                    }
                } else if (visible(q.bounds)) {
                    packet = LIVE | (3u * (q.count & 255u));
                }
            }
        }
    }
    // 128 records * 384 indices fit in 16 bits, active count in 8 bits.
    // The first barrier of inclusive also publishes every fault bit.
    let end = inclusive(lane, packet);
    if (COMPACT) {
        if (packet != 0u) {
            let before = end - packet;
            let slot = (before >> 16u) & 255u;
            offsets[i - lane + slot] = (lane << 16u) | (before & LOW);
        }
    } else if (i < n) {
        offsets[i] = select(SKIP, (end - packet) & LOW, packet != 0u);
    }
    if (lane == 127u) { blocks[i / 128u] = end | (atomicLoad(&faults) << 24u); }
}

@compute @workgroup_size(128)
fn lod_scan(@builtin(local_invocation_index) lane: u32) {
    if (!scratch_ready()) {
        if (lane == 127u) {
            let total = 0u;
            let valid = false;
            let status = UNSAFE;
            command.args = Draw(total, select(0u, 1u, valid), 0u, 0, 0u);
            command.status = status;
            // Only lane 127 of the single scan workgroup mutates these fields.
            // Counters survive later valid frames and saturate per owner.
            if (status != 0u) {
                if (command.first == 0u) { command.first = status; }
                command.flags |= status;
                if (valid) {
                    if (command.recovered != 0xffffffffu) { command.recovered += 1u; }
                } else {
                    if (command.rejected != 0xffffffffu) { command.rejected += 1u; }
                }
            }
        }
        return;
    }
    let n = arrayLength(&clusters);
    let count = (n + 127u) / 128u;
    let width = (count + 127u) / 128u;
    let lo = lane * width;
    let hi = min(lo + width, count);
    if (lane == 0u) { atomicStore(&faults, 0u); }
    workgroupBarrier();
    var local = 0u;
    for (var b = lo; b < hi; b++) {
        let k = blocks[b];
        if ((k >> 24u) != 0u) { atomicOr(&faults, k >> 24u); }
        local += k & LOW;
    }
    let end = inclusive(lane, local);
    var base = end - local;
    for (var b = lo; b < hi; b++) {
        let k = blocks[b];
        if (COMPACT) {
            let active_count = (k >> 16u) & 255u;
            let head = b * 128u;
            if (active_count == 0u) {
                offsets[head] = 0u;
            } else {
                offsets[head] = offsets[head] | (active_count << 24u);
            }
        }
        blocks[b] = base;
        base += k & LOW;
    }
    if (lane == 127u) {
        var status = atomicLoad(&faults);
        // A hidden inverted node can contribute excess triangles through
        // other levels. It cannot invalidate an otherwise legal empty cut.
        if (end == 0u) { status &= ~HIDDEN_INVERSION; }
        var leaf = 0u;
        if (arrayLength(&receipts) == n + 1u) {
            let tail = receipts[n];
            leaf = tail.leaf;
            if (tail.count == 0u || tail.first != arrayLength(&src) || leaf == 0u || leaf > n * 384u) {
                status |= UNSAFE;
            }
        } else {
            status |= UNSAFE;
        }
        if (end > arrayLength(&dst)) { status |= OVERFLOW; }
        var total = select(end, leaf, status != 0u);
        if (total > arrayLength(&dst)) { status |= UNSAFE; }
        let valid = (status & UNSAFE) == 0u;
        if (!valid) { total = 0u; }
        blocks[count] = total;
        offsets[n] = total;
        // Zero visible triangles on a valid page keeps one instance. Faults
        // with an intact certified route also draw one instance, all leaves.
        command.args = Draw(total, select(0u, 1u, valid), 0u, 0, 0u);
        command.status = status;
        // Only lane 127 of the single scan workgroup mutates these fields.
        // Counters survive later valid frames and saturate per owner.
        if (status != 0u) {
            if (command.first == 0u) { command.first = status; }
            command.flags |= status;
            if (valid) {
                if (command.recovered != 0xffffffffu) { command.recovered += 1u; }
            } else {
                if (command.rejected != 0xffffffffu) { command.rejected += 1u; }
            }
        }
    }
}

fn emit(first: u32, packet: u32, base: u32, lane: u32) {
    let count = packet & 255u;
    let kind = (packet >> 8u) & 3u;
    let origin = (packet >> 8u) & 0xfffffcu;
    // Host verifies every input index and builds immutable source words.
    // Bound the decoded address even for deliberately poisoned test words.
    let last = receipts[arrayLength(&clusters)].count - 1u;
    if (PACKED && kind == 1u) {
        let n = count * 3u;
        for (var j = lane; j < (n + 1u) / 2u; j += 32u) {
            let pair = src[first + j];
            dst[base + 2u*j] = min(last, origin + (pair & 65535u));
            if (2u*j + 1u < n) { dst[base + 2u*j + 1u] = min(last, origin + (pair >> 16u)); }
        }
    } else if (PACKED && kind == 2u) {
        for (var j = lane; j < count; j += 32u) {
            let a = src[first + 2u*j];
            let b = src[first + 2u*j + 1u];
            dst[base + 3u*j] = min(last, origin + (a & 0x1fffffu));
            dst[base + 3u*j + 1u] = min(last, origin + ((a >> 21u) | ((b & 1023u) << 11u)));
            dst[base + 3u*j + 2u] = min(last, origin + ((b >> 10u) & 0x1fffffu));
        }
    } else {
        for (var j = lane; j < count * 3u; j += 32u) {
            dst[base + j] = min(last, src[first + j]);
        }
    }
}

@compute @workgroup_size(128)
fn lod_copy(@builtin(workgroup_id) group: vec3<u32>,
            @builtin(num_workgroups) groups: vec3<u32>,
            @builtin(local_invocation_index) lane: u32) {
    if (command.args.index_count == 0u) { return; }
    let n = arrayLength(&clusters);
    let local = lane % 32u;
    let squad = group.x * 4u + lane / 32u;
    if (command.status != 0u) {
        // No live records, stale offsets, per-block map or culling result is
        // used to reconstruct a damaged cut. Works for interleaved batches.
        for (var i = squad; i < n; i += 4u * groups.x) {
            let r = receipts[i];
            if (r.own == 0u) { emit(r.first, r.count, r.leaf, local); }
        }
        return;
    }
    if (!COMPACT) {
        if (squad < n) {
            let relative = offsets[squad];
            if (relative != SKIP) {
                let q = clusters[squad];
                emit(q.first, q.count, blocks[squad / 128u] + relative, local);
            }
        }
        return;
    }
    let block = group.x / 4u;
    let head = block * 128u;
    if (head >= n) { return; }
    let active_count = offsets[head] >> 24u;
    let team = (group.x % 4u) * 4u + lane / 32u;
    if (team >= active_count) { return; }
    let teams = 4u * ((min(128u, n - head) + 31u) / 32u);
    let block_base = blocks[block];
    for (var slot = team; slot < active_count; slot += teams) {
        let word = offsets[head + slot];
        let q = clusters[head + ((word >> 16u) & 127u)];
        emit(q.first, q.count, block_base + (word & LOW), local);
    }
}
