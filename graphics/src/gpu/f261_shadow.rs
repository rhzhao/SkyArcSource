//! Mac Dev only. Install after city_bounds and before pages. The three optional
//! optimizations neither shorten city rays nor approximate local illumination.
use std::borrow::Cow;

#[path = "f261_pack.rs"]
mod pack;
const LIB: &str = include_str!("f261_shadow.wgsl");
const ENTRY: &str = "fn landscape(s:Surface)->vec4f{";

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub(super) struct Plan {
    exact: bool,
    hills: bool,
    prepare: bool,
    certified: bool,
}
impl Plan {
    fn select(mode: &str, day: bool, dusk: bool, pinned_dusk: bool, atlas: bool, a3: &str) -> Self {
        let mut r = Self::default();
        if day == dusk || atlas || !matches!(a3, "" | "0" | "off" | "occupancy" | "analytic") {
            return r;
        }
        // '1' is intentionally a Dusk-only candidate. Day takes the unchanged
        // source, with no added receiver test. 'exact' is the Day/Dusk control.
        match mode {
            "exact" => r.exact = true,
            "hills" if dusk => r.hills = true,
            "ridge" if dusk && pinned_dusk => r.prepare = true,
            "1" if dusk => {
                r.exact = true;
                r.hills = true;
                r.prepare = pinned_dusk;
            }
            _ => {}
        }
        r
    }
    pub(super) fn new(day: bool, dusk: bool, pinned_dusk: bool, atlas: bool) -> Self {
        let Ok(mode) = std::env::var("SKY261_F2") else {
            return Self::default();
        };
        let a3 = std::env::var("SKY261_A3").unwrap_or_default();
        let r = Self::select(&mode, day, dusk, pinned_dusk, atlas, &a3);
        if !matches!(mode.as_str(), "" | "off" | "0") {
            eprintln!("F2 R2 request={mode} day={day} dusk={dusk} pinned_dusk={pinned_dusk} atlas={atlas} a3={a3:?} plan={r:?}");
        }
        r
    }
    pub(super) fn certify(&mut self, mut data: Vec<[u8; 4]>, side: usize) -> Vec<[u8; 4]> {
        if self.prepare {
            self.certified = pack::prepare(&mut data, side);
            if !self.certified {
                eprintln!("F2 R2 rejected skyline layout, no certificate");
            }
            self.prepare = false;
        }
        data
    }
    pub(super) fn apply(self, src: Cow<'static, str>) -> Cow<'static, str> {
        if !(self.exact || self.hills || self.certified) {
            return src;
        }
        match build(&src, self) {
            Some(s) => {
                eprintln!("F2 R2 installed {self:?}");
                s.into()
            }
            None => {
                eprintln!("F2 R2 declined: shader contract changed");
                src
            }
        }
    }
}
fn edit(s: &mut String, anchor: &str, new: &str) -> Option<()> {
    let mut it = s.match_indices(anchor);
    let (at, _) = it.next()?;
    if it.next().is_some() {
        return None;
    }
    s.replace_range(at..at + anchor.len(), new);
    Some(())
}
// Check all independent recipients, including the start of the district branch.
// A changed facade/terminal/shipping material needs a fresh dependency audit.
fn exact(s: &mut String) -> Option<()> {
    if ![
        "}else if s.part==3.5{\n    if s.paint.w==51. {",
        "return tonemap(fog(c*(.86+.18*ripple)+vec3f(.11)*pow(max(0.,ripple),9.),s.p));",
        "if s.paint.w==52. {\n       let drops=",
        "return tonemap(fog(c*(.55+1.1*drops),s.p));",
        "if s.paint.w==47. || s.paint.w==53. {return tonemap(fog(c*mix(4.2,.79,smoothstep(.24,.79,g.sun.w)),s.p));}",
        "if s.paint.w==49. {\n       let ray=reflect(normalize(s.p-g.eye.xyz),n);",
        "return tonemap(fog(soft+c*(.34+.12*sat(n.y)),s.p));",
        "}else if s.part==4.{\n   return tonemap(fog((1.71+.99*(1.-g.sun.w))*s.paint.rgb,s.p));",
        "}else if s.part>=90.{\n    let env=sky_from(p,reflect(normalize(s.p-g.eye.xyz),n));\n    if s.paint.w==4.{return tonemap(fog(c*2.5,s.p));}",
        "}else if s.part==8.{\n   let plane=vec2f(p.x+p.z,p.y);",
        "let reflectedSky=facade_glass(p,n,c,light*vis,footprint,false);",
        "c=mix(c,vec3f(.174,.219,.241),trim);\n   return tonemap(fog(c,s.p));",
        "if material==32. || material==37. || material==63.{\n       return tonemap(fog(facade_glass(p,n,c,light*vis,footprint,material==37.),s.p));",
        "if material>=54. && material<=60. {\n       return tonemap(fog(kovik_surface(material,c,p,n,dist,footprint,light*vis),s.p));",
        "if k==59. {\n    let uv=vec2f(u/1.62,(p.y-42.69)/4.06);",
        "let r=facade_glass(p,n,albedo,sun,fp,true);",
        "return mix(glass,glass*.46+albedo*.12,band);",
        "let exposure=select(light*sat(dot(n,g.sun.xyz)),0.,nosun);",
        "gloss*light*smoothstep(0.,.07,dot(n,g.sun.xyz))",
    ].iter().all(|v|s.contains(v)) {return None;}
    edit(
        s,
        " if !nosun {\n    let plane=flight_sun(s.p);",
        r#" let f261_rt=f261_primary();
 let f261_skip=f261_rt && f261_independent(s.part,s.paint.w,dot(n,g.sun.xyz));
 if f261_rt { /*F261_COUNT(16)*/ }
 if f261_skip { /*F261_COUNT(17)*/ }
 if !nosun && !f261_skip {
    let plane=flight_sun(s.p);"#,
    )?;
    edit(s," let shade=fbm(p.xz*.00073);\n let light=select((.9+.1*shade)*sun_visibility(p),1.,nosun);",
        r#" var light=1.;
 if !nosun && !f261_skip {
    let shade=fbm(p.xz*.00073);
    light=(.9+.1*shade)*sun_visibility(p);
 }"#)
}
// Only hills_lit has no other consumer of the shadow chain when the direct
// term is zero. The terrain/window paths using ground_radiance keep it.
fn hills(s: &mut String) -> Option<()> {
    let a = s.find("fn hills_lit(")?;
    let b = s.find("@fragment fn ridge_fs(")?;
    let mut part = s.get(a..b)?.to_owned();
    if part
        .split(|c: char| !c.is_ascii_alphanumeric() && c != '_')
        .filter(|x| *x == "city")
        .count()
        != 2
        || !part.contains("let lit=rock*(1.-ridge_shadow*.2)")
        || !part.contains("direct*(1.19+.64*dusk)*cloud")
    {
        return None;
    }
    edit(
        &mut part,
        "var hull=1.;\n if !nosun && p.y>= -4.",
        r#"let f261_terrain=f261_primary();
 let f261_back=f261_terrain && dot(n,g.sun.xyz)< -.0001;
 if f261_terrain { /*F261_COUNT(22)*/ }
 if f261_back {
    /*F261_COUNT(23)*/
    if city<0. { /*F261_COUNT(24)*/ }
 }
 var hull=1.;
 if !nosun && !f261_back && p.y>= -4."#,
    )?;
    edit(
        &mut part,
        " if !nosun {\n    var open=share.open;",
        r#" if !nosun && !f261_back {
    var town=city;
    if town<0. {town=city_shade(p,s.p,length(s.p-g.eye.xyz));}
    var open=share.open;"#,
    )?;
    edit(
        &mut part,
        "direct=sat(dot(n,g.sun.xyz))*(1.-.97*ridge_shadow)*open*city*hull;",
        "direct=sat(dot(n,g.sun.xyz))*(1.-.97*ridge_shadow)*open*town*hull;",
    )?;
    s.replace_range(a..b, &part);
    // Negative city means "not requested yet". The near-to-far blend still
    // passes its actual full-range city factor rather than tracing twice.
    edit(
        s,
        "return hills_lit(s,city_shade(s.local,s.p,length(s.p-g.eye.xyz)),",
        "return hills_lit(s,-1.,",
    )?;
    edit(
        s,
        "return hills_lit(s,city_shade(p,s.p,dist),footprint,no_share());",
        "return hills_lit(s,-1.,footprint,no_share());",
    )
}
fn skyline(s: &mut String, cert: &str) -> Option<()> {
    // Clone the canonical filter in the fragment path only. Water, the vertex
    // shader and reflections retain the original four independent loads.
    let a = s.find("fn horizon_coverage(")?;
    let b = s.find("fn horizon_shadow(")?;
    let mut filter = s.get(a..b)?.to_owned();
    if ![
        "let packed=select(bytes.ba,bytes.rg,g.sun.y>.5);",
        "return dot(round(packed*255.),vec2f(256.,1.))/12.-512.;",
        "let o=smoothstep(vec4f(.25),vec4f(2.25),h-vec4f(p.y));",
        "let y=mix(mix(h.x,h.y,f.x),mix(h.z,h.w,f.x),f.y);",
        "return mix(coverage,smoothstep(.25,2.25,y-p.y),plane_weight);",
        "fn ridge_eclipse(p:vec3f)->f32{\n return horizon_shadow(p);",
        "let limit=1150.;\n let blocker=city_query(p+vec3f(0.,.12,0.),g.sun.xyz,limit,true);",
        "return 1.-.94*(1.-smoothstep(.84*limit,limit,blocker.d))",
    ]
    .iter()
    .all(|v| s.contains(v))
    {
        return None;
    }
    edit(&mut filter,"fn horizon_coverage(p:vec3f,water:bool)->f32{",
        "fn f261_horizon(p:vec3f)->f32{\n if !f261_primary() || g.sun.y>.5 {return horizon_shadow(p);}\n let water=false;")?;
    edit(&mut filter," let h=vec4f(horizon_height(q),horizon_height(q+vec2i(1,0)),\n             horizon_height(q+vec2i(0,1)),horizon_height(q+vec2i(1)));",cert)?;
    edit(
        s,
        " return max(baked,horizon_shadow(p));",
        " return max(baked,f261_horizon(p));",
    )?;
    edit(
        s,
        "      vis*=1.-.97*ridge_eclipse(p);",
        "      vis*=1.-.97*f261_horizon(p);",
    )?;
    s.push_str(&filter);
    Some(())
}
fn build(src: &str, mode: Plan) -> Option<String> {
    if src.contains("fn f261_primary(") || src.contains("fn a3_facade(") {
        return None;
    }
    let (core, extra) = LIB.split_once("// exact\n")?;
    let (independent, cert) = extra.split_once("// certificate\n")?;
    let mut s = src.to_owned();
    if mode.exact {
        exact(&mut s)?;
    }
    if mode.hills {
        hills(&mut s)?;
    }
    if mode.certified {
        skyline(&mut s, cert)?;
    }
    let mat = if mode.exact { independent } else { "" };
    edit(&mut s, ENTRY, &format!("{core}{mat}\n{ENTRY}"))?;
    Some(s)
}
