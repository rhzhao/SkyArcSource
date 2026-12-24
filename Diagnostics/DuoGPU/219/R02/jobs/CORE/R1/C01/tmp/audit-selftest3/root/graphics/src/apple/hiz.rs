static KEEP: OnceLock<Buffer> = OnceLock::new();
let t = d.new_texture(&desc);
let b = shared(d, n).unwrap();
e.set_vertex_buffer(0, Some(&b), 0);
