// Byte-for-byte CPU reconstruction of the inputs in immutable terrain buffers.
// Uses the OS SHA-256 routine only for comparing completed byte streams.
#[link(name="System")]
extern "C" {
    fn CC_SHA256(data:*const u8,n:u32,out:*mut u8)->*mut u8;
}
fn stamp<T: bytemuck::Pod>(v:&[T])->String {
    let n:u32=std::mem::size_of_val(v).try_into().unwrap();
    assert!(n>0);
    let mut h=[0u8;32];
    // SAFETY: Pod has no uninitialized padding. The slice is live for the whole call.
    let p=unsafe{CC_SHA256(v.as_ptr().cast::<u8>(),n,h.as_mut_ptr())};
    assert_eq!(p,h.as_mut_ptr());
    let s:String=h.into_iter().map(|b|format!("{b:02x}")).collect();
    format!("{n},{s}")
}
fn index_stamp(m:&Mesh)->String {
    if m.vertices.len()<=65536 {
        stamp(&m.indices.iter().map(|&i|u16::try_from(i).unwrap()).collect::<Vec<_>>())
    } else {stamp(&m.indices)}
}
pub fn run(){
    assert!(cfg!(target_endian="little"));
    assert_eq!(stamp(b"abc"),"3,ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    let mut log=csv_file("byte_check.csv","label,vbytes,vsha,ibytes,isha,indices,cut,glass,vertices");
    for line in std::fs::read_to_string("tile_ids.csv").unwrap().lines().skip(1){
        let id:usize=line.parse().unwrap();
        let m=detailed(id);
        let glass=m.vertices.iter().position(|v|v.part==2.).unwrap_or(m.vertices.len());
        writeln!(log,"{},{},{},{},{},{},{}",id,stamp(&m.vertices),index_stamp(&m),m.indices.len(),m.indices.len(),glass,m.vertices.len()).unwrap();
    }
    let mut m=coarse();
    let cut=m.indices.len();
    backdrop(&mut m);
    let vv=m.vertices.iter().map(SurveyVertex::quantize).collect::<Vec<_>>();
    writeln!(log,"land,{},{},{},{},0,{}",stamp(&vv),index_stamp(&m),m.indices.len(),cut,m.vertices.len()).unwrap();
    drop(m);
    drop(vv);
    let mut page=0;
    for pack in PACKS {
        let bytes=std::fs::read(pack).unwrap();
        append_city(&mut Mesh::default(),true,&bytes,Some(&mut |m|{
            page+=1;
            let vv=m.vertices.iter().map(FacadeVertex::encode).collect::<Vec<_>>();
            writeln!(log,"page{},{},{},{},0,0,{}",page,stamp(&vv),index_stamp(&m),m.indices.len(),m.vertices.len()).unwrap();
        }));
    }
    assert_eq!(page,22);
}
