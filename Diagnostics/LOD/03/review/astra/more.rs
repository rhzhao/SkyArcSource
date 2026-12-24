 // Compare the multiset of all oriented triangles, including duplicate positions.
 let mut dictionary=std::collections::HashMap::new();
 let canon:Vec<u32>=(0..nv+more).map(|i|{
 let a=if i<nv{xyz(&raw,20+44*i)}else{xyz(&ex,(i-nv)*stride)};
 let next=dictionary.len() as u32;*dictionary.entry(a.map(|x|(x+0.).to_bits())).or_insert(next)}).collect();
 drop(dictionary);
 let key=|f:&[u32]|[0,1,2].map(|k|canon[f[k]as usize]);
 let mut reference:Vec<_>=orig.chunks_exact(3).map(key).collect();
 let mut fine=Vec::new();
 for b in &p.batches{if b.down==NONE{let [l,h]=p.triangles(b.first,b.first+b.n);fine.extend(ix[l as usize*3..h as usize*3].chunks_exact(3).map(key));}}
 reference.sort_unstable();fine.sort_unstable();assert!(reference==fine);
 if page==3{
 let mut bad=Sealed::parse(file.bytes.clone()).unwrap();
 let beyond=(nv+more).div_ceil(SAMPLE);
 bad.bytes[24..28].copy_from_slice(&((beyond+1)as u32).to_le_bytes());
 let bad=Sealed::parse(bad.bytes).unwrap();assert!(bad.matches(page,v,orig));
 let seen=std::cell::Cell::new(0);
 let _=bad.unpack(|k|{seen.set(k);if k<nv{xyz(&raw,20+k*44)}else{[f32::NAN;3]}},&mut ex,&mut ix);
 println!("guarded probe nv {nv} more {more} ns {ns} requested {} byte_limit {} offset {}",seen.get(),(nv+more)*stride,seen.get()*stride);
 for cut in [0,55,56,file.bytes.len()/2,file.bytes.len()-1]{let ok=Sealed::parse(file.bytes[..cut].to_vec()).is_some_and(|f|f.unpack(|k|xyz(&raw,20+k*44),&mut ex,&mut ix).is_some());println!("length {cut} / {} accepted {ok}",file.bytes.len());}
 }
