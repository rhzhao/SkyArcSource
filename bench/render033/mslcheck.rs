use metal::{Device,CompileOptions};
fn main() {
    let compiler = Device::system_default().expect("Apple Metal library compiler");
    let mut err=false;
    for p in std::env::args().skip(1) {
       let source = std::fs::read_to_string(&p).unwrap();
       let options = CompileOptions::new();
       match compiler.new_library_with_source(&source,&options) {
          Ok(lib) => println!("{p} compile ok {} entry points", lib.function_names().len()),
          Err(e) => {eprintln!("{p} compiler error {e}");err=true;}
       }
    }
    if err {std::process::exit(1);}
}
