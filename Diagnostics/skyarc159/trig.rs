fn main() {for a in -100000..100000 {
    let x = a as f32 * 0.000001;
    let (s,c)=x.sin_cos();
    if s!=x.sin() || c!=x.cos(){println!("{x} {s} {c} {} {}", x.sin(), x.cos()); break;}
}}
