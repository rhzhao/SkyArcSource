//! Build the Dusk main-view experiment only after city bounds, D7 and A3.
//! This reads the final receiver and current light. No auxiliary cache.
use std::borrow::Cow;
const DIAGNOSTIC: bool = false;
const HELPERS: &str = r###"// Dev 288, Dusk only. Uniforms are checked per draw after a reload.
// No cache or world snapshot is produced here.
fn f2e_main()->bool {
 return g.optics.x==1. && g.origin.w==0. && g.canopy_origin.z==0. &&
        g.flap.w==0. && g.seat.z>= -5. && g.sun.w>0. && g.sun.w<.5 &&
        g.sun.y>0. && g.sun.y<.5;
}
// Only diffuse materials whose existing path uses the architectural gate.
// No procedural panes, glass, metals with a glint, panel lights or rivers.
fn f2e_matte(s:Surface,n:vec3f)->bool {
 if dot(n,g.sun.xyz)<=0. {return false;}
 if s.part==1. {return n.y>=.7;}
 if s.part!=3.5 {return false;}
 let k=round(s.paint.w);
 return (k>=1. && k<=5. && abs(n.y)>=.58) ||
        (k>=6. && k<=7.) || k==11. || k==12. || k==14. || k==18. || k==19. ||
        (k>=22. && k<=28.) || k==34. || k==35. ||
        (k>=38. && k<=46.) || k==48. || k==50. || (k>=64. && k<=67.);
}
"###;
const EDITS: &[(&str,&str,&str)] = &[
(r###"hills"###,r###"hills_lit(s,city_shade(s.local,s.p,length(s.p-g.eye.xyz)),"###,r###"hills_lit(s,-1.,"###),
(r###"landscape"###,r###"return hills_lit(s,city_shade(p,s.p,dist),footprint,no_share());"###,r###"return hills_lit(s,-1.,footprint,no_share());"###),
(r###"hills_lit"###,r###" var hull=1.;
 if !nosun && p.y>= -4. && (p.y<60. || abs(p.y-738.)<5.) {"###,r###" // A negative city factor denotes an unqueried, unblended receiver.
 let f2e_test=city<0. && !airport && f2e_main();
 let f2e_full=f2e_test && ridge_shadow>=1.;
 let f2e_skip=F2E_ACTIVE && f2e_full;
 
 
 
 var hull=1.;
 if !nosun && !f2e_skip && p.y>= -4. && (p.y<60. || abs(p.y-738.)<5.) {"###),
(r###"hills_lit"###,r###"    var open=share.open;
    if open<0. {open=1.-avenue_opacity(p,vec3f(1e6),0.);}
    direct=sat(dot(n,g.sun.xyz))*(1.-.97*ridge_shadow)*open*city*hull;"###,r###"    var town=city;
    var open=share.open;
    if f2e_skip {
       town=1.;
       open=1.;
    }else{
       if town<0. {
          
          town=city_shade(p,s.p,length(s.p-g.eye.xyz));
       }
       if open<0. {open=1.-avenue_opacity(p,vec3f(1e6),0.);}
    }
    direct=sat(dot(n,g.sun.xyz))*(1.-.97*ridge_shadow)*open*town*hull;"###),
(r###"landscape"###,r###" if !nosun {
    let plane=flight_sun(s.p);"###,r###" // Reuse exactly the original filtered mountain shadow. Do not use the
 // terrain vertex mask on walls, where paint.w is a material tag.
 var f2e_ridge=-1.;
 let f2e_test=f2e_main() && !airport && !landing &&
    !(g.climate.x>1. && dist<850.) && (base || f2e_matte(s,n));
 if f2e_test {
    if base {
       
       f2e_ridge=relief_umbra(s.paint.w,p);
    }else{
       
       f2e_ridge=ridge_eclipse(p);
    }
 }
 if F2E_ACTIVE && f2e_ridge>=1. {
    // Treat the residual beam as unoccluded by local casters. The terrain
    // branch below multiplies by the original 1-.97*relief once, not twice.
    if base {
       
       vis=1.;
       if blended {share.open=1.; share.hull=1.;  }
    }else{
       
       vis=1.-.97*f2e_ridge;
    }
 }else if !nosun {
    
    let plane=flight_sun(s.p);"###),
(r###"landscape"###,r###"       let hull=vessel_sun(p,bias);"###,r###"       
       let hull=vessel_sun(p,bias);"###),
(r###"landscape"###,r###"      vis*=1.-.97*ridge_eclipse(p);"###,r###"      if f2e_ridge<0. {f2e_ridge=ridge_eclipse(p);}
      vis*=1.-.97*f2e_ridge;"###),
(r###"landscape"###,r###"   let relief_shadow=relief_umbra(s.paint.w,p);"###,r###"   if f2e_ridge<0. {f2e_ridge=relief_umbra(s.paint.w,p);}
   let relief_shadow=f2e_ridge;"###)
];

fn patch(scene: &str, active: bool) -> Option<String> {
    if scene.contains("f2e_") || scene.contains("F2E_ACTIVE") ||
       !scene.contains("fn relief_umbra(baked:f32,p:vec3f)->f32{") ||
       !scene.contains("let blocker=city_query(p+vec3f(0.,.12,0.),g.sun.xyz,limit,true);") {
        return None;
    }
    let mut text=scene.to_owned();
    for &(name,from,to) in EDITS {
        let key=format!("fn {name}(");
        let head=text.find(&key)?;
        let end=head+text[head..].find("\n}")?;
        let body=&text[head..end];
        if body.matches(from).count()!=1 {return None;}
        let index=head+body.find(from)?;
        text.replace_range(index..index+from.len(),to);
    }
    text.push_str(&format!("\nconst F2E_ACTIVE:bool={active};\n{HELPERS}"));
    Some(text)
}

pub(super) fn source(scene: Cow<'static,str>, allowed: bool) -> Cow<'static,str> {
    let active = std::env::var("SKY261_F2_EARLY").as_deref()==Ok("1");
    let probe = DIAGNOSTIC && cfg!(test)
        && std::env::var("SKY261_F2_PROBE").as_deref()==Ok("1");
    if !allowed || !(active || probe) {
        #[cfg(test)]
        eprintln!("F2E19 requested={active} probe={probe} allowed={allowed} installed=false");
        return scene;
    }
    if let Some(source)=patch(scene.as_ref(),active) {
        #[cfg(test)]
        eprintln!("F2E19 requested={active} probe={probe} allowed={allowed} installed={active}");
        return Cow::Owned(source);
    }
    eprintln!("F2E19 rejected changed shader contract");
    scene
}
