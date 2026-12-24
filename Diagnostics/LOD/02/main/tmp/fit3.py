def sub(path, pairs):
    s=open(path).read()
    for a,b in pairs:
        assert s.count(a)==1,(path,s.count(a),a[:80])
        s=s.replace(a,b)
    open(path,'w').write(s)
E='engine/graphics/src/apple/'
s=open(E+'lod01.metal').read()
a=s.index('// Only without room: what every step would draw'); b=s.index('// 2. to 4. Exclusive prefix sum.') if s.index('// 2. to 4. Exclusive prefix sum.')>a else s.index('kernel void lod_place(')
s=s[:a]+'''// Only without room: what every step would draw, by the same comparison.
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
'''+s[b:]
open(E+'lod01.metal','w').write(s)
sub(E+'lod01.metal',[
('''    uint again[3], picks[3], one[3]; // second round, no thread groups if it fits
    atomic_uint step[STEPS];    // indices after 1 to STEPS steps
''','''    uint again[3], picks[3], one[3], wants[3]; // second round, no thread groups if it fits
    atomic_int step[STEPS];     // indices that each step adds to the one before
'''),
('''    uint n[3] = {(c.blocks + 31) / 32, (c.clusters + 31) / 32, 1};
''','''    uint n[4] = {(c.blocks + 31) / 32, (c.clusters + 31) / 32, 1, (c.clusters + 1023) / 1024};
'''),
('''        fit.one[i] = i || full ? 1 : 0;
''','''        fit.one[i] = i || full ? 1 : 0;
        fit.wants[i] = i || full ? (i ? 1 : n[3]) : 0;
'''),
])
sub(E+'lod01_gpu.rs',[('(want, 0, 32), (choose, 2, 1)','(want, 3, 32), (choose, 2, 1)')])
