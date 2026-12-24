fn stop_and_fly(fly:bool)->Session{
 use sky_sim::PilotInput;
 let mut s=Session::new(2,true);
 for i in 0..120*60{
    s.tick(PilotInput{throttle_rate:if i>=470{-0.45}else{0.},wheel_brake:i>=470,air_brake:i>=470,..Default::default()});
    assert!(!s.finished());
    if s.parked(){break;}
 }
 assert!(s.parked());
 let fixed=s.sample().p;
 for _ in 0..120*120 {s.tick(Default::default());}
 assert_eq!(s.sample().p.x,fixed.x);assert_eq!(s.sample().p.z,fixed.z);
 if fly {
    s.throttle_target=Some(1.2);
    for _ in 0..120*50 {
       let f=s.cur();
       let pull=f.extra[6]>85. && f.extra[9]<0.14;
       s.tick(PilotInput{keys:[i8::from(pull),0,0],..Default::default()});
       assert!(!s.finished());
       if s.cur().extra[7]>30.{break;}
    }
    assert!(!s.parked() && s.cur().extra[7]>30.);
 }
 s
}
