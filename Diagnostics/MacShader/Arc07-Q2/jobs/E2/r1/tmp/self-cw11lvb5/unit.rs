
fn sequence_ok(points:&[usize],warm:usize,reps:usize)->bool {
    warm==0 && reps==1 && points.len()>=2 && points.windows(2).all(|w|w[0].checked_add(1)==Some(w[1]))
}
#[test]
fn sequence_gate(){
    assert!(sequence_ok(&[211,212,213],0,1) && sequence_ok(&(1..=690).collect::<Vec<_>>(),0,1));
    for bad in [&[][..],&[211],&[211,213],&[212,211],&[211,211],&[211,212,214],&[usize::MAX,0]] {
        assert!(!sequence_ok(bad,0,1),"{bad:?}");
    }
    for (warm,reps) in [(1,1),(4,1),(0,0),(0,2)] {assert!(!sequence_ok(&[211,212],warm,reps));}
}

fn main(){}
