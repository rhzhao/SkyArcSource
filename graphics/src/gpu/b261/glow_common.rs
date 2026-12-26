// B6Astra/r1. Called only on one unpublished K14 page. The scene owns
// the activation bit, CPU table and its matching shader generation.
use super::{Map, Face, Table, STRIDE, CELL, SLOTS, length, sub};
type Checked<T> = Result<T, &'static str>;
const NONE: u32 = u32::MAX;
const MAX_FACES: usize = 262_144;
const MAX_GROUP_PIECES: usize = 131_072;
const MAX_PAGE_PIECES: usize = 2_097_152;
const MAX_PAGE_PAIRS: usize = 33_554_432;

// Archive::load has already applied and verified this exact MEND generation.
// Use its membership word, never equate distinct groups just because their
// spheres and errors agree. Low 16 = parent, high 16 = own.
pub(crate) fn membership(bank: &[u8], id: usize, count: usize) -> Checked<Vec<u32>> {
    if !(1..=22).contains(&id) || bank.len() < 104 || bank.len() % 4 != 0
        || &bank[..8] != b"B2MEND01" {
        return Err("B6 common group header");
    }
    let word = |i: usize| u32::from_le_bytes(bank[i*4..i*4+4].try_into().unwrap());
    let start = word(id+2) as usize;
    let end = word(id+3) as usize;
    if start < 26 || end < start+6 || end > bank.len()/4
        || word(start) as usize != id || word(start+1) as usize != count {
        return Err("B6 common group directory");
    }
    let ng = word(start+2) as usize;
    if ng == 0 || ng >= SLOTS || end != start+6+6*ng+count {
        return Err("B6 common group extent");
    }
    let mut rows = Vec::new();
    rows.try_reserve_exact(count).map_err(|_| "B6 group allocation")?;
    for j in end-count..end {
        let v = word(j);
        if (v & 65535) as usize > ng || (v >> 16) as usize > ng {
            return Err("B6 common group index");
        }
        rows.push(v);
    }
    Ok(rows)
}

#[derive(Clone, Copy, Debug)]
pub(super) struct Control {
    pub side: [u32; 2],
    pub share: [u8; 2],
}
#[derive(Default, Debug)]
pub(super) struct Stats {
    pub pairs: usize,
    pub repeated: usize,
    pub chain: usize,
    pub pieces: usize,
    pub max_group_pieces: usize,
    pub tests: usize,
    pub peak_fan: usize,
    pub partial: usize,
}
type Identity = ([[u32; 3]; 3], [u8; 12]);
fn identity(f: &Face, vertices: &[u8], indices: &[u32]) -> (Identity,usize) {
    // The K14 first corner is immutable. The two borrowed corners only
    // supply XYZ. K14 previously checked all attributes before borrowing.
    let mut q = f.q.map(|p| p.map(|x| (x as f32).to_bits()));
    let reversed=usize::from((q[0]>q[1]) ^ (q[0]>q[2]) ^ (q[1]>q[2]));
    q.sort_unstable();
    let a = indices[f.slot*3] as usize * STRIDE;
    ((q, vertices[a+12..a+STRIDE].try_into().unwrap()),reversed)
}

