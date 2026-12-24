//! D2 r2 · W0 oracle for 123 Nora frames. CPU only, reads frozen 230 sources.
#![allow(dead_code, unused_variables, unused_imports)]
include!("src230.rs");
include!("w0.rs");
use std::{cell::RefCell, collections::{BTreeMap, BTreeSet, HashSet}, fs::File, hint::black_box, io::{BufWriter, Write}, time::Instant};
struct Geometry { page: usize, m: Mesh, scenery: Vec<Tile>, bounds: Bounds, up: Upload, short: bool, facade: bool }
type Encoder = RefCell<Vec<(usize, Range<u32>)>>;
impl Geometry { fn w0_upload(&self) -> Upload { self.up } fn draw(&self, e: &Encoder, r: Range<u32>) { if !r.is_empty() { e.borrow_mut().push((self.page, r)) } } }
struct PoseView { serial: usize, t: f32, p: Vec3, eye: Vec3, vp: Mat4, clip: [Vec4; 4] }
include!("scene230.rs");
// The host fragment, compiled verbatim against recording stand-ins.
trait Pso { fn set_render_pipeline_state(&self, k: &usize); }
impl Pso for Encoder { fn set_render_pipeline_state(&self, k: &usize) { self.borrow_mut().push((1000 + k, 0..0)) } }
struct Pipes { facade: usize }
struct Globals { vp: [f32; 16], origin: [f32; 4] }
struct Host { city: Vec<Geometry>, w0_bounds: Vec<Bounds> }
impl Host {
    fn encode(&self, v: &PoseView, e: &Encoder, scope231: Scope) -> bool {
        let u = Globals { vp: v.vp.to_cols_array(), origin: v.p.extend(0.).to_array() };
        let (clip, detail, pipes, town) = (v.clip, 1f32, Pipes { facade: 1 }, &0usize);
        let absolute = v.p + v.eye;
        let visible = |s: &[Vec4; 4], t: &Tile| { let c = t.center - v.p; s.iter().all(|x| x.dot(c.extend(1.)) >= -t.radius) };
        let range = |t: &Tile, r: f32| t.center.distance_squared(absolute) <= (t.reach * r + t.radius).powi(2);
        include!("host_loop.rs.txt")
    }
}

