include!("frozen.rs");
fn main() {
    for pack in PACKS {
        let bytes=std::fs::read(pack).unwrap();
        append_city(&mut Mesh::default(),true,&bytes,Some(&mut |m| {
            let mut hist=std::collections::BTreeMap::new();
            for t in m.indices.chunks_exact(3) {
                let k=m.vertices[t[0] as usize].paint[3] as i8;
                *hist.entry(k).or_insert(0u32)+=1;
            }
            println!("{} {} {} {} {:?}",pack.split('/').last().unwrap(),m.vertices.len(), m.indices.len()/3,m.scenery.len(),hist);
        }));
    }
}
