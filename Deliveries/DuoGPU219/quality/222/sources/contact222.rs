//! CPU contact-height estimate for specific camera rays. No GPU state.
use std::io::{BufRead,stdin};
fn main(){
    for line in stdin().lock().lines(){
        let line=line.unwrap();
        let p:Vec<f64>=line.split_whitespace().map(|x|x.parse().unwrap()).collect();
        assert!(p.len()==6 && p.iter().all(|x|x.is_finite()) && p[4] < 0.);
        let sample=|t:f64|{
            let (x,y,z)=(p[0]+p[3]*t,p[1]+p[4]*t,p[2]+p[5]*t);
            let g=sky_world::relief::surface(x,z);
            let w=sky_world::water(x,z);
            assert!(g.is_finite() && w.is_finite());
            (x,y,z,g,w,y-g.max(w))
        };
        let (mut lo,mut hi)=(0.,0.);
        while hi<1024. && sample(hi).5>0. { lo=hi; hi+=0.5; }
        if hi>=1024. {println!("unresolved");continue;}
        for _ in 0..22 { let mid=(lo+hi)/2.; if sample(mid).5>0. {lo=mid;} else {hi=mid;} }
        let (x,y,z,g,w,_)=sample(hi);
        println!("{x:.8} {y:.8} {z:.8} {g:.8} {w:.8}");
    }
}
