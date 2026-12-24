"""Diagnostic-only, fail the Arc49 BLAS at build-time selection on request."""
from pathlib import Path
import os
root=Path(os.environ['D'])/'stock/fleetfix/inject'
assert Path.cwd()==root and (root/'.fleetfix-applied').is_file()
base=root/'graphics/src/apple'
def change(fname,old,new):
    f=base/fname
    text=f.read_text()
    assert text.count(old)==1,old
    f.write_text(text.replace(old,new))
change('trace.rs','proxies.iter().map(|proxy| Vehicle::new(d, q, gate, proxy)),','''proxies.iter().enumerate().map(|(i,proxy)| {
                if i==1 && std::env::var_os("M217_FAIL49").is_some() {
                    Err("217 injected failure for reserve 49".to_string())
                } else {Vehicle::new(d, q, gate, proxy)}
            }),''')
change('scene.rs','        let pipes = hardware.map_or(&self.raster, |(p, _)| p);','''        if session.is_some() {
            let failed = std::env::var_os("M217_FAIL49").is_some();
            assert_eq!(hardware.is_some(), !(failed && arc49));
            eprintln!("217 {} quad={} arc49={} hardware={}", if measured {"frame"} else {"warm"},quad,arc49,hardware.is_some());
        }
        let pipes = hardware.map_or(&self.raster, |(p, _)| p);''')
change('review_conditions.rs','        let flight = Session::new(14,true);','''        let failed=std::env::var_os("M217_FAIL49").is_some();
        assert!(scene.supports_rt_for(false,false) && scene.supports_rt_for(true,false));
        assert_eq!(scene.supports_rt_for(false,true),!failed);''')
change('review_conditions.rs','            let mut pose = flight.sample();','''            let model=[0,1,1,2,0,1,2,0][i];
            let flight = if model==2 {Session::quadcopter(1)} else {
                Session::for_jet(14,true,sky_sim::Profile::Arcade,model==1)
            };
            assert_eq!(flight.is_arc49(),model==1);
            assert_eq!(flight.is_quad(),model==2);
            let mut pose = flight.sample();''')

change('review_conditions.rs','                    scene.encode(&d,cmd,&targets,&v,Some(&flight),true);','''                    eprintln!("217 sample L{:02}-{frame}",i+1);
                    scene.encode(&d,cmd,&targets,&v,Some(&flight),true);''')
