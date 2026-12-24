fn shared(d: &D) -> B {
    let b = shared(d, n).unwrap();
    b
}
fn again(d: &D) -> B {
    let b = shared(d, n).unwrap();
    b
}