// Carry barycentrics along with world coordinates. Polygon areas in this
// basis are fractions of the actual triangle, even for long, thin panes.
#[derive(Clone, Copy, Default)]
struct Site { x: [f64; 3], uv: [f64; 2] }
#[derive(Default)]
struct Polygon { v: [Site; 12], n: usize }
impl Polygon {
    fn push(&mut self, s: Site) -> Checked<()> {
        if self.n == self.v.len() { return Err("B6 polygon bound"); }
        self.v[self.n] = s;
        self.n += 1;
        Ok(())
    }
    fn mass(&self) -> f64 {
        let mut a = 0.;
        let p = self.v[0].uv;
        for i in 2..self.n {
            let q = self.v[i-1].uv;
            let r = self.v[i].uv;
            a += (q[0]-p[0])*(r[1]-p[1]) - (q[1]-p[1])*(r[0]-p[0]);
        }
        a.abs()
    }
    fn partition(&self, depth: usize, each: &mut impl FnMut([i32;3], f64) -> Checked<()>) -> Checked<()> {
        if self.n < 3 { return Ok(()); }
        if depth > 48 { return Err("B6 extent recursion"); }
        let mut lo = self.v[0].x;
        let mut hi = lo;
        for p in &self.v[1..self.n] {
            for j in 0..3 {
                lo[j] = lo[j].min(p.x[j]);
                hi[j] = hi[j].max(p.x[j]);
            }
        }
        let cell = lo.map(|x| x.floor() as i32);
        let mut span = 0i64;
        let mut axis = 0;
        for j in 0..3 {
            // The farthest touched edge has zero area. A coplanar face on
            // a grid boundary belongs wholly to the positive half-open cell.
            let width = hi[j].ceil() as i64 - 1 - i64::from(cell[j]);
            if width > span { span = width; axis = j; }
        }
        if span == 0 {
            let a = self.mass();
            return if a > 0. { each(cell,a) } else { Ok(()) };
        }
        let cut = f64::from(cell[axis]) + ((span+1)/2) as f64;
        let mut left = Polygon::default();
        let mut right = Polygon::default();
        let mut p = self.v[self.n-1];
        for &s in &self.v[..self.n] {
            let a = p.x[axis] - cut;
            let b = s.x[axis] - cut;
            if (a < 0. && b > 0.) || (b < 0. && a > 0.) {
                let t = a/(a-b);
                let mut x = std::array::from_fn(|j| p.x[j] + t*(s.x[j]-p.x[j]));
                x[axis] = cut;
                let uv = std::array::from_fn(|j| p.uv[j]+t*(s.uv[j]-p.uv[j]));
                let z = Site { x, uv };
                left.push(z)?;
                right.push(z)?;
            }
            if b <= 0. { left.push(s)?; }
            if b >= 0. { right.push(s)?; }
            p = s;
        }
        left.partition(depth+1, each)?;
        right.partition(depth+1, each)
    }
}
fn parts(f: &Face, size: f64, mut each: impl FnMut([i32;3],f64) -> Checked<()>) -> Checked<()> {
    let mut p = Polygon::default();
    for (q,uv) in f.q.into_iter().zip([[0.,0.],[1.,0.],[0.,1.]]) {
        let x = q.map(|v| v/size);
        if x.iter().any(|v| !v.is_finite() || v.abs() >= 1.0e9) {
            return Err("B6 cell range");
        }
        p.push(Site { x, uv })?;
    }
    let mut sum = 0.;
    p.partition(0, &mut |cell, fraction| {
        sum += fraction;
        each(cell, fraction*f.light)
    })?;
    if !sum.is_finite() || (sum-1.).abs() > 1e-8 {
        return Err("B6 incomplete pane partition");
    }
    Ok(())
}

