fn record<T:bytemuck::Pod>(slice:&[u8])->T {
    assert_eq!(slice.len(),std::mem::size_of::<T>());
    // SAFETY: Pod accepts any bit pattern, length was checked and no alignment is assumed.
    unsafe{std::ptr::read_unaligned(slice.as_ptr().cast::<T>())}
}
// Rebuild only static asset buffers and submit sparse CPU intersections.
// Omit runtime color and lighting, stream counts, site metadata, dynamic deformation, and culling state.
fn page_zero()->Mesh{
    let mut m=Mesh::default();
    eastern_water(&mut m);
    kovik_water(&mut m);
    skerries::canyon(&mut m);
    let sector=m.indices.len();
    lake(&mut m);
    m.sector(sector,None,0.);
    let start=m.indices.len();
    m.airfield(&mut Dice(7));
    m.fleet();
    m.lodge();
    m.canoes();
    m.skerries();
    coral::shoal(&mut m);
    let bytes=std::fs::read(FUSED).unwrap();
    let mut region=Pack::open(&bytes);
    let offset=m.vertices.len() as u32;
    let old=m.indices.len();
    region.append(&mut m.vertices);
    region.append(&mut m.indices);
    for i in &mut m.indices[old..]{*i+=offset;}
    m.cluster(start);
    harbour::populate(&mut m);
    m
}
fn traffic(f:&mut Frame,o:&mut Stream,stat:&mut BufWriter<File>){
    let mut data=std::fs::read(CARS).unwrap();
    let take=|v:&mut &[u8]| -> usize{let x=u32::from_le_bytes(v[0..4].try_into().unwrap());*v=&v[4..];x as usize};
    let mut inp=data.as_slice();
    assert_eq!(take(&mut inp),0x31524143);
    let nr=take(&mut inp);
    let nm=take(&mut inp);
    let _n=take(&mut inp);
    for _i in 0..nr {let a=take(&mut inp);inp=&inp[a*12..];}
    let mut models=BTreeMap::new();
    for _j in 0..nm{
        let b=take(&mut inp);
        let _c=take(&mut inp);
        let count=take(&mut inp);
        let nv=take(&mut inp);
        let ni=take(&mut inp);
        let mut vertices=Vec::with_capacity(nv);
        for _i in 0..nv {
            let p=record::<[f32;3]>(&inp[..12]);inp=&inp[40..];
            vertices.push(Vec3::from(p));
        }
        let nose=vertices.iter().map(|v|v.z).fold(0f32,f32::max);
        let ids:Vec<u32>=(0..ni).map(|_|take(&mut inp)as u32).collect();
        inp=&inp[count*28..];
        assert!(models.insert(nose.to_bits(),(b,vertices,ids)).is_none());
    }
    assert!(inp.is_empty()&&models.len()==12);
    let poses=std::fs::read(format!("{}/{}-0003-traffic.bin",DATA,f.s)).unwrap();
    assert_eq!(poses.len()%44,0);
    let mut last=0;
    for (k,bytes) in poses.chunks_exact(44).enumerate(){
        let rec=record::<[f32;11]>(bytes);
        let anchor=Vec3::new(rec[0],rec[1],rec[2])-f.v.p;
        let q=Vec3::new(rec[3],rec[4],rec[5]);
        let w=rec[6];
        let (batch,local,ids)=&models[&rec[10].to_bits()];
        assert!(*batch>=last);last=*batch;
        let d=anchor.distance(f.v.eye);
        let a=((d-1100.)/250.).clamp(0.,1.);
        let scale=1.-a*a*(3.-2.*a);
        let xyz:Vec<_>=local.iter().map(|&v|anchor+(v+2.*q.cross(q.cross(v)+w*v))*scale).collect();
        let before=f.covered;
        for (i,tri)in ids.chunks_exact(3).enumerate(){
            let idx=[tri[0],tri[1],tri[2]];
            f.tri(o,"car",*batch,k,3*i,-1,idx,idx.map(|j|xyz[j as usize]),true);
        }
        writeln!(stat,"{},{k},{batch},{d},{scale},{},{}",f.s,ids.len()/3,f.covered-before).unwrap();
    }
    data.clear();
}
pub fn run(){
    let mut ff=frames();
    let mut o=Stream::new("surface");
    let mut stat=csv_file("traffic_poses.csv","serial,pose0,batch,eye_m,scale,triangles,projected");
    let mut receipts=csv_file("more_bytes.csv","label,vbytes,vsha,ibytes,isha,indices,vertices");
    let mut cam=csv_file("camera_body.csv","serial,body_hex");
    let jet=decode(&std::fs::read(JET).unwrap());
    let mut outfit=decode(&std::fs::read(OUTFIT).unwrap());
    extra_lenses(&mut outfit);
    for (name,m) in [("jet0",&jet),("outfit",&outfit)] {
        writeln!(receipts,"{name},{},{},{},{}",stamp(&m.vertices),index_stamp(m),m.indices.len(),m.vertices.len()).unwrap();
    }
    for f in &mut ff{
        write!(cam,"{},",f.s).unwrap();
        for q in body(f).to_cols_array(){write!(cam,"{:08x}",q.to_bits()).unwrap();}
        writeln!(cam).unwrap();
        traffic(f,&mut o,&mut stat);
    }
    let m=page_zero();
    let v=m.vertices.iter().map(SurveyVertex::quantize).collect::<Vec<_>>();
    writeln!(receipts,"page0,{},{},{},{}",stamp(&v),index_stamp(&m),m.indices.len(),m.vertices.len()).unwrap();
    let mut log=csv_file("page0.csv","serial,sectors,visible,triangles,projected");
    for f in &mut ff {
        let mut draw=0;
        let old=f.covered;
        let first=f.drawn;
        for (k,t) in m.scenery.iter().enumerate(){
            let rel=t.center-f.v.p;
            if !f.v.clip.iter().all(|p|p.dot(rel.extend(1.))>=-t.radius){continue;}
            if t.center.distance_squared(f.v.p+f.v.eye)>(t.reach+t.radius).powi(2){continue;}
            draw+=1;
            for i in (t.far.start as usize..t.far.end as usize).step_by(3){
                let ids=[m.indices[i],m.indices[i+1],m.indices[i+2]];
                let root=m.vertices[ids[0]as usize];
                let kind=if root.part==7.{"town_water"}else if root.part>=10. &&root.part<70.{"town_bind"}else{"town"};
                let xyz=ids.map(|j|Vec3::from(v[j as usize].xyz));
                f.tri(&mut o,kind,0,k,i,root.paint[3]as i32,ids,xyz,false);
            }
        }
        writeln!(log,"{},{},{},{},{}",f.s,m.scenery.len(),draw,f.drawn-first,f.covered-old).unwrap();
    }
    o.finish()
}
