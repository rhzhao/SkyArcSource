# Room exactly as in review6, the order of Page::new / Page::at around it.
S=/Volumes/SkyArcStorage/Diagnostics/LOD/02/review6/engine/lod01_gpu.rs; O=$L/tmp/room.rs
{ echo 'use std::sync::{Mutex, mpsc};'; sed -n '/^pub(super) struct Room/,/^}/p' $S | sed 's/pub(super) //'; cat <<'R'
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
R
} > $O; rustc --edition 2021 -O -o $L/tmp/room $O 2>&1 | grep -E "^error" -A5; $L/tmp/room
