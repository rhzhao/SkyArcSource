fn terrain_tiles() -> Vec<Tile> {
    use world::{SIDE,NODES,SPAN};
    let height=world::lighting::heights();
    let mut result=vec![];
    for j in 0..SIDE {
        for i in 0..SIDE {
            let x=i as f32*1024.-SPAN;
            let z=j as f32*1024.-SPAN;
            let mut high=-300.0_f32;
            let mut low=5000.0_f32;
            for row in 0..=64 {
                let offset=(j*64+row)*NODES+i*64;
                for &h in &height[offset..=offset+64] {
                    low=low.min(h);
                    high=high.max(h);
                }
            }
            if high < -9. { continue; }
            result.push(Tile{
                center:Vec3::new(x+512.,(high+low)*0.5,z+512.),
                radius:790.+(high-low)*0.5,reach:f32::INFINITY,id:j*SIDE+i,far:0..0,
            });
        }
    }
    result
}

fn residency(tiles:&[Tile], p:Vec3, v:Vec3, active:&mut std::collections::BTreeSet<usize>,
             costs:&mut [Option<u64>;TILE_COUNT]) -> (usize,u64) {
    let mut count=0;
    let mut charge=0;
    // Only settled Nora photos. No asynchronous jobs, memory failures, or
    // budget reduction. Fail if the frozen schedule cannot be reproduced.
    let future=p+v.clamp_length_max(430.)*1.15;
    for _ in 0..TILE_COUNT {
        let mut wanted=vec![];
        for t in tiles {
            let squared=(t.center-p).length_squared();
            if squared > (DETAIL+1000.).powi(2) { continue; }
            let dist=squared.sqrt();
            let ahead=(t.center-future).length();
            if dist<DETAIL+350. || ahead<DETAIL+450. ||
                (dist<DETAIL+810. && active.contains(&t.id)) {
                wanted.push((t.id,dist.min(ahead+0.17*dist)));
            }
        }
        wanted.sort_unstable_by(|a,b|a.1.total_cmp(&b.1));
        plan(&mut wanted,costs,LIMIT);
        let mut keep=[false;TILE_COUNT];
        for &(id,_) in &wanted {keep[id]=true;}
        active.retain(|id|keep[*id]);
        let mut bytes=active.iter().map(|&id|costs[id].unwrap()).sum::<u64>();
        for &(id,_) in &wanted {
            if active.contains(&id) { continue; }
            let needed=*costs[id].get_or_insert_with(|| {
                cost(&world::detailed_map(id,world::lighting::Bake::Survey,ATLAS))
            });
            if needed==0 || active.len()>=SLOTS || bytes+needed>LIMIT { continue; }
            active.insert(id);
            bytes+=needed;
            charge+=needed;
            count+=1;
        }
        if wanted.iter().all(|(id,_)|active.contains(id)) {return (count,charge);}
    }
    panic!("terrain budget failed to settle");
}
