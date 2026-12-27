//! Host tool. No network, device or renderer needed.
fn main() -> Result<(), String> {
    let dst = std::env::args_os()
        .nth(1)
        .ok_or("usage: a1-bake <new-folder>")?;
    sky_arc::apple::bake294(std::path::Path::new(&dst))
}
