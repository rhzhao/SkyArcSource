def sub(path, pairs):
    s=open(path).read()
    for a,b in pairs:
        assert s.count(a)==1,(path,s.count(a),a[:80])
        s=s.replace(a,b)
    open(path,'w').write(s)
E='engine/graphics/src/apple/'
sub(E+'lod01.metal',[
('''constant uint BLOCK = 512;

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
    amount[i] = i == 0 || g.start >= 1. ? 0. : clamp((x - g.start) / (1. - g.start), 0., 1.);
}
''','''constant uint BLOCK = 512;
// What a frame may ask for has no limit, the index buffer has one. When it
// does not fit, the tolerance of this view grows by the smallest of these
// steps that does, within the same frame.
constant uint STEPS = 48;
struct Fit {
    float gain;                 // pixels per metre at 1 m / tolerance, as used
    uint wanted;                // indices at the tolerance that was asked for
    uint again[3], picks[3], one[3]; // second round, no thread groups if it fits
    atomic_uint step[STEPS];    // indices after 1 to STEPS steps
};
static float relaxed(uint k, float gain) {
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
'''),
('''                     device uint* offset [[buffer(2)]], uint i [[thread_position_in_grid]]) {
    device const Cluster& q = k[i];
    bool take = seen(q.own, q.error, c) <= 1. && !(seen(q.parent, q.parentError, c) <= 1.);
    float3 p = q.bounds.xyz - c.origin.xyz;
    for (uint s = 0; s < 4 && take; s++) { take = dot(c.side[s].xyz, p) + c.side[s].w >= -q.bounds.w; }
    offset[i] = take ? q.count * 3 : 0;
}
''','''                     device uint* offset [[buffer(2)]], device const Fit& fit [[buffer(10)]],
                     uint i [[thread_position_in_grid]]) {
    if (i >= c.clusters) { return; }    // indirect dispatches are rounded up
    device const Cluster& q = k[i];
    bool take = fine(q.error, away(q.own, c), fit.gain) && !fine(q.parentError, away(q.parent, c), fit.gain) && inside(q.bounds, c);
    offset[i] = take ? q.count * 3 : 0;
}
'''),
('''    uint n = 0;
    for (uint i = b * BLOCK; i < min((b + 1) * BLOCK, c.clusters); i++) { n += offset[i]; }
    block[b] = n;
}
''','''    if (b >= c.blocks) { return; }
    uint n = 0;
    for (uint i = b * BLOCK; i < min((b + 1) * BLOCK, c.clusters); i++) { n += offset[i]; }
    block[b] = n;
}
'''),
('''    block[c.blocks] = n;
}
''','''    block[c.blocks] = n;
}
// After the first round: is there room? If not, ask for another one.
kernel void lod_check(constant Cut& c [[buffer(1)]], device const uint* block [[buffer(3)]],
                      device Fit& fit [[buffer(10)]]) {
    fit.wanted = block[c.blocks];
    bool full = fit.wanted > c.capacity;
    uint n[3] = {(c.blocks + 31) / 32, (c.clusters + 31) / 32, 1};
    for (uint i = 0; i < 3; i++) {
        fit.again[i] = i || full ? (i ? 1 : n[0]) : 0;
        fit.picks[i] = i || full ? (i ? 1 : n[1]) : 0;
        fit.one[i] = i || full ? 1 : 0;
    }
    for (uint i = 0; i < STEPS && full; i++) { atomic_store_explicit(&fit.step[i], 0, memory_order_relaxed); }
}
// Only without room: what every step would draw, by the same comparison.
kernel void lod_want(device const Cluster* k [[buffer(0)]], constant Cut& c [[buffer(1)]],
                     device Fit& fit [[buffer(10)]], uint b [[thread_position_in_grid]]) {
    if (b >= c.blocks) { return; }
    float gain[STEPS];
    uint n[STEPS];
    for (uint s = 0; s < STEPS; s++) { gain[s] = relaxed(s + 1, c.eye.w); n[s] = 0; }
    for (uint i = b * BLOCK; i < min((b + 1) * BLOCK, c.clusters); i++) {
        device const Cluster& q = k[i];
        if (q.count == 0 || !inside(q.bounds, c)) { continue; }
        float own = away(q.own, c), parent = away(q.parent, c);
        for (uint s = 0; s < STEPS && !fine(q.parentError, parent, gain[s]); s++) {
            if (fine(q.error, own, gain[s])) { n[s] += q.count * 3; }
        }
    }
    for (uint s = 0; s < STEPS; s++) { atomic_fetch_add_explicit(&fit.step[s], n[s], memory_order_relaxed); }
}
kernel void lod_choose(constant Cut& c [[buffer(1)]], device Fit& fit [[buffer(10)]]) {
    uint s = 0;
    while (s + 1 < STEPS && atomic_load_explicit(&fit.step[s], memory_order_relaxed) > c.capacity) { s++; }
    fit.gain = relaxed(s + 1, c.eye.w);
}
'''),
('''// 5. Copy the chosen indices. An overfull buffer drops everything after the
// limit and reports it through block[blocks]. The draws below stop at the
// same cluster, so unwritten indices are never used.
''','''// 5. Copy the chosen indices. If even the last step had no room, everything
// after the limit is dropped and block[blocks] tells. The draws below stop at
// the same cluster, so unwritten indices are never used.
'''),
])
sub(E+'lod01_gpu.rs',[
('''/// Indices per view. Overflow is reported, never drawn past the end.
''','''/// Indices per view. A frame that wants more is drawn a little coarser.
'''),
('''    draw: Buffer,
}
''','''    draw: Buffer,
    /// `Fit` in the shader.
    fit: Buffer,
}
'''),
('''        let steps = ["lod_morph", "lod_pick", "lod_sum", "lod_scan", "lod_place", "lod_copy", "lod_draws"]
''','''        let steps = ["lod_begin", "lod_pick", "lod_sum", "lod_scan", "lod_check", "lod_want", "lod_choose", "lod_morph", "lod_place", "lod_copy", "lod_draws"]
'''),
('''            draw: zero(u64::from(PAGES) * 2 * 20),
''','''            draw: zero(u64::from(PAGES) * 2 * 20),
            fit: zero(256),
'''),
('''(8, &self.group), (9, &t.amount)] {''','''(8, &self.group), (9, &t.amount), (10, &t.fit)] {'''),
('''        for (p, n) in self.steps.iter().zip([groups, n, blocks, 1, blocks, n, buckets]) {
            e.set_compute_pipeline_state(p);
            let w = p.thread_execution_width().min(u64::from(n));
            e.dispatch_threads(MTLSize::new(n.into(), 1, 1), MTLSize::new(w, 1, 1));
        }
''','''        let [begin, pick, sum, scan, check, want, choose, morph, place, copy, draws] = &self.steps[..] else { unreachable!() };
        let run = |p: &ComputePipelineState, n: u32| {
            e.set_compute_pipeline_state(p);
            let w = p.thread_execution_width().min(u64::from(n));
            e.dispatch_threads(MTLSize::new(n.into(), 1, 1), MTLSize::new(w, 1, 1));
        };
        // Nothing happens here unless `lod_check` found the buffer too small.
        let again = |p: &ComputePipelineState, at: u64, w: u64| {
            e.set_compute_pipeline_state(p);
            e.dispatch_thread_groups_indirect(&t.fit, 8 + at * 12, MTLSize::new(w, 1, 1));
        };
        for (p, n) in [(begin, 1), (pick, n), (sum, blocks), (scan, 1), (check, 1)] { run(p, n); }
        for (p, at, w) in [(want, 0, 32), (choose, 2, 1), (pick, 1, 32), (sum, 0, 32), (scan, 2, 1)] { again(p, at, w); }
        for (p, n) in [(morph, groups), (place, blocks), (copy, n), (draws, buckets)] { run(p, n); }
'''),
('''        // What was wanted. Beyond the limit whole clusters are left out.
        if total > self.limit.get() { eprintln!("index buffer overflow: {} of {} triangles", self.limit.get() / 3, total / 3); }
''','''        let (relaxed, wanted) = self.fit(mirror);
        if relaxed > 1. { eprintln!("room for {} of {} triangles: tolerance x{relaxed:.3}", self.limit.get() / 3, wanted / 3); }
        // Beyond the last step whole clusters are left out.
        if total > self.limit.get() { eprintln!("index buffer overflow: {} of {} triangles", self.limit.get() / 3, total / 3); }
'''),
('''    /// After the frame has retired.
    pub fn tally(''','''    /// How much coarser than asked the last frame was, to fit into the index
    /// buffer, and how many indices it would have taken.
    pub fn fit(&self, mirror: bool) -> (f32, u32) {
        let t = &self.view[usize::from(mirror)];
        // SAFETY: no command buffer is running.
        let (gain, wanted) = unsafe { t.fit.contents().cast::<(f32, u32)>().read() };
        (self.gain[usize::from(mirror)].get() / gain, wanted)
    }
    /// After the frame has retired.
    pub fn tally('''),
('''    view: [Target; 2],
}
impl Gpu {''','''    view: [Target; 2],
    /// Asked for in the last frame.
    gain: [Cell<f32>; 2],
}
impl Gpu {'''),
('''view: [view(), view()],
''','''view: [view(), view()], gain: Default::default(),
'''),
('''        let t = &self.view[usize::from(mirror)];
        let e = cmd.new_compute''','''        self.gain[usize::from(mirror)].set(gain);
        let t = &self.view[usize::from(mirror)];
        let e = cmd.new_compute'''),
])
sub(E+'lod01_runs.rs',[
('''/// A buffer that is too small loses clusters, but draws only whole ones.
''','''/// A buffer that is too small makes the picture coarser, never incomplete.
/// Only an absurdly small one loses clusters, and draws only whole ones.
'''),
('''    let mut all = 0; // indices without a limit, 3 per triangle
    for limit in [15_000_000u32, 6_000_001, 3_000_001, 100_003, 5, 0] {
        gpu.limit.set(limit);
        lab.frame(&mut s, &v, false);
        let [a, b] = [gpu.draws_are_whole(false), gpu.draws_are_whole(true)];
        eprintln!("OVERFLOW limit {limit}: main {a:?} mirror {b:?}");
        assert!(a.0 && b.0 && a.1 <= limit && b.1 <= limit);
        all = all.max(a.1);
        // Clusters hold at most 384 indices, so little room is wasted.
        assert!(limit < 1000 || a.1 + 384 > limit.min(all));
    }
}''','''    for limit in [15_000_000u32, 6_000_001, 5_000_001, 4_000_001, 3_000_001, 100_003, 5, 0] {
        gpu.limit.set(limit);
        set(Mode::Gpu(1., 1., false));
        lab.frame(&mut s, &v, false);
        let drawn = tally(true).map(|t| t.triangles as u32 * 3);
        for (k, mirror) in [false, true].into_iter().enumerate() {
            let (whole, count) = gpu.draws_are_whole(mirror);
            let (relaxed, wanted) = gpu.fit(mirror);
            eprintln!("OVERFLOW limit {limit} {}: drawn {count} of {wanted}, tolerance x{relaxed:.3}", ["main", "mirror"][k]);
            assert!(whole && count <= limit);
            assert_eq!(relaxed > 1., wanted > limit);
            if limit < 1_000_000 { continue }
            // Nothing is missing and no step was skipped.
            assert_eq!(count, drawn[k]);
            assert!(wanted <= limit || count as f32 > limit as f32 * 0.9);
            // The same as asking for that tolerance in the first place.
            gpu.limit.set(15_000_000);
            set(Mode::Gpu(relaxed, relaxed, false));
            lab.frame(&mut s, &v, false);
            let direct = gpu.fit(mirror).1;
            assert!(direct.abs_diff(count) <= count / 1000, "{direct} {count}");
            gpu.limit.set(limit);
            set(Mode::Gpu(1., 1., false));
            lab.frame(&mut s, &v, false);
        }
    }
}'''),
])
