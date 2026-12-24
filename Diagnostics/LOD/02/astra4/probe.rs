use std::sync::Mutex;
#[path="src/footprint.rs"] mod footprint;
struct Room(Mutex<Vec<[u64; 2]>>);
impl Room {
    pub fn new(from: u64, to: u64) -> Self {
        Self(Mutex::new(vec![[from, to]]))
    }
    /// First of `n` numbers in a row, from the first run that has them.
    pub fn take(&self, n: u64) -> Option<u64> {
        let mut runs = self.0.lock().unwrap();
        let k = runs.iter().position(|r| r[1] - r[0] >= n)?;
        let first = runs[k][0];
        runs[k][0] += n;
        if runs[k][0] == runs[k][1] {
            runs.remove(k);
        }
        Some(first)
    }
    /// Only when no frame in flight reads them any more.
    pub fn give(&self, first: u64, n: u64) {
        if n == 0 {
            return;
        }
        let mut runs = self.0.lock().unwrap();
        let k = runs.partition_point(|r| r[0] < first);
        runs.insert(k, [first, first + n]);
        for k in [k + 1, k] {
            if k > 0 && k < runs.len() && runs[k - 1][1] >= runs[k][0] {
                assert!(runs[k - 1][1] == runs[k][0], "given back twice");
                runs[k - 1][1] = runs[k][1];
                runs.remove(k);
            }
        }
    }
}
fn main(){
let r=Room::new(1,101); let i=Room::new(0,10);i.take(10).unwrap();
for _ in 0..10{r.take(10).unwrap(); assert_eq!(i.take(3),None);}
println!("after failures groups={:?}, empty indices={:?}",r.take(1),i.take(0));
for (lo,hi) in [(930000,1080000),(850000,1200000),(700000,1400000)]{
let mut g=footprint::Governor::new(1e6,[0.5,2.]);let mut q=[1f32;3];let mut turns=0;
for k in 0..6000{let t=g.update(if q[0]>1.1{lo}else{hi});if k>=3000 && (q[2]>1.1)!=(t>1.1){turns+=1;}q=[q[1],q[2],t];}
println!("{lo} {hi} turns={turns} tau={}",q[2]);}
let mut g=footprint::Governor::new(1e6,[0.5,2.]);let mut t=1f32;
for x in [1080000,930000].repeat(100){t=g.update(x);}
println!("start {t}");for _ in 0..10000{t=g.update((1.8e6/t) as u64);}
println!("end {t} load {}",1.8e6/t);
}
