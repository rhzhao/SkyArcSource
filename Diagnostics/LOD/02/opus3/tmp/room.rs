use std::sync::{Mutex, mpsc};
struct Room(Mutex<Vec<[u64; 2]>>);
impl Room {
    pub fn new(from: u64, to: u64) -> Self {
        Self(Mutex::new(vec![[from, to]]))
    }
    /// First of `n` numbers in a row, from the first run that has them.
    pub fn take(&self, n: u64) -> Option<u64> {
        if n == 0 {
            return Some(0); // a page may have lost everything
        }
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
fn page(group: &Room, room: &Room, g: u64, ix: u64, metal: bool) -> Option<(u64, u64)> {
    let first = group.take(g)?;
    let p = (|| { if !metal { return None } Some((first, room.take(ix)?)) })();
    if p.is_none() { group.give(first, g) }
    p
}
fn main() {
    let (group, room) = (Room::new(1, 101), Room::new(0, 90));
    let a = page(&group, &room, 10, 90, true).unwrap();
    for _ in 0..1000 { assert!(page(&group, &room, 10, 30, true).is_none()); assert!(page(&group, &room, 7, 0, false).is_none()); }
    assert_eq!(*group.0.lock().unwrap(), vec![[11, 101]]);
    assert_eq!(page(&group, &room, 0, 0, true), Some((0, 0)));
    group.give(0, 0); room.give(0, 0); group.give(a.0, 10); room.give(a.1, 90);
    assert_eq!((group.0.lock().unwrap().clone(), room.0.lock().unwrap().clone()), (vec![[1, 101]], vec![[0, 90]]));
    // From four threads at once, half of them failing.
    std::thread::scope(|s| for t in 0..4u64 { let (g, r) = (&group, &room); s.spawn(move || for k in 0..50_000u64 {
        let (n, m) = (k % 7, (k * 13 + t) % 40); if let Some((a, b)) = page(g, r, n, m, k % 3 > 0) { g.give(a, n); r.give(b, m); } }); });
    assert_eq!((group.0.lock().unwrap().clone(), room.0.lock().unwrap().clone()), (vec![[1, 101]], vec![[0, 90]]));
    // One lane dies: what the others sent arrives first, then the debt shows.
    let (tx, rx) = mpsc::channel(); let x = tx.clone();
    let _ = std::thread::spawn(move || { let _x = x; std::panic::resume_unwind(Box::new(0)) }).join();
    tx.send(1).unwrap(); drop(tx);
    assert_eq!(rx.try_recv(), Ok(1)); assert_eq!(rx.try_recv(), Err(mpsc::TryRecvError::Disconnected));
    println!("ROOM ok");
}
