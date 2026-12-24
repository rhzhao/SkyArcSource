use sky_arc::session::Session;
#[test]
fn rehearsal(){
 let mut s=Session::new(1,true);s.start_sortie();
 for i in 1..=21600 {
  s.tick(Default::default());
  let b=s.battle.as_ref().unwrap();
  let w=&b.snap;
  if [1560,1800,2160,6360,8500,21300].contains(&i) {println!("{i} {:?} agl {:.1} wind {:?} tracks {} wards {:?} burn {}",w.player().pose,s.cur().extra[7],w.wind,b.scope.tracks.len(),w.wards,w.burn.len());}
  for e in &w.events{if e.time==w.time {println!("{:.3} {:?} {:?} {}->{} {:?} at {:.2?} b{} energy {}",w.time,e.kind,e.weapon,e.source,e.target,e.part,e.p,e.building,e.energy)}}
  if i%120==0 {let sp=s.sample();let (eye,m)=sp.camera(1,0.,1.7);assert!(eye.is_finite() && m.is_finite())}
  if s.finished() {panic!("stopped at {} {:?}",i,s.cur().end)}
 }
 assert!(s.sortie_done());
}
