"""Build a traced copy of the current simplifier into tmp/trk (diagnosis only)."""
import shutil,os
R='/Volumes/SkyArcStorage/Diagnostics/LOD/02/opus/';b=R+'tmp/trk/'
shutil.rmtree(b,ignore_errors=True);os.makedirs(b+'out');shutil.copytree(R+'kit/sky-lod',b+'sky-lod');shutil.copytree(R+'kit_dbg/lab',b+'lab')
p=b+'lab/Cargo.toml';s=open(p).read().replace('../../kit/sky-lod','../sky-lod');open(p,'w').write(s)
p=b+'sky-lod/src/simplify.rs';s=open(p).read()
def r(a,c):
    global s
    assert s.count(a)==1,(s.count(a),a);s=s.replace(a,c)
r('''/// Marks a step that''','''thread_local! { static LAST: std::cell::Cell<[f64; 6]> = const { std::cell::Cell::new([0.; 6]) }; }
/// Marks a step that''')
r('''        e = e.max(self.fading(a, b, e));
''','''        let fade = self.fading(a, b, 0.);
        LAST.with(|l| l.set([near, far, line, shade * self.o.shade, e_cross, fade]));
        e = e.max(fade);
''')
r('''    let mut error = 0f64;
    while w.count > target {''','''    let spot: Option<Vec<f64>> = std::env::var("SKYLOD_TRACE").ok().map(|t| t.split(',').map(|x| x.parse().unwrap()).collect());
    let close = |p: V3| spot.as_ref().is_some_and(|s| (p + origin - V3(s[0], s[1], s[2])).len() < s[3]);
    for (&id, list) in &crowd {
        let q = w.p[w.tris[list[0] as usize].v[0] as usize];
        if close(q) {
            let k = w.bare.get(w.alone[id as usize] as usize);
            eprintln!("PART {id} tris {} at {:.2?} rgb {:.2?} hidden {} cover {:.2} whole {:.3} open {:.3} side {} drop {:.3?} count {} target {target}", list.len(), (q + origin).f32(), faces[w.tris[list[0] as usize].face as usize].rgb,
                list.iter().filter(|&&t| w.hidden[t as usize]).count(), w.cover[id as usize], k.map_or(0., |k| k.whole), k.map_or(0., |k| k.open / VIEWS as f64), w.side[id as usize], w.drop_cost(id, list), w.count);
        }
    }
    let mut error = 0f64;
    while w.count > target {''')
r('''            for &t in list {
                if std::mem::replace''','''            if close(w.p[w.tris[list[0] as usize].v[0] as usize]) { eprintln!("DROP {} cost {now:.3} count {}", s.a, w.count); }
            for &t in list {
                if std::mem::replace''')
r('''        w.collapse(s.a, s.b, now);
        error''','''        if close(w.p[s.a as usize]) {
            let (a, b) = (w.p[s.a as usize], w.p[s.b as usize]);
            eprintln!("STEP {} {:.2?} by {:.2?} cost {now:.3} near/far/line/shade/cross/fade {:.3?} count {}", w.part[s.a as usize], (a + origin).f32(), (b - a).f32(), LAST.with(|l| l.get()), w.count);
        }
        w.collapse(s.a, s.b, now);
        error''')
open(p,'w').write(s)
