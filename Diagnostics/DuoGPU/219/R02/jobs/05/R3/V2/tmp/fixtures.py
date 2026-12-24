from pathlib import Path
p=Path('fixture.rs')
s=p.read_text().replace('Frozen 01 and 08','Frozen 01, 02 short page and 08')
s=s.replace('mod indirect;', 'mod blocks219;\nmod indirect;')
s=s.replace('        pub generation: u64,','        pub generation: u64,\n        main:u32,').replace('fn main_index_bytes219(&self) -> u32 {\n            4','fn main_index_bytes219(&self) -> u32 {\n            self.main')
s=s.replace('                generation: generation219,','                generation: generation219,\n                main:if m.vertices.len()<=65536 {2}else{4},')
s=s.replace('    let data = std::fs::read(&file).unwrap();','''    let page_id = match file.as_str() {"01.bin"=>1,"02.bin"=>3,"08.bin"=>22,_=>unreachable!()};
    let data=std::fs::read(&file).unwrap();''')
s=s.replace('    let v1 = v219::Page::build(&m.vertices, &m.indices, &tiles, 7, false, water).unwrap();','''    let short=nv<=65536;
    assert_eq!(short,page_id==3);
    let width=if short{2}else{4};
    if short {
        assert_eq!((nv,ni),(51762,59772));
        let odd:Vec<_>=tiles.iter().filter_map(|t|(t.far.start%2!=0).then_some(t.far.start)).collect();
        assert_eq!(odd,[44313,48639]);
    }
    let v1 = v219::Page::build(&m.vertices, &m.indices, &tiles, 7, short, water).unwrap();
    let mut logical=Vec::new();''').replace('ni, 7, 4, [u64::from(nv) * 24, u64::from(ni) * 4]', 'ni, 7, width, [u64::from(nv) * 24, u64::from(ni) * u64::from(width)]').replace('ni, 8, 4, [u64::from(nv) * 24, u64::from(ni) * 4]', 'ni, 8, width, [u64::from(nv) * 24, u64::from(ni) * u64::from(width)]')
s=s.replace('        8,\n        &tiles,','        page_id,\n        &tiles,')
s=s.replace('assert_eq!(q.opaque_static, expected && !veto);','''assert_eq!(q.opaque_static, expected && !veto && !short);
            logical.push(blocks219::Run{ix:r.first..r.first+r.count,parent:r.tile,bounds:r.bounds,retain:veto||!expected});
            if short {
                let input=math::Layout::new([1536,1081]).unwrap().project(&[0.;16],&[0.;4],q);
                assert_eq!(input,[0,0,0,0,0,0,0,2]);
                let stamp=[7,1,1,2];
                let row=math::Row{stamp,meta:[count,0,2,0],z:[0.;4]};
                assert!(math::validate(&row,&input,stamp,count));
                let original=indirect::full(r.first,r.count);
                assert!(indirect::verify(stamp,stamp,count,row.meta,row.z,false,original,original,original,0,0).is_ok());
                let mut bad=original; bad[0]=0;
                assert!(indirect::verify(stamp,stamp,count,row.meta,row.z,false,original,original,bad,0,0).is_err());
            }''')
s=s.replace('R2 slots, old materials on R2','R3 slots, old materials on R3').replace('    // Replace one material', '''    {
        use blocks219::*;
        let parents:Vec<_>=tiles.iter().map(|t|t.far.clone()).collect();
        let content=data.iter().fold(0xcbf29ce484222325u64,|h,&b|(h^u64::from(b)).wrapping_mul(1099511628211));
        let key=Key{page:page_id as u32,generation:7,content,vertices:nv,widths:[width,4]};
        let table=Table::build(key,&parents,&m.indices,&logical,|i|{
            let v=m.vertices.get(i as usize)?;
            Some((v.p,math::target(v.part,v.paint[3]) && v.p[1]>water(v.p[0],v.p[2])))
        }).unwrap();
        // Real geometry and index order, synthetic view and injected zero
        // counts solely for measuring the model's topology ceiling.
        let stamp=[2,3,4,5];
        let samples:Vec<_>=logical.iter().enumerate().map(|(slot,r)|Sample{
            key,stamp,slot,ix:r.ix.clone(),count:0
        }).collect();
        let selected=vec![true;parents.len()];
        let f=Frame{key,stamp,vp:[1.,0.,0.,0.,0.,1.,0.,0.,0.,0.,0.,1.,0.,0.,1.,0.],
            origin:[32000.,0.,-13000.,0.],selected:&selected,controls:[1,2],samples:&samples};
        let all=table.monitor(&f,true).unwrap();
        assert_eq!((all.marked_blocks,all.marked_triangles),(0,0));
        let r=table.monitor(&f,false).unwrap();
        assert_eq!(r.references,ni);
        assert_eq!(r.tested,logical.len());
        assert_eq!(r.selected_triangles,ni/3);
        assert!(r.marked_triangles<=tris);
        println!("blocks page {page_id} synthetic view/zero samples: {} refs, {} links, {} blocks, {} cross-run, {} bytes mask, {} marked blocks, {} marked triangles",r.references,r.links,r.blocks,r.multi_run_blocks,r.mask_bytes,r.marked_blocks,r.marked_triangles);
        if short {
            assert_eq!((trusted,r.marked_triangles,r.marked_blocks),(0,0,0));
            return;
        }
    }
    // Replace one material''')
p.write_text(s)
p=Path('check.py')
s=p.read_text().replace("    packets=['atlas150/01','atlas154/08']",'''    subprocess.run([RUST/'rustc','--edition=2021','--test',J/'block_test.rs','-o',out/'block_tests'],check=True)
    subprocess.run([out/'block_tests','--test-threads=1'],check=True)
    (out/'blocks219.rs').write_bytes((J/'blocks219.rs').read_bytes())
    packets=['atlas150/01','atlas150/02','atlas154/08']''')
s=s.replace("        (out/(packet.stem+'.bin')).write_bytes(zlib.decompress(packet.read_bytes()))",'''        data=zlib.decompress(packet.read_bytes())
        if name=='atlas150/02':
            # Mesh::append_city flushes BEFORE a face when nv>=1_000_000.
            import struct
            faces,nv,ni=struct.unpack_from('<III',data,8)
            start,points,indices,consumed=20,0,0,0
            while points<1_000_000:
                count,detail,mat=data[start:start+3]
                assert count in (3,4) and detail<=3
                start+=6+count*12+(12 if 24<=mat<=27 else 0)
                points+=count
                indices+=3*(count-2)
                consumed+=1
            assert (points,indices)==(1_000_000,1492548)
            data=data[:8]+struct.pack('<III',faces-consumed,nv-points,ni-indices)+data[start:]
        (out/(packet.stem+'.bin')).write_bytes(data)''')
p.write_text(s)
