from patchlib import change
change("src/world.rs","        self.canoes();\n","")
change("src/world.rs","    crate::harbour::populate(&mut m);",'''    // Keep wave-driven ranges out of both the static index permutation
    // and the buildings' stationary sun map. Colour and shadow now use
    // the same final indices, including on the non-RT path.
    let first = m.indices.len();
    m.canoes();
    m.sector(first, None, 0.25);
    crate::harbour::populate(&mut m);''')
v="src/world/vessels.rs"
change(v,'// Absolute bounds', '''// The last partial row of the atlas stays clear. Scissor each draw so
// even a vertex outside its declared sphere cannot touch another hull.
pub(crate) fn tile(slot: usize, count: usize) -> [u32; 3] {
    debug_assert!(slot < count);
    let n = columns(count);
    [(slot as u32 % n) * TILE, (slot as u32 / n) * TILE, TILE]
}

// Absolute bounds''')
change(v,'    let mut ceiling = 0_f32;', '    let mut sea_ceiling = 0_f32;')
change(v,'        ceiling = ceiling.max(ship.high.y);','''        if ship.waterline == 0. {
            sea_ceiling = sea_ceiling.max(ship.high.y);
        }''')
change(v,'    data[start][3] = ceiling;', '''    // Keep the sea and lake bands separate. A 738 m rental should not
    // turn on the atlas lookup on every hillside above the tallest mast.
    data[start][3] = sea_ceiling;''')
change(v,'    #[test]\n    fn harbour_indexes', '''    #[test]
    fn vessel_atlas_rows_are_disjoint_after_adding_lake() {
        let mut m = Mesh::default();
        m.canoes();
        crate::harbour::populate(&mut m);
        let n = m.vessels.len();
        let mut rects = std::collections::BTreeSet::new();
        let mut data = Vec::new();
        append(&mut data, &m.vessels, Bake::Survey);
        assert!(data[0][3] > 0. && data[0][3] < 60.);
        let grid = data[0][2] as usize;
        for (slot, v) in m.vessels.iter().enumerate() {
            let [x, y, w] = tile(slot,n);
            assert!(x+w <= side(n) && y+w <= side(n) && rects.insert([x,y]));
            if v.waterline == 0. {
                assert!(v.high.y <= data[0][3]);
            } else {
                assert_eq!(v.waterline, 738.);
                assert!(v.high.y < 743. && v.low.y > 733.);
            }
            for day in [true, false] {
                let light = Bake::Survey.direction(day);
                for &ix in &m.indices[v.indices.start as usize..v.indices.end as usize] {
                    let a = &m.vertices[ix as usize];
                    let p = Vec3::from(a.p);
                    for sign in [-1., 1.] {
                        let q = p + Vec3::Y * (sign * displacement(a));
                        let r = q - light * ((q.y - v.waterline + SEA).max(0.) / light.y);
                        let record = data[grid+cell(r.x)+SIDE*cell(r.z)];
                        assert!(data[record[0] as usize..record[1] as usize].iter()
                            .any(|e| e[0] as usize == slot));
                    }
                }
            }
        }
    }

    #[test]
    fn harbour_indexes''')
change("src/gpu.rs","                let slot = i as u32;\n                pass.draw_indexed(boat.",'''                let [x, y, w] = world::vessels::tile(i, self.vessels.len());
                pass.set_scissor_rect(x, y, w, w);
                let slot = i as u32;
                pass.draw_indexed(boat.''')
change("shaders/scene.wgsl","if header.x==0. || p.y>header.w || p.y< -4.","if header.x==0. || p.y< -4. || (p.y>header.w && abs(p.y-738.)>5.)")
change("shaders/scene.wgsl","if (afloat || s.part==90.","if (afloat || s.part==88. || s.part==90.")
