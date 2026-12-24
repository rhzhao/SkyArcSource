fn main(){
 for f in [3.8532f32.powf(-0.24812), 1.0f32-3.8532f32.powf(-0.24812), (28.0f32*(std::f32::consts::PI/180.)).sin(), (28.0f32*(std::f32::consts::PI/180.)).cos(), (42.0f32*(std::f32::consts::PI/180.)).cos(), (17.0f32*(std::f32::consts::PI/180.)/2.).sin()]{
  println!("{:#x} {}", f.to_bits(),f);
 }
}
