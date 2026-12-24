from pathlib import Path
r=Path('graphics/src/atlas.rs')
s=r.read_text()
t=s[s.index('fn atlas_review()'):s.index('// GPU-free checks of the C boundary')]
t=t.replace('fn atlas_review()', 'fn flight159()').replace('let scene = Renderer::atlas(&gpu, size, period);','''let scene=Renderer::for_period(&gpu,size,1,period);
 let flight=crate::session::Session::new(0,true);
 let start_id=std::env::var("INDEX").unwrap().parse::<u32>().unwrap();''')
t=t[:t.index('    for line')] + '''    for (i,camera) in [0_u8,7].into_iter().enumerate() {
 let n=start_id+i as u32;
 scene.prime_view(&gpu,&flight,camera);
 let mut enc = gpu.device.create_command_encoder(&Default::default());
 let view = target.create_view(&Default::default());
 scene.draw(&gpu,&mut enc,&view,&flight,Settings{camera,time_of_day:period,..Default::default()},None);
''' +t[t.index('        enc.copy_texture_to_buffer'):]
t=t.replace('v[0] as u32','n')
r.write_text(s+'\n#[cfg(test)]\n#[test]\n#[ignore]\n'+t)
