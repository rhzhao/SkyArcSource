static KEEP: OnceLock<
    Buffer,
> = OnceLock::new();
#[cfg(any(target_os = "ios", test))]
fn build() {
    let raw: *mut Object = msg_send![d, newBufferWithLength:n options:o];
    let t = allocate_texture(d, &td).unwrap();
    let s = Scaler::new(d, a, b);
    e.set_vertex_buffer(0, Some(&b), 0);
}