fn upload(m: &Mesh, generation: u64, facade: bool) -> Upload {
    let w = if m.vertices.len() <= 65536 { 2 } else { 4 };
    Upload { generation, vertex: (m.vertices.as_ptr() as usize, m.vertices.len() as u64 * 24), index: (m.indices.as_ptr() as usize, m.indices.len() as u64 * w), width: w as u32, len: m.indices.len() as u32, facade }
}
fn bounds(m: &Mesh, tiles: &[Tile], up: Upload) -> Option<Bounds> { Bounds::build(up, tiles, |i| m.indices[i as usize], |v| m.vertices[v as usize].p) }
fn view(serial: usize) -> PoseView {
    let t = frame_time(serial - 1);
    let s = at(((t + LEAD) * 120.).round() as u32 as f32 / 120. - LEAD);
    let (eye, vp) = camera(s, 2853. / 2007.);
    PoseView { serial, t, p: s.p, eye, vp, clip: planes(vp) }
}
fn chosen(v: &PoseView, clip: &[Vec4; 4], t: &Tile, ratio: f32) -> bool {
    let c = t.center - v.p;
    clip.iter().all(|s| s.dot(c.extend(1.)) >= -t.radius) && t.center.distance_squared(v.p + v.eye) <= (t.reach * ratio + t.radius).powi(2)
}
fn sides(v: &PoseView) -> Option<Sides> { Sides::new(&v.vp.to_cols_array(), &v.p.extend(0.).to_array()) }
const ON: Scope = Scope { enabled: true, flight_main: true, hardware: true, other_experiment: false };
fn run(pages: &[Geometry], v: &PoseView, s: Scope, out: &mut Vec<Draw>) -> Option<()> {
    plan(s, sides(v), 22, pages.iter().map(|p| (&p.scenery[..], Some(&p.bounds), p.up)), |t| chosen(v, &v.clip, t, 1.), out)
}
/// Independent of boxes: does any triangle survive real clipping? f64 clip of
/// f32 shader-order positions as well as f64 positions. Near plane included.
fn survives(m: &Mesh, vp: Mat4, origin: Vec3, r: Range<u32>) -> (u32, f64) {
    let a = vp.to_cols_array().map(f64::from);
    let mut live = 0; let mut slack = f64::INFINITY;
    for t in m.indices[r.start as usize..r.end as usize].chunks_exact(3) {
        let mut any = false;
        for single in [false, true] {
            let q: [[f64; 4]; 3] = std::array::from_fn(|k| {
                let p = m.vertices[t[k] as usize].p;
                if single { return (vp * (Vec3::from(p) - origin).extend(1.)).to_array().map(f64::from) }
                let l: [f64; 3] = std::array::from_fn(|k| p[k] as f64 - origin[k] as f64);
                std::array::from_fn(|r| a[r] * l[0] + a[4 + r] * l[1] + a[8 + r] * l[2] + a[12 + r])
            });
            let e = |c: &[f64; 4], k: usize| match k { 0 => c[3] + c[0], 1 => c[3] - c[0], 2 => c[3] + c[1], 3 => c[3] - c[1], _ => c[3] - c[2] };
            // Best common side, in clip units: how far inside "outside" it is.
            slack = slack.min((0..4).map(|k| q.iter().map(|c| -e(c, k)).fold(f64::INFINITY, f64::min)).fold(f64::NEG_INFINITY, f64::max));
            if (0..5).any(|k| q.iter().all(|c| e(c, k) < 0.)) { continue }
            let mut poly = q.to_vec();
            for k in 0..5 {
                let mut n = vec![];
                for i in 0..poly.len() {
                    let (x, y) = (poly[i], poly[(i + 1) % poly.len()]); let (u, w) = (e(&x, k), e(&y, k));
                    if u >= 0. { n.push(x) }
                    if (u >= 0.) != (w >= 0.) { let t = u / (u - w); n.push(std::array::from_fn(|j| x[j] + t * (y[j] - x[j]))) }
                }
                poly = n; if poly.is_empty() { break }
            }
            any |= !poly.is_empty();
        }
        live += any as u32;
    }
    (live, slack)
}
fn mirror(v: &PoseView) -> Mat4 { v.vp * (Mat4::from_translation(Vec3::Y * (-2. * v.p.y)) * Mat4::from_scale(Vec3::new(1., -1., 1.))) }
fn file(n: &str, h: &str) -> BufWriter<File> { let mut f = BufWriter::new(File::create(n).unwrap()); writeln!(f, "{h}").unwrap(); f }

