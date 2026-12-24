fn main(){
 let path=std::env::args().nth(1).unwrap();
 let src=std::fs::read_to_string(&path).unwrap();
 let m=match naga::front::wgsl::parse_str(&src){Ok(m)=>m,Err(e)=>{eprintln!("{}",e.emit_to_string(&src));std::process::exit(1)}};
 let mut v=naga::valid::Validator::new(naga::valid::ValidationFlags::all(),naga::valid::Capabilities::all());
 match v.validate(&m){Ok(_)=>println!("OK {} fns {} entries",m.functions.len(),m.entry_points.len()),Err(e)=>{eprintln!("{}",e.emit_to_string(&src));std::process::exit(2)}}
}
