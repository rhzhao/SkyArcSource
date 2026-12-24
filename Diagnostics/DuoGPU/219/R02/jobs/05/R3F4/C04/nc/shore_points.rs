// Prints f32 bits of C04 shore() (R3 formula) at points read from stdin
// ("x z" f32 bit patterns in hex), using the frozen-asset sky_world shim.
use std::io::BufRead;
fn shore_line(stage: Option<f64>) -> f32 {
    (stage.unwrap_or(0.).max(0.) as f32 + 1.).max(1.)
}
fn main() {
    for line in std::io::stdin().lock().lines() {
        let line = line.unwrap();
        let mut it = line.split_whitespace();
        let x = f32::from_bits(u32::from_str_radix(it.next().unwrap(), 16).unwrap());
        let z = f32::from_bits(u32::from_str_radix(it.next().unwrap(), 16).unwrap());
        let s = sky_world::kovik::stage(f64::from(x), f64::from(z));
        println!("{:08x} {:08x} {:08x}", x.to_bits(), z.to_bits(), shore_line(s).to_bits());
    }
}
