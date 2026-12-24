// CPU analogue of the deterministic settle=true path, starting empty per run.
// No upload, GPU, live device, or actual residency inspection occurs.
const DETAIL: f32 = 6400.;
const SLOTS: usize = 168;
const LIMIT: u64 = 112 * 1024 * 1024;
const TILE_COUNT: usize = SIDE * SIDE;
struct Stand {
    stems: Vec<Vertex>,
    tiers: Range<u32>,
    charge: u64,
}
fn create(id: usize, w: &mut BufWriter<File>) -> Stand {
    let m = detailed(id);
    let n = m.vertices.len();
    let ni = m.indices.len();
    let width = if n <= 65536 { 2u64 } else { 4u64 };
    let stems: Vec<_> = m.vertices.into_iter().filter(|v| v.part == 2.).collect();
    let charge = if ni == 0 {
        0
    } else {
        stems.len() as u64 * 16 + n as u64 * 44 + (ni as u64 * width).next_multiple_of(4)
    };
    writeln!(
        w,
        "{id},{n},{ni},{width},{},{},{},{charge}",
        stems.len(),
        m.casters.start,
        m.casters.end
    )
    .unwrap();
    Stand {
        stems,
        tiers: m.casters,
        charge,
    }
}
fn ticks(s: usize) -> u32 {
    ((frame_time(s - 1) + LEAD) * 120.).round() as u32
}
fn pose(s: usize) -> Pose {
    at(ticks(s) as f32 / 120. - LEAD)
}
fn run_stream(tiles: &[Tile]) -> (BTreeMap<usize, Stand>, BTreeMap<usize, BTreeSet<usize>>) {
    let mut costs = csv_file(
        "costs.csv",
        "tile,vertices,indices,width,trees,tall,mid_end,charge",
    );
    let mut log = csv_file(
        "stream.csv",
        "series,serial,rep,steps,active,bytes,uploads,charged,prior_n,prior_bytes",
    );
    let mut banks = csv_file("tiles.csv", "series,serial,rep,tile,visible,in_detail");
    let mut stands = BTreeMap::new();
    let mut union: BTreeMap<usize, BTreeSet<usize>> = BTreeMap::new();
    let mut known = [None; TILE_COUNT];
    let mut active = BTreeMap::new();
    let mut mode = 0;
    for line in std::fs::read_to_string("sequences.csv")
        .unwrap()
        .lines()
        .skip(1)
    {
        let a: Vec<usize> = line.split(',').map(|x| x.parse().unwrap()).collect();
        let (batch, s, rep) = (a[0], a[1], a[2]);
        if mode != batch {
            mode = batch;
            active.clear();
            known = [None; TILE_COUNT]
        }
        let z = pose(s);
        let mut steps = 0;
        let mut up = 0;
        let mut charged = 0;
        loop {
            steps += 1;
            assert!(steps < 20);
            let wanted = want(z.p, z.v, tiles, &active, &known);
            let keep: BTreeSet<_> = wanted.iter().map(|q| q.0).collect();
            active.retain(|k, _| keep.contains(k));
            let mut used: u64 = active.values().sum();
            for &(id, _) in &wanted {
                if active.contains_key(&id) {
                    continue;
                }
                let st = stands.entry(id).or_insert_with(|| create(id, &mut costs));
                let charge = st.charge;
                known[id] = Some(charge);
                if charge == 0 || active.len() >= SLOTS || used + charge > LIMIT {
                    continue;
                }
                used += charge;
                up += 1;
                charged += charge;
                active.insert(id, charge);
            }
            if wanted.iter().all(|(id, _)| active.contains_key(id)) {
                break;
            }
        }
        let (view, _) = make_view(s);
        let used: u64 = active.values().sum();
        writeln!(
            log,
            "{mode},{s},{rep},{steps},{},{used},{up},{charged},{},{}",
            active.len(),
            a[3],
            a[4]
        )
        .unwrap();
        for t in tiles {
            if !active.contains_key(&t.id) {
                continue;
            }
            let visible = view
                .clip
                .iter()
                .all(|p| p.dot((t.center - view.p).extend(1.)) >= -t.radius);
            let detail = t.center.distance_squared(view.p) < DETAIL.powi(2);
            writeln!(
                banks,
                "{mode},{s},{rep},{},{},{}",
                t.id,
                u8::from(visible),
                u8::from(detail)
            )
            .unwrap();
            if detail && visible {
                union.entry(s).or_default().insert(t.id);
            }
        }
    }
    (stands, union)
}
// Position-only analogue of grove_vs; source culling + wind. It intentionally omits alpha tests.
fn tree(
    f: &mut Frame,
    out: &mut Stream,
    kind: &str,
    id: usize,
    k: usize,
    v: &Vertex,
    layers: usize,
) {
    let root = Vec3::from(v.p) - f.v.p;
    let eye = f.v.eye - root;
    let d = eye.length_squared();
    let [h, r, _] = v.n;
    let factor = 0.68 + 0.32 * v.paint[2];
    let reach = (if h >= 12. {
        5400.
    } else if h < 4. {
        940.
    } else {
        2300.
    }) * factor;
    if d > reach * reach
        || !f
            .v
            .clip
            .iter()
            .all(|p| p.dot(root.extend(1.)) >= -(h + 2. * r + 1.))
    {
        return;
    }
    let time = (ticks(f.s) + 2) as f32 / 120.;
    let branch = (h * 17.).min(282.) * factor;
    let rise = eye.y * eye.y;
    let iv = 1. / (eye.x * eye.x + eye.z * eye.z).max(0.0001).sqrt();
    let (rx, rz) = (eye.z * iv, -eye.x * iv);
    let [x, _, z] = v.p;
    let a = x * 0.12371 + z * 0.39453;
    let (sn, cs) = ((a - a.floor()) * 6.2831855).sin_cos();
    let wave = (time * 0.89 + 0.016 * x - 0.019 * z).sin();
    let wind = (x * 0.049 + z * 0.082 + time * 1.47).sin() + 0.37 * wave;
    for j in (0..layers).step_by(6) {
        let side = if j >= 18 { 1. } else { -1. };
        let top = j == 6;
        if (j >= 12 && d > branch * branch)
            || (top && rise < d * 0.008)
            || (!top && rise > d * 0.972)
        {
            continue;
        }
        let pos = [(-1., 0.), (1., 0.), (1., 1.), (-1., 1.)].map(|(u, v)| {
            let mut tip = v;
            let mut p = if j >= 12 {
                let (tx, tz) = (rx * 0.5 - side * 0.866 * rz, rz * 0.5 + side * 0.866 * rx);
                tip = 0.21 + 0.79 * v;
                Vec3::new(
                    tx * u * r * 0.89 + rx * side * tip * r * 0.14,
                    tip * h * 0.92,
                    tz * u * r * 0.89 + rz * side * tip * r * 0.14,
                )
            } else if top {
                tip = if h < 4. { 0.49 } else { 0.625 };
                let (a, b) = (u * r, (v * 2. - 1.) * r);
                Vec3::new(cs * a - sn * b, h * tip, sn * a + cs * b)
            } else {
                Vec3::new(rx * u * r, h * v, rz * u * r)
            };
            let flex = wind * (h * 0.023).min(0.28) * tip * tip;
            p += Vec3::new(flex, 0., flex * (0.23 + 0.11 * wave));
            root + p
        });
        for (shift, idx) in [(0, [0u32, 1, 2]), (3, [0, 2, 3])] {
            f.tri(
                out,
                kind,
                id,
                k,
                j + shift,
                v.paint[0] as i32,
                idx,
                pos_from(&pos, idx),
                true,
            );
        }
    }
}
fn pos_from(p: &[Vec3; 4], idx: [u32; 3]) -> [Vec3; 3] {
    idx.map(|i| p[i as usize])
}
pub fn run() {
    let base = coarse();
    let tiles = base.tiles;
    let (stands, active) = run_stream(&tiles);
    let mut ff = frames();
    let mut out = Stream::new("grove");
    let mut log = csv_file(
        "grove_counts.csv",
        "serial,visible_fine_union,stems,sparse_covered",
    );
    for f in &mut ff {
        let mut scanned = 0;
        for t in &tiles {
            if !active[&f.s].contains(&t.id) {
                continue;
            }
            let st = &stands[&t.id];
            let (layers, instances) = ranges(
                st.stems.len() as u32,
                st.tiers.clone(),
                t.center - (f.v.p + f.v.eye),
                t.radius,
            );
            for n in instances {
                scanned += 1;
                tree(
                    f,
                    &mut out,
                    "wild",
                    t.id,
                    n as usize,
                    &st.stems[n as usize],
                    layers.len(),
                );
            }
        }
        writeln!(
            log,
            "{},{},{scanned},{}",
            f.s,
            active[&f.s].len(),
            f.covered
        )
        .unwrap();
    }
    for line in std::fs::read_to_string("avenue.csv")
        .unwrap()
        .lines()
        .skip(1)
    {
        let a: Vec<f32> = line.split(',').map(|x| x.parse().unwrap()).collect();
        let f = ff.iter_mut().find(|q| q.s == a[0] as usize).unwrap();
        let v = Vertex {
            p: [a[2], a[3], a[4]],
            n: [a[5], a[6], 0.],
            paint: [-1., 0., a[7], 0.],
            part: 2.,
        };
        tree(f, &mut out, "avenue", 0, a[1] as usize, &v, 24);
    }
    out.finish()
}
