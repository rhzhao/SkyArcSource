fn shared(d: &D) -> B {
    let b = shared(d, n).unwrap();
    b
}