struct Piece { face: u32, mass: f64, demand: f64, given: f64 }
#[derive(Default)]
struct Bin { side: [Vec<Piece>; 2] }
fn direction(f: &Face) -> [f64; 3] {
    let a = sub(f.q[1],f.q[0]);
    let b = sub(f.q[2],f.q[0]);
    let n = [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
    let l = length(n);
    n.map(|x| x/l)
}
fn affinity(a: [f64;3], b: [f64;3], opposite: bool) -> f64 {
    let signed = a[0]*b[0] + a[1]*b[1] + a[2]*b[2];
    let d = if opposite { -signed } else { signed };
    // Continuous between 11.25 and 22.5 degrees. No absolute direction bins.
    let x = ((d-0.9238795325112867)/(0.9807852804032304-0.9238795325112867)).clamp(0.,1.);
    x*x*(3.-2.*x)
}
impl Bin {
    fn settle(&mut self, normals: &[[f64;3]], kept: &mut [[f64;2]], stats: &mut Stats) -> Checked<()> {
        let [a,b] = &mut self.side;
        stats.tests += a.len()*b.len();
        if stats.tests > MAX_PAGE_PAIRS { return Err("B6 matching budget"); }
        if a.is_empty() || b.is_empty() { return Ok(()); }
        // Prefer the same winding. Match the remainder to reversed normals.
        // A pair transfers x*y*w/max(x,y,sum_i,sum_j), bounded on both sides.
        for reverse in [false,true] {
            for x in a.iter_mut().chain(b.iter_mut()) { x.demand=0.; x.given=0.; }
            for x in a.iter_mut() {
                for y in b.iter_mut() {
                    let w = affinity(normals[x.face as usize],normals[y.face as usize],reverse);
                    x.demand += y.mass*w;
                    y.demand += x.mass*w;
                }
            }
            for x in a.iter_mut().filter(|x| x.demand>0.) {
                for y in b.iter_mut().filter(|y| y.demand>0.) {
                    let w = affinity(normals[x.face as usize],normals[y.face as usize],reverse);
                    let den = x.demand.max(y.demand).max(x.mass).max(y.mass);
                    let amount = (x.mass*y.mass*w)/den;
                    x.given += amount;
                    y.given += amount;
                }
            }
            for (k, pieces) in [a.as_mut_slice(),b.as_mut_slice()].into_iter().enumerate() {
                for p in pieces {
                    if !p.given.is_finite() || p.given > p.mass*(1.+1e-9) {
                        return Err("B6 invalid light transport");
                    }
                    kept[p.face as usize][k] += p.given;
                    p.mass = (p.mass - p.given).max(0.);
                }
            }
        }
        Ok(())
    }
}

pub(super) fn resolve(faces: &[Face], vertices: &[u8], indices: &[u32], table: &Table)
    -> Checked<(Vec<Control>, Stats)> {
    let n=faces.len();
    if n>MAX_FACES {return Err("B6 common page budget");}
    let mut stats=Stats::default();
    let mut by_group=vec![Vec::<u32>::new();table.groups.len()];
    let mut normals=Vec::with_capacity(n);
    for (i,f) in faces.iter().enumerate() {
        if !(f.light>0.) || !f.light.is_finite() {return Err("B6 invalid area");}
        normals.push(direction(f));
        for (k,&g) in f.side.iter().enumerate() {
            if g!=0 {by_group[g as usize].push((2*i+k) as u32);}
        }
    }
    let mut links=vec![[NONE;2];n];
    let mut kept=vec![[0.;2];n];
    for (g,list) in by_group.into_iter().enumerate().skip(1) {
        if list.is_empty() {continue;}
        // A key can have several copies on either side. Each occurrence
        // participates at most once. Temporary per-side lists use the same
        // two words as their final links, never touching the other group.
        let mut pairs=Map::<Identity, [u32;4]>::default();
        for &tag in list.iter().rev() {
            let i=(tag/2) as usize;
            let k=(tag&1) as usize;
            let (key,w)=identity(&faces[i],vertices,indices);
            let head=pairs.entry(key).or_insert([NONE;4]);
            links[i][k]=head[2*k+w];
            head[2*k+w]=i as u32;
        }
        for mut head in pairs.into_values() {
            let multi=(0..2).any(|k| {
                let q=&head[2*k..2*k+2];
                (q[0]!=NONE && q[1]!=NONE) || q.iter().any(|&i| i!=NONE && links[i as usize][k]!=NONE)
            });
            stats.repeated+=usize::from(multi);
            // Stable source order within a winding, then reverse leftovers.
            for (a,b) in [(0,2),(1,3),(0,3),(1,2)] {
                while head[a]!=NONE && head[b]!=NONE {
                    let (i,j)=(head[a] as usize,head[b] as usize);
                    if i==j {return Err("B6 self replacement");}
                    head[a]=links[i][0];
                    head[b]=links[j][1];
                    links[i][0]=j as u32;
                    links[j][1]=i as u32;
                    stats.pairs+=1;
                }
            }
            for (l,mut i) in head.into_iter().enumerate() {
                while i!=NONE {
                    let slot=&mut links[i as usize][l/2];
                    i=*slot;
                    *slot=NONE;
                }
            }
        }
        let size=CELL*f64::from(table.groups[g][4]);
        let mut cells=Map::<([i32;3],u8),usize>::default();
        let mut bins=Vec::<Bin>::new();
        let start=stats.pieces;
        for tag in list {
            let i=(tag/2) as usize;
            let k=(tag&1) as usize;
            if links[i][k]!=NONE {continue;}
            let f=&faces[i];
            let material=vertices[indices[f.slot*3] as usize*STRIDE+15];
            let before=stats.pieces;
            parts(f,size,|cell,mass| {
                stats.pieces+=1;
                if stats.pieces-start>MAX_GROUP_PIECES || stats.pieces>MAX_PAGE_PIECES {
                    return Err("B6 area partition budget");
                }
                let b=*cells.entry((cell,material)).or_insert_with(|| {
                    bins.push(Bin::default());
                    bins.len()-1
                });
                bins[b].side[k].push(Piece{face:i as u32,mass,demand:0.,given:0.});
                Ok(())
            })?;
            stats.peak_fan=stats.peak_fan.max(stats.pieces-before);
        }
        stats.max_group_pieces=stats.max_group_pieces.max(stats.pieces-start);
        for bin in &mut bins {bin.settle(&normals,&mut kept,&mut stats)?;}
    }
    drop(normals);
    // Collapse each run of exact twins onto its two changing endpoints.
    // Both sides of any interior switch get the very same record, including
    // when the 15% reach of a different outer group overlaps that switch.
    let mut out=vec![Control{side:[0;2],share:[63;2]};n];
    let mut visited=0;
    for i in 0..n {
        if links[i][1]!=NONE {continue;}
        let mut end=i;
        let mut len=1;
        while links[end][0]!=NONE {
            end=links[end][0] as usize;
            len+=1;
            if len>n {return Err("B6 common chain cycle");}
        }
        stats.chain=stats.chain.max(len);
        let mut row=Control{side:[0;2],share:[63;2]};
        for (k,x) in [end,i].into_iter().enumerate() {
            let g=faces[x].side[k];
            if g==0 {continue;}
            let ratio=kept[x][k]/faces[x].light;
            if !ratio.is_finite() || !(0.0..=1.00000001).contains(&ratio) {
                return Err("B6 common share");
            }
            let level=(ratio*63.).round().clamp(0.,63.) as u8;
            if level<63 {row.side[k]=g;row.share[k]=level;}
        }
        let mut j=i;
        loop {
            out[j]=row;
            visited+=1;
            if row.side!=[0;2] {stats.partial+=1;}
            if links[j][0]==NONE {break;}
            j=links[j][0] as usize;
        }
    }
    if visited!=n {return Err("B6 unbound common component");}
    Ok((out,stats))
}
