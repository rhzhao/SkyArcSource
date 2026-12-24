fn main() {
    use std::io::Write;
    let n = sky_world::relief::NODES;
    let mut out = std::io::BufWriter::new(std::fs::File::create(std::env::args().nth(1).unwrap()).unwrap());
    for h in sky_world::relief::grid() { out.write_all(&h.to_le_bytes()).unwrap(); }
    let mut out = std::io::BufWriter::new(std::fs::File::create(std::env::args().nth(2).unwrap()).unwrap());
    for j in 0..n {
        for i in 0..n {
            let (x, z) = ((i * 16) as f64 - 24576., (j * 16) as f64 - 24576.);
            out.write_all(&(sky_world::water(x, z) as f32).to_le_bytes()).unwrap();
        }
    }
}
