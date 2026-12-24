from pathlib import Path
p=Path('graphics/src/apple/scene.rs')
s=p.read_text()
def sub(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
sub('    pub(super) mist_test: MistTest,','''    pub(super) urban_arm:u8,
    pub(super) specialized: [Option<super::urban::City>;4],
    pub(super) mist_test: MistTest,''')
sub('            mist_test: MistTest::Normal,','''            urban_arm:b'A',
            specialized:Default::default(),
            mist_test: MistTest::Normal,''')
sub('    mut visible: impl FnMut(&\'a Tile) -> bool,','''    restrict:Option<(Vec3,&[Vec4;4])>,
    mut visible: impl FnMut(&'a Tile) -> bool,''')
sub("fn subset<'a>(",'''fn submit(m:&Geometry,e:&Encoder,ix:Range<u32>,restrict:Option<(Vec3,&[Vec4;4])>){
    if let (Some(f),Some((origin,sides)))=(&m.frustum,restrict){
        f.runs(ix,origin,sides,|ix|m.draw(e,ix));
    }else{m.draw(e,ix)}
}
fn subset<'a>(''')
sub('    flags: &[bool],','    flags: &[bool],\n    restrict:Option<(Vec3,&[Vec4;4])>,')
i=s.index("fn subset<'a>(");j=s.index("fn triangle(",i)
s=s[:i]+s[i:j].replace('m.draw(e, ix);','submit(m,e,ix,restrict);')+s[j:]
sub('        u.page = [7.3, 0., 0., 1.];','''        u.page = [7.3, 0., 0., 1.];
        let city=self.specialized[v.period as usize].as_ref().filter(|p|hardware.is_some() && !map && p.matches(&u));
        let main=city.filter(|_|b"FGS".contains(&self.urban_arm));
        let mirror=city.filter(|_|b"FGM".contains(&self.urban_arm));
        let restrict=b"BG".contains(&self.urban_arm) && !map;''')
sub('                subset(m, e, &m.scenery, |t| {','                subset(m, e, &m.scenery,None, |t| {')
sub('                    (&pipes.facade, &pipes.facade_mirror)','                    mirror.map_or((&pipes.facade, &pipes.facade_mirror), |p|(&p.reflected_facade,&p.clipped_facade))')
sub('                    (&pipes.town, &pipes.mirror_land)','                    mirror.map_or((&pipes.town, &pipes.mirror_land),|p|(&p.reflected_town,&p.clipped_town))')
sub('                    &m.above_water.scenery,','                    &m.above_water.scenery,\n                    restrict.then_some((s.p,&sides)),')
sub('                    flags,\n                    &pipes.ridge,','                    flags,None,\n                    &pipes.ridge,')
sub('            e.set_render_pipeline_state(if m.facade { &pipes.facade } else { &pipes.town });','''            e.set_render_pipeline_state(if m.facade { main.map_or(&pipes.facade,|p|&p.facade) } else { main.map_or(&pipes.town,|p|&p.town) });''')
sub('            subset(m, e, &m.scenery, |t| visible','            subset(m, e, &m.scenery,restrict.then_some((s.p,&clip)), |t| visible')
sub('        subset(&self.land, e, &self.land.scenery, |t|','        subset(&self.land, e, &self.land.scenery,None, |t|')
sub('        subset(&self.land, e, &self.land.tiles, |t|','        subset(&self.land, e, &self.land.tiles,None, |t|')
sub('        e.set_render_pipeline_state(&pipes.land);','        e.set_render_pipeline_state(main.map_or(&pipes.land,|p|&p.land));')
p.write_text(s)
p=Path('graphics/src/apple/review.rs')
s=p.read_text()
sub('        for period in 0..4 {\n            let selected', '''        let libs=variants.contains(['F','G','S','M']).then(||super::urban::Libraries::new(&d).unwrap());
        for period in 0..4 {
            let selected''')
sub('            for candidate in variants.chars() {','''            if let Some(lib)=&libs{
                scene.specialized[period]=Some(super::urban::City::build(&d,lib,super::urban::TIMES[period]).unwrap());
            }
            for candidate in variants.chars() {''')
sub('assert!("ANTCBHXZY".contains(candidate));','assert!("ANTCBHXZYFGSMU".contains(candidate));')
sub('let mut other = (candidate != \'A\' || mode == "time").then','let mut other = (!"FGSMU".contains(candidate) && (candidate != \'A\' || mode == "time")).then')
sub("let tag = if use_other { candidate } else { 'A' };","let tag = if use_other { candidate } else { 'A' };\n                                scene.urban_arm=if tag=='U'{b'B'}else if tag=='B'{b'A'}else{tag as u8};")
p.write_text(s)
