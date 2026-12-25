//! SKY259_A10: cheaper box loop inside `city_query` (software city rays, Dev).
//!
//! Every ray, cell, box and their order stay. A box has to pass two necessary
//! conditions before its rotation and its two divisions:
//! - height: the vertical slab overlaps the accepted range (.58, hit.d);
//! - plan: the ray's line passes the padded circle around the footprint.
//! The circle is wider than the footprint by at least 9.9 mm. That covers f32
//! rounding and the 1e-6 clamp of parallel rays for limits up to 2000 m (callers
//! use at most 1150 m). It also needs unit axes: a shorter axis enlarges the box
//! the slab test sees. `a10b::validate` checks that on the uploaded grid.
//!
//! design3: candidate text as in r1. New are the strict modes and the scope:
//! only `city_query` itself is edited, so it can run after A05 has copied it.

const HEAD: &str = "fn city_query(p:vec3f,ray:vec3f,limit:f32,shadow:bool)->CityHit{\n";
const RAY: (&str, &str) = (
    " var start=0.;
 for(var k=0;k<27;k++){
",
    " var start=0.;
 let iry=select(-1.,1.,ray.y>=0.)/max(abs(ray.y),.000001);
 // The floor avoids underflow on vertical rays and only widens the circle.
 let run=max(dot(ray.xz,ray.xz),1e-12);
 for(var k=0;k<27;k++){
",
);
const BOX: (&str, &str) = (
    "       let x=vec3f(b.w,0.,size.w);
       let z=vec3f(-size.w,0.,b.w);
       let rel=p-b.xyz;
       let o=vec3f(dot(rel,x),rel.y,dot(rel,z));
       let r=vec3f(dot(ray,x),ray.y,dot(ray,z));
       let ir=select(vec3f(-1.),vec3f(1.),r>=vec3f(0.))/max(abs(r),vec3f(.000001));
       let a=(-size.xyz-o)*ir;
       let c=(size.xyz-o)*ir;
       let lo=min(a,c);
       let hi=max(a,c);
",
    "       let rel=p-b.xyz;
       let ya=(-size.y-rel.y)*iry;
       let yc=(size.y-rel.y)*iry;
       let ylo=min(ya,yc);
       let yhi=max(ya,yc);
       let side=rel.x*ray.z-rel.z*ray.x;
       // Necessary conditions only.
       if ylo>=hit.d || yhi<=.58 || side*side>(dot(size.xz,size.xz)*1.01+.01)*run {continue;}
       let x=vec3f(b.w,0.,size.w);
       let z=vec3f(-size.w,0.,b.w);
       let o=vec2f(dot(rel,x),dot(rel,z));
       let r=vec2f(dot(ray,x),dot(ray,z));
       let ir=select(vec2f(-1.),vec2f(1.),r>=vec2f(0.))/max(abs(r),vec2f(.000001));
       let a=(-size.xz-o)*ir;
       let c=(size.xz-o)*ir;
       let lo=vec3f(min(a.x,c.x),ylo,min(a.y,c.y));
       let hi=vec3f(max(a.x,c.x),yhi,max(a.y,c.y));
",
);
const RULE: &str = "if ylo>=hit.d || yhi<=.58 || side*side>(dot(size.xz,size.xz)*1.01+.01)*run {continue;}";
// optics.x is -1, 0 or 1. The compiler cannot know that, so the test stays.
const OPEN: &str = "if g.optics.x<-9. && (ylo>=hit.d || yhi<=.58 || side*side>(dot(size.xz,size.xz)*1.01+.01)*run) {continue;}";
const WRONG: &str = "if ylo>=hit.d || yhi<=.58 || side*side>(dot(size.xz,size.xz)*.5)*run {continue;}";

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(super) enum Mode {
    On,
    /// Null control: same arithmetic, no box is ever skipped. Image as original.
    Open,
    /// Fault: circle too small, building corners vanish from rays.
    Wrong,
}

/// Complete scene in and out. After A05, before or after A10B.
pub(super) fn source(src: &str, mode: Mode) -> String {
    assert_eq!(src.matches(HEAD).count(), 1, "SKY259_A10: city_query changed");
    let start = src.find(HEAD).unwrap();
    let end = start + src[start..].find("\n}").unwrap();
    let mut body = src[start..end].to_owned();
    for (from, to) in [RAY, BOX] {
        assert_eq!(body.matches(from).count(), 1, "SKY259_A10: city_query changed: {from}");
        body = body.replacen(from, to, 1);
    }
    let rule = match mode {
        Mode::On => RULE,
        Mode::Open => OPEN,
        Mode::Wrong => WRONG,
    };
    assert_eq!(body.matches(RULE).count(), 1);
    format!("{}{}{}", &src[..start], body.replacen(RULE, rule, 1), &src[end..])
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a10_modes_change_one_line() {
        let scene = super::super::SCENE;
        let on = source(scene, Mode::On);
        assert_eq!(on.replacen(RAY.1, RAY.0, 1).replacen(BOX.1, BOX.0, 1), scene);
        for (mode, rule) in [(Mode::Open, OPEN), (Mode::Wrong, WRONG)] {
            let text = source(scene, mode);
            assert_ne!(text, on);
            assert_eq!(text.replacen(rule, RULE, 1), on);
        }
    }

    #[test]
    #[should_panic(expected = "city_query changed")]
    fn a10_refuses_a_second_pass() {
        source(&source(super::super::SCENE, Mode::On), Mode::On);
    }
}
