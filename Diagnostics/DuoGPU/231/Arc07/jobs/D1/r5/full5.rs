// Whole-camera facade raster. No shading, non-facade rejection, or attachment input.
// Mark later submissions on an exact depth tie. Flags use a separate lane from the receiver key.
struct Plan {
    frame: Frame,
    last: Vec<[u32;4]>,
}
fn emit(frame: &mut Plan, key:u32, a:DVec3, b:DVec3, c:DVec3) {
    let lo=a.min(b).min(c);
    let hi=a.max(b).max(c);
    let x0=(lo.x-0.503).ceil().max(0.) as usize;
    let y0=(lo.y-0.503).ceil().max(0.) as usize;
    let x1=(hi.x-0.497).floor().min((W-1)as f64)as isize;
    let y1=(hi.y-0.497).floor().min((H-1)as f64)as isize;
    if x0 as isize>x1||y0 as isize>y1{return}
    let exact=[a,b,c];
    let q=exact.map(snap_xy);
    for y in y0..=y1 as usize{
        for x in x0..=x1 as usize{
            let p=DVec3::new(x as f64+0.5,y as f64+0.5,0.);
            let dst=&mut frame.last[y*W+x];
            for (v,offset) in [(exact,0usize),(q,2usize)]{
                if let Some((d,_))=hit(p,v){
                    let z=d.to_bits();
                    assert!(z>0 && z<0x7f800000);
                    if offset==0{frame.frame.covered+=1;}
                    if z>=dst[offset+1]{dst[offset]=key;dst[offset+1]=z;}
                }
            }
        }
    }
}
pub fn run(){
    let mut groups=BTreeMap::<(usize,usize),Vec<(usize,usize)>>::new();
    for line in std::fs::read_to_string("expected_f.csv").unwrap().lines().skip(1){
        let t:Vec<usize>=line.split(',').map(|q|q.parse().unwrap()).collect();
        let seq=groups.entry((t[0],t[1])).or_default();
        assert!(t[1]>0 && t[1]<=22 && t[2]<t[3] && t[2]%3==0 && t[3]%3==0 && t[3]/3<=(1<<19));
        seq.push((t[2],t[3]));
    }
    let mut all:Vec<Frame>=frames();
    assert_eq!(all.len(),19);
    let mut census=csv_file("full_stats.csv","serial,triangles,fragments,positive_center,positive_snap,tag32,tag37,tag63,tag64,tag65,tag66,tag67");
    while !all.is_empty(){
        let mut batch:Vec<Plan>=all.drain(..all.len().min(4)).map(|frame|Plan{frame,last:vec![[0u32;4];W*H]}).collect();
        let mut page=0usize;
        for pack in PACKS{
            let bytes=std::fs::read(pack).unwrap();
            append_city(&mut Mesh::default(),true,&bytes,Some(&mut |m|{
                page+=1;
                for candidate in &mut batch{
                    if let Some(seq)=groups.get(&(candidate.frame.s,page)){
                        for &(b,e)in seq{
                            for i in (b..e).step_by(3){
                                candidate.frame.drawn+=1;
                                let v=[i,i+1,i+2].map(|j|m.vertices[m.indices[j] as usize]);
                                let mat=v[0].paint[3] as u32;
                                assert!(mat<127 && v.iter().all(|c|c.paint[3]==mat as f32));
                                let id=(mat<<24)|((page as u32)<<19)|(i as u32/3);
                                let p=clip(v.map(|c|(candidate.frame.vp*(Vec3::from(c.p)-candidate.frame.v.p).extend(1.)).as_dvec4()));
                                if p.kind<2{continue}
                                for b0 in 2..p.len{emit(candidate,id,p.v[0],p.v[b0-1],p.v[b0]);}
                            }
                        }
                    }
                }
            }));
        }
        assert_eq!(page,22);
        for candidate in batch{
            let sn=candidate.frame.s;
            let file=File::create_new(format!("whole-{sn}.z")).unwrap();
            let mut out=flate2::write::ZlibEncoder::new(BufWriter::new(file),flate2::Compression::fast());
            let mut bins=[0usize;128];
            let (mut nz,mut ns)=(0,0);
            let mut bytes=Vec::with_capacity(W*16);
            for row in candidate.last.chunks_exact(W){
                bytes.clear();
                for pixel in row{
                    if pixel[0]!=0{nz+=1;bins[(pixel[0]>>24)as usize]+=1}
                    if pixel[2]!=0{ns+=1}
                    for d in pixel{bytes.extend(d.to_le_bytes())}
                }
                out.write_all(&bytes).unwrap();
            }
            out.finish().unwrap().flush().unwrap();
            writeln!(census,"{sn},{},{},{nz},{ns},{},{},{},{},{},{},{}",candidate.frame.drawn,candidate.frame.covered,bins[32],bins[37],bins[63],bins[64],bins[65],bins[66],bins[67]).unwrap();
        }
    }
}