fn main() {
    let t0 = Instant::now();
    let mut pages: Vec<Geometry> = vec![]; let mut build = 0u128;
    for pack in PACKS { append_city(&mut Mesh::default(), true, &std::fs::read(pack).unwrap(), Some(&mut |mut m: Mesh| {
        assert!(FacadeVertex::supports(&m));
        // The packed facade buffer keeps xyz bit for bit.
        assert!(m.vertices.iter().all(|v| FacadeVertex::encode(v).xyz.map(f32::to_bits) == v.p.map(f32::to_bits)));
        let scenery = std::mem::take(&mut m.scenery); let page = pages.len() + 1;
        let up = upload(&m, 1000 + page as u64, true);
        let t = Instant::now(); let b = bounds(&m, &scenery, up).unwrap(); build += t.elapsed().as_nanos();
        pages.push(Geometry { page, short: up.width == 2, m, scenery, bounds: b, up, facade: true });
    })) }
    assert_eq!((pages.len(), pages.iter().map(|p| p.m.indices.len()).sum::<usize>()), (22, 8366240 * 3));
    let mut set: BTreeMap<usize, &str> = (289..=348).map(|s| (s, "town289_348")).chain((520..=579).map(|s| (s, "east520_579"))).collect();
    for s in [211, 490, 610] { set.insert(s, "point"); }
    assert_eq!(set.len(), 123);
    let vs: Vec<PoseView> = set.keys().map(|&s| view(s)).collect();

    let mut dr = file("draws.csv", "set,point,serial,t,page,draw,first,end,tris,index_bytes,tile_first,tile_end,tilebox_off,all_triangles_off");
    let mut mk = file("skip_mask.csv", "serial,page,first,end,tilebox_off");
    let mut fr = file("frames.csv", "set,serial,t,draws,tris,skip_draws,skip_tris,kept_draws,kept_tris,pages_fully_skipped,possible_draws,possible_tris,min_slack_clip");
    let mut vw = file("views.csv", "serial,t,eye_x,eye_y,eye_z,px,py,pz,vp_f32_hex");
    let mut inc = String::from("// (serial, city page index 1..=22, first index, end index). Sorted. Page 0 is never listed.\npub const W0_SKIP: &[(u16, u8, u32, u32)] = &[\n");
    let mut plans: Vec<Vec<Draw>> = vec![]; let mut min_slack = f64::INFINITY; let mut checked = 0u64;
    let mut out = vec![];
    let next = std::sync::atomic::AtomicUsize::new(0); let done = std::sync::Mutex::new(BTreeMap::new());
    std::thread::scope(|sc| for _ in 0..6 { sc.spawn(|| { let mut o = vec![]; loop {
        let i = next.fetch_add(1, std::sync::atomic::Ordering::Relaxed); let Some(v) = vs.get(i) else { break };
        run(&pages, v, ON, &mut o).unwrap();
        let r: Vec<_> = o.iter().map(|d| survives(&pages[d.page - 1].m, v.vp, v.p, d.ix.clone())).collect();
        done.lock().unwrap().insert(v.serial, r);
    } }); });
    let done = done.into_inner().unwrap();
    for v in &vs {
        let name = set[&v.serial];
        run(&pages, v, ON, &mut out).unwrap();
        // The verbatim 230 loop is the reference for order, first and count.
        let e = RefCell::new(vec![]); original(v, &pages, &e);
        let all = e.into_inner();
        assert_eq!(all, out.iter().map(|d| (d.page, d.ix.clone())).collect::<Vec<_>>());
        let kept: Vec<_> = out.iter().filter(|d| !d.skip).map(|d| (d.page, d.ix.clone())).collect();
        // Kept is an order-preserving subsequence with untouched ranges.
        let mut it = all.iter(); assert!(kept.iter().all(|k| it.any(|x| x == k)));
        let mut n = [0u64; 4]; let mut fs = f64::INFINITY; let mut per: BTreeMap<usize, bool> = BTreeMap::new();
        for (i, d) in out.iter().enumerate() {
            let p = &pages[d.page - 1]; let tris = (d.ix.len() / 3) as u64;
            let (live, slack) = done[&v.serial][i];
            if d.skip { assert_eq!(live, 0, "visible triangle in a skipped draw {} {:?}", v.serial, d); fs = fs.min(slack); checked += tris; n[0] += 1; n[1] += tris }
            if live == 0 { n[2] += 1; n[3] += tris }
            *per.entry(d.page).or_insert(true) &= d.skip;
            writeln!(dr, "{name},{},{},{:.5},{},{i},{},{},{tris},{},{},{},{},{}", [211, 325, 490, 565, 610].contains(&v.serial) as u8, v.serial, v.t, d.page, d.ix.start, d.ix.end, p.up.width, d.tiles.start, d.tiles.end, d.skip as u8, (live == 0) as u8).unwrap();
            if d.skip { writeln!(mk, "{},{},{},{},1", v.serial, d.page, d.ix.start, d.ix.end).unwrap(); inc += &format!("    ({}, {}, {}, {}),\n", v.serial, d.page, d.ix.start, d.ix.end) }
        }
        min_slack = min_slack.min(fs);
        let tris: u64 = out.iter().map(|d| d.ix.len() as u64 / 3).sum();
        writeln!(fr, "{name},{},{:.5},{},{tris},{},{},{},{},{},{},{},{}", v.serial, v.t, out.len(), n[0], n[1], out.len() as u64 - n[0], tris - n[1], per.values().filter(|&&x| x).count(), n[2], n[3], if fs.is_finite() { format!("{fs:.3}") } else { String::new() }).unwrap();
        let hex: String = v.vp.to_cols_array().iter().map(|f| format!("{:08x}", f.to_bits())).collect();
        writeln!(vw, "{},{:.7},{},{},{},{},{},{},{hex}", v.serial, v.t, v.eye.x, v.eye.y, v.eye.z, v.p.x, v.p.y, v.p.z).unwrap();
        plans.push(out.clone());
    }
    inc += "];\n"; std::fs::write("skip_mask.rs", inc).unwrap();
    println!("frames {} plans equal the verbatim 230 loop, skipped triangles clipped to nothing {checked}, minimum slack {min_slack:.3} clip units", vs.len());

    // ---- Counterexamples ----
    let mut c = file("counterexamples.csv", "case,scope,tested,bad,unit,meaning");
    // 1. Filter tiles before merging.
    let (mut fbad, mut dbad, mut total, mut splits) = (0, 0, 0, 0i64);
    for (v, pl) in vs.iter().zip(&plans) {
        let s = sides(v).unwrap(); let e = RefCell::new(vec![]);
        for p in &pages { subset(p, &e, &p.scenery, |t| chosen(v, &v.clip, t, 1.) && s.off(&p.bounds.boxes[t.id]) == 0) }
        let orig: HashSet<_> = pl.iter().map(|d| (d.page, d.ix.start, d.ix.end)).collect();
        let e = e.into_inner(); let b = e.iter().filter(|(p, r)| !orig.contains(&(*p, r.start, r.end))).count();
        total += e.len(); dbad += b; fbad += (b > 0) as usize; splits += e.len() as i64 - pl.iter().filter(|d| !d.skip).count() as i64;
    }
    writeln!(c, "filter_before_merge,123 frames,{total},{dbad},draws,emitted range is not an original draw. {fbad} frames affected. Net extra draws {splits}").unwrap(); assert!(dbad > 0);
    // 2. Reuse the previous frame's mask.
    let (mut used, mut wrong, mut wt, mut wf) = (0, 0, 0u64, 0);
    for i in 1..vs.len() { if vs[i].serial != vs[i - 1].serial + 1 { continue }
        let old: HashSet<_> = plans[i - 1].iter().filter(|d| d.skip).map(|d| (d.page, d.ix.start, d.ix.end)).collect(); let mut any = false;
        for d in &plans[i] { if old.contains(&(d.page, d.ix.start, d.ix.end)) { used += 1; if !d.skip { let (l, _) = survives(&pages[d.page - 1].m, vs[i].vp, vs[i].p, d.ix.clone()); if l > 0 { wrong += 1; wt += l as u64; any = true } } } }
        wf += any as usize;
    }
    writeln!(c, "previous_frame_mask,118 neighbour pairs,{used},{wrong},draws,visible draw removed by a one-frame-old mask. {wt} surviving triangles in {wf} frames").unwrap();
    // 2b. Same, ten frames old.
    let (mut used, mut wrong, mut wt) = (0, 0, 0u64);
    for i in 10..vs.len() { if vs[i].serial != vs[i - 10].serial + 10 { continue }
        let old: HashSet<_> = plans[i - 10].iter().filter(|d| d.skip).map(|d| (d.page, d.ix.start, d.ix.end)).collect();
        for d in &plans[i] { if old.contains(&(d.page, d.ix.start, d.ix.end)) { used += 1; if !d.skip { let (l, _) = survives(&pages[d.page - 1].m, vs[i].vp, vs[i].p, d.ix.clone()); if l > 0 { wrong += 1; wt += l as u64 } } } }
    }
    writeln!(c, "ten_frame_old_mask,window pairs,{used},{wrong},draws,visible draw removed. {wt} surviving triangles").unwrap();
    // 2c. Turn the route around: the later frame's mask on the earlier view.
    for step in [1, 10] { let (mut used, mut wrong, mut wt, mut fr) = (0, 0, 0u64, 0);
        for i in step..vs.len() { if vs[i].serial != vs[i - step].serial + step { continue }
            let j = i - step; let old: HashSet<_> = plans[i].iter().filter(|d| d.skip).map(|d| (d.page, d.ix.start, d.ix.end)).collect(); let mut any = false;
            for d in &plans[j] { if old.contains(&(d.page, d.ix.start, d.ix.end)) { used += 1; if !d.skip { let (l, _) = survives(&pages[d.page - 1].m, vs[j].vp, vs[j].p, d.ix.clone()); if l > 0 { wrong += 1; wt += l as u64; any = true } } } }
            fr += any as usize; }
        writeln!(c, "reversed_route_{step}_frame_mask,window pairs,{used},{wrong},draws,visible draw removed. {wt} surviving triangles in {fr} frames").unwrap(); if step == 10 { assert!(wrong > 0) } }
    // 3. Apply main-view boxes to the planar mirror.
    let (mut mt, mut mb, mut mtri) = (0, 0, 0u64);
    let mut listed = 0;
    for (v, pl) in vs.iter().zip(&plans) {
        let s = sides(v).unwrap(); let mvp = mirror(v); let ms = planes(mvp);
        for p in &pages { for t in p.scenery.iter().filter(|t| chosen(v, &ms, t, 0.18)) {
            mt += 1;
            if s.off(&p.bounds.boxes[t.id]) != 0 { let (l, _) = survives(&p.m, mvp, v.p, t.far.clone()); if l > 0 { mb += 1; mtri += l as u64 } }
        } }
        for d in pl.iter().filter(|d| d.skip) { for t in &pages[d.page - 1].scenery[d.tiles.clone()] { if chosen(v, &ms, t, 0.18) { listed += 1 } } }
        let mut o = v.p.extend(1.).to_array(); assert!(Sides::new(&mvp.to_cols_array(), &o).is_none()); o[3] = 0.;
    }
    writeln!(c, "main_boxes_on_mirror,123 frames,{mt},{mb},tiles,visible in the mirror yet outside the main view. {mtri} surviving triangles").unwrap();
    writeln!(c, "skipped_tiles_still_in_mirror_list,123 frames,{listed},0,tiles,kept by the separate mirror list").unwrap();
    // 4. Same-generation edits. Move a skipped tile in front of the camera.
    let i = vs.iter().position(|v| v.serial == 325).unwrap(); let v = &vs[i];
    let d = plans[i].iter().find(|d| d.skip).unwrap().clone(); let pi = d.page - 1;
    let target = v.p + v.eye + (v.vp.inverse().project_point3(Vec3::new(0., 0., 0.001)) - v.eye).normalize() * 400.;
    let ix = pages[pi].scenery[d.tiles.start].far.clone(); let shift = target - pages[pi].scenery[d.tiles.start].center;
    let ids: BTreeSet<u32> = pages[pi].m.indices[ix.start as usize..ix.end as usize].iter().copied().collect();
    let saved: Vec<_> = ids.iter().map(|&k| pages[pi].m.vertices[k as usize].p).collect();
    for &k in &ids { let p = &mut pages[pi].m.vertices[k as usize].p; *p = (Vec3::from(*p) + shift).to_array() }
    let (l, _) = survives(&pages[pi].m, v.vp, v.p, d.ix.clone()); assert!(l > 0);
    run(&pages, v, ON, &mut out).unwrap(); assert!(out.iter().any(|x| *x == d));
    writeln!(c, "in_place_edit_same_generation,serial 325 page {},1,1,edit,NOT detected. {l} moved triangles visible but draw still skipped. Editor must issue a new generation before writing", d.page).unwrap();
    pages[pi].up.generation += 5000; assert!(run(&pages, v, ON, &mut out).is_none() && out.is_empty());
    writeln!(c, "edit_with_new_generation_old_boxes,serial 325,1,0,edit,whole frame returns to the original loop").unwrap();
    // Rebuild uses the moved tile sphere too, as a real upload would.
    let old_center = pages[pi].scenery[d.tiles.start].center; pages[pi].scenery[d.tiles.start].center = target;
    let nb = bounds(&pages[pi].m, &pages[pi].scenery, pages[pi].up).unwrap(); let keep_old = std::mem::replace(&mut pages[pi].bounds, nb);
    run(&pages, v, ON, &mut out).unwrap(); assert!(out.iter().any(|x| x.page == d.page && x.tiles.contains(&d.tiles.start) && !x.skip));
    for x in out.iter().filter(|x| x.skip) { assert_eq!(survives(&pages[x.page - 1].m, v.vp, v.p, x.ix.clone()).0, 0) }
    writeln!(c, "edit_with_rebuilt_boxes,serial 325,1,0,edit,moved tile is drawn").unwrap();
    // Undo, again as a new generation.
    for (&k, p) in ids.iter().zip(&saved) { pages[pi].m.vertices[k as usize].p = *p } pages[pi].scenery[d.tiles.start].center = old_center;
    pages[pi].up.generation += 1; assert!(run(&pages, v, ON, &mut out).is_none());
    pages[pi].bounds = bounds(&pages[pi].m, &pages[pi].scenery, pages[pi].up).unwrap(); run(&pages, v, ON, &mut out).unwrap(); assert_eq!(out, plans[i]);
    writeln!(c, "undo_with_rebuild,serial 325,1,0,edit,plan equals the first one").unwrap();
    // 5. Fail-closed inputs. Each must leave no partial plan.
    let mut closed = 0;
    { let mut none = |r: Option<()>, o: &Vec<Draw>| { assert!(r.is_none() && o.is_empty()); closed += 1 };
      for s in [Scope { enabled: false, ..ON }, Scope { flight_main: false, ..ON }, Scope { hardware: false, ..ON }, Scope { other_experiment: true, ..ON }] { let r = run(&pages, v, s, &mut out); none(r, &out) }
      let vp = v.vp.to_cols_array(); let o = v.p.extend(0.).to_array(); let sel = |t: &Tile| chosen(v, &v.clip, t, 1.);
      let mut nan = vp; nan[5] = f32::NAN; let mut scaled = vp; for x in &mut scaled { *x *= 2. }
      for w in [Sides::new(&nan, &o), Sides::new(&scaled, &o), Sides::new(&vp, &[o[0], o[1], o[2], 1.]), Sides::new(&vp, &[f32::INFINITY, 0., 0., 0.])] { let r = plan(ON, w, 22, pages.iter().map(|p| (&p.scenery[..], Some(&p.bounds), p.up)), sel, &mut out); none(r, &out) }
      let r = plan(ON, sides(v), 22, pages[..21].iter().map(|p| (&p.scenery[..], Some(&p.bounds), p.up)), sel, &mut out); none(r, &out);
      let r = plan(ON, sides(v), 22, pages.iter().map(|p| (&p.scenery[..], (p.page != 22).then_some(&p.bounds), p.up)), sel, &mut out); none(r, &out);
      let r = plan(ON, sides(v), 22, pages.iter().map(|p| (&p.scenery[..], Some(if p.page == 5 { &pages[5].bounds } else { &p.bounds }), p.up)), sel, &mut out); none(r, &out);
      for f in 0..5 { let r = plan(ON, sides(v), 22, pages.iter().map(|p| { let mut u = p.up; if p.page == 22 { match f { 0 => u.vertex.0 += 24, 1 => u.vertex.1 += 24, 2 => u.index.0 += 4, 3 => u.width = 6 - u.width, _ => u.len -= 3 } } (&p.scenery[..], Some(&p.bounds), u) }), sel, &mut out); none(r, &out) }
    }
    for f in 0..5 { let p = &mut pages[21]; let t = &mut p.scenery[0]; let s = (t.center, t.radius, t.reach, t.id, t.far.clone());
        match f { 0 => t.center.x += 1., 1 => t.radius += 1., 2 => t.reach = 7., 3 => t.id += 1, _ => t.far.end -= 3 }
        assert!(run(&pages, v, ON, &mut out).is_none() && out.is_empty()); closed += 1;
        let t = &mut pages[21].scenery[0]; (t.center, t.radius, t.reach, t.id, t.far) = s; }
    let mut u = pages[2].up; u.facade = false; assert!(bounds(&pages[2].m, &pages[2].scenery, u).is_none()); u.facade = true; u.generation = 0; assert!(bounds(&pages[2].m, &pages[2].scenery, u).is_none()); closed += 2;
    writeln!(c, "fail_closed_inputs,serial 325,{closed},0,cases,original loop and no partial plan").unwrap();
    run(&pages, v, ON, &mut out).unwrap(); assert_eq!(out, plans[i]);
    // 6. Mutated predicate must be caught by the triangle clip.
    let (mut mt, mut mb) = (0, 0);
    for (v, pl) in vs.iter().zip(&plans).step_by(10) { let mut s = sides(v).unwrap(); for p in &mut s.0 { p[3] -= 200. }
        for d in pl.iter().filter(|d| !d.skip) { let p = &pages[d.page - 1]; if p.bounds.boxes[d.tiles.clone()].iter().all(|b| s.off(b) != 0) { mt += 1; mb += (survives(&p.m, v.vp, v.p, d.ix.clone()).0 > 0) as usize } } }
    writeln!(c, "mutant_plane_shifted_200_units,every tenth frame,{mt},{mb},draws,triangle check must see it").unwrap(); assert!(mb > 0);
    // Behind-eye and straddling boxes, and exact brute force of box corners.
    let (mut n, mut seed) = (0u64, 7u64); let s = sides(v).unwrap(); let a = v.vp;
    for _ in 0..200000 { let mut r = || { seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407); (seed >> 40) as f32 / (1u64 << 24) as f32 };
        let p = v.p + v.eye + Vec3::new(r() - 0.5, r() - 0.5, r() - 0.5) * 6000.; let h = Vec3::new(r(), r(), r()) * 900.; let (lo, hi) = ((p - h).to_array(), (p + h).to_array());
        let k = s.off(&[lo[0], lo[1], lo[2], hi[0], hi[1], hi[2]]); if k == 0 { continue } n += 1;
        for q in 0..8 { let c = a * (Vec3::new(if q & 1 == 0 { lo[0] } else { hi[0] }, if q & 2 == 0 { lo[1] } else { hi[1] }, if q & 4 == 0 { lo[2] } else { hi[2] }) - v.p).extend(1.);
            assert!([c.w + c.x, c.w - c.x, c.w + c.y, c.w - c.y][k as usize - 1] < 0.) } }
    writeln!(c, "random_boxes_all_corners,serial 325,{n},0,boxes,rejected boxes have every f32 corner beyond the named side").unwrap();

    // Host fragment against the original statements, including PSO order and base page.
    { let tile = |i: usize, a: u32, c: Vec3| Tile { center: c, radius: 50., reach: f32::INFINITY, id: i, far: a..a + 3 };
      let base = Geometry { page: 0, m: Mesh::default(), scenery: vec![], bounds: Bounds { id: pages[0].up, tiles: 0, boxes: vec![] }, up: Upload { facade: false, ..pages[0].up }, short: false, facade: false };
      let mut city = vec![base]; let mut w0_bounds = vec![];
      for mut p in std::mem::take(&mut pages) { w0_bounds.push(std::mem::replace(&mut p.bounds, Bounds { id: p.up, tiles: 0, boxes: vec![] })); city.push(p) }
      let mut h = Host { city, w0_bounds };
      for (v, pl) in vs.iter().zip(&plans) {
        let q = v.p + v.eye; h.city[0].scenery = vec![tile(0, 0, q), tile(1, 3, q), tile(2, 6, q + Vec3::Y * 9e4)];
        let f = RefCell::new(vec![]); assert!(!h.encode(v, &f, Scope { enabled: false, ..ON }));
        let w = RefCell::new(vec![]); assert!(h.encode(v, &w, ON)); let (f, w) = (f.into_inner(), w.into_inner());
        assert_eq!(f[0], (1000, 0..0)); assert_eq!(f[1], (0, 0..6)); assert_eq!(f.iter().filter(|x| x.0 >= 1000).count(), 23);
        let gone: HashSet<_> = pl.iter().filter(|d| d.skip).map(|d| (d.page, d.ix.clone())).collect();
        assert_eq!(f.iter().filter(|x| !gone.contains(x)).cloned().collect::<Vec<_>>(), w);
      }
      let last = h.w0_bounds.pop().unwrap(); let (f, w) = (RefCell::new(vec![]), RefCell::new(vec![])); h.encode(&vs[5], &f, Scope { enabled: false, ..ON }); assert!(!h.encode(&vs[5], &w, ON)); assert_eq!(f, w); h.w0_bounds.push(last);
      println!("host fragment: 123 frames, 23 PSO sets and base draws unchanged, only planned draws missing, short table falls back");
      h.city.remove(0); pages = h.city.into_iter().zip(h.w0_bounds).map(|(mut p, b)| { p.bounds = b; p }).collect(); }

    // ---- CPU cost, command sink only ----
    let mut cost = file("cpu.csv", "block,order,base_ns_per_frame,w0_ns_per_frame,delta_ns_per_frame");
    let mut sink: Vec<(usize, u32, u64)> = Vec::with_capacity(256); let mut plan_buf = Vec::with_capacity(512);
    let mut lap = |w0: bool| { let t = Instant::now(); for v in &vs { let v = black_box(v); sink.clear();
        if w0 && run(black_box(&pages), v, ON, &mut plan_buf).is_some() { for d in &plan_buf { if !d.skip { let p = &pages[d.page - 1]; sink.push((d.page, d.ix.len() as u32, d.ix.start as u64 * p.up.width as u64)) } } }
        else { for p in black_box(&pages) { originals(&p.scenery, |t| chosen(v, &v.clip, t, 1.), |ix, _| sink.push((p.page, ix.len() as u32, ix.start as u64 * p.up.width as u64))) } }
        black_box(&sink); } t.elapsed().as_nanos() as f64 / vs.len() as f64 };
    for _ in 0..20 { lap(false); lap(true); }
    let mut ds = vec![]; let mut bs = vec![];
    for b in 0..400 { let (x, y) = if b % 2 == 0 { let x = lap(false); (x, lap(true)) } else { let y = lap(true); (lap(false), y) };
        ds.push(y - x); bs.push(x); writeln!(cost, "{b},{},{x:.2},{y:.2},{:.2}", if b % 2 == 0 { "AB" } else { "BA" }, y - x).unwrap() }
    ds.sort_by(f64::total_cmp); bs.sort_by(f64::total_cmp);
    println!("CPU sink: base median {:.0} ns/frame, W0 extra median {:.0}, P95 {:.0}. Table {} B for 455 tiles, one build {:.2} ms", bs[200], ds[200], ds[380], pages.iter().map(|p| p.bounds.bytes()).sum::<usize>(), build as f64 / 1e6);
    let mut bx = file("boxes.csv", "page,tile,x0,y0,z0,x1,y1,z1"); for p in &pages { for (i, b) in p.bounds.boxes.iter().enumerate() { writeln!(bx, "{},{i},{}", p.page, b.map(|x| x.to_string()).join(",")).unwrap() } }
    println!("total {:.1}s", t0.elapsed().as_secs_f32());
}
