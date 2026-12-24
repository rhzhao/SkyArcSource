use std::fs;
fn main() {
    fs::create_dir("data/isolate").unwrap();
    for i in 0..23 {
        let file = format!("page{i:02}.lod");
        let src = format!("data/orig/{file}");
        let dest = format!("data/isolate/{file}");
        if i != 1 {
            fs::copy(src, dest).unwrap();
            continue;
        }
        let mut b = fs::read(src).unwrap();
        let n = u32::from_le_bytes(b[8..12].try_into().unwrap()) as usize;
        let o = 40 + 72 * n;
        for j in [
            290649, 290662, 290684, 290691, 290709, 290974, 291031, 291036, 291037, 291039,
        ] {
            for a in b[o + j * 16..o + j * 16 + 12].chunks_exact_mut(4) {
                let v = u32::from_le_bytes(a.try_into().unwrap());
                let w = match v {
                    88253 => 88251,
                    88249 => 88247,
                    88233 => 88232,
                    88185 => 88183,
                    88177 => 88175,
                    _ => v,
                };
                a.copy_from_slice(&w.to_le_bytes());
            }
        }
        fs::write(dest, b).unwrap();
    }
}
