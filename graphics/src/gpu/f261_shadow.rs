//! Mac Dev only. Install after city_bounds and before pages. These optional
//! optimizations neither shorten city rays nor approximate local illumination.
use std::borrow::Cow;

#[path = "f261_pack.rs"]
mod pack;
#[path = "f261_walk.rs"]
mod walk;
const LIB: &str = include_str!("f261_shadow.wgsl");
const ENTRY: &str = "fn landscape(s:Surface)->vec4f{";

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub(super) struct Plan {
    exact: bool,
    hills: bool,
    prepare: bool,
    certified: bool,
    walk: Option<bool>,
    roof: bool,
}
impl Plan {
    fn allows_a3(a3: &str) -> bool {
        matches!(
            a3,
            "" | "0" | "off" | "OFF" | "base" | "occupancy" | "analytic"
        )
    }
    // One choice per independent family. A composite is atomic across
    // period selection, skyline certification and grid publication.
    fn parts(mode: &str) -> Option<(&str, &str)> {
        let mut land = "";
        let mut city = "";
        for token in mode.split(',') {
            match token {
                "1" | "exact" | "hills" | "ridge" if land.is_empty() => land = token,
                "roof" | "walk" | "both" if city.is_empty() => city = token,
                _ => return None,
            }
        }
        Some((land, city))
    }
    fn select(mode: &str, day: bool, dusk: bool, pinned_dusk: bool, atlas: bool, a3: &str) -> Self {
        let mut r = Self::default();
        if day == dusk || atlas || !Self::allows_a3(a3) {
            return r;
        }
        let Some((land, city)) = Self::parts(mode) else {
            return r;
        };
        if day && !matches!(land, "" | "exact") {
            return r;
        }
        if !pinned_dusk && (land == "ridge" || (land == "1" && !city.is_empty())) {
            return r;
        }
        r.exact = matches!(land, "1" | "exact");
        r.hills = matches!(land, "1" | "hills");
        r.prepare = pinned_dusk && matches!(land, "1" | "ridge");
        r.walk = matches!(city, "walk" | "both").then_some(day);
        r.roof = matches!(city, "roof" | "both");
        r
    }
    pub(super) fn new(day: bool, dusk: bool, pinned_dusk: bool, atlas: bool) -> Self {
        let Ok(mode) = std::env::var("SKY261_F2") else {
            return Self::default();
        };
        let a3 = std::env::var("SKY261_A3").unwrap_or_default();
        let r = Self::select(&mode, day, dusk, pinned_dusk, atlas, &a3);
        if !matches!(mode.as_str(), "" | "off" | "0" | "OFF" | "base") {
            eprintln!("F2 R8 request={mode} day={day} dusk={dusk} pinned_dusk={pinned_dusk} atlas={atlas} a3={a3:?} plan={r:?}");
            if Self::parts(&mode).is_none() {
                eprintln!("F2 R8 declined: invalid mode");
            } else if !Self::allows_a3(&a3) {
                eprintln!("F2 R8 declined: unsupported SKY261_A3={a3:?}");
            }
        }
        r
    }
    pub(super) fn certify(&mut self, mut data: Vec<[u8; 4]>, side: usize) -> Vec<[u8; 4]> {
        if self.prepare {
            self.certified = pack::prepare(&mut data, side);
            if !self.certified {
                eprintln!("F2 R8 rejected skyline layout, no certificate");
                if self.walk.is_some() || self.roof {
                    *self = Self::default();
                }
            }
            self.prepare = false;
        }
        data
    }
    pub(super) fn dusk_only(self) -> bool {
        self.certified
    }
    // This guard is intentionally in release builds too. A caller can access
    // Renderer::for_single_period_flight without the FlightRenderer wrapper.
    pub(super) fn assert_period(certified: bool, is_dusk: bool) {
        assert!(
            !certified || is_dusk,
            "F2: packed Dusk horizon requires a new renderer for another period"
        );
    }
    pub(super) fn apply(self, src: Cow<'static, str>, grid: &mut [[f32; 4]]) -> Cow<'static, str> {
        if self.prepare {
            eprintln!("F2 R8 declined: pending skyline certificate");
            return src;
        }
        if !(self.exact || self.hills || self.certified || self.walk.is_some() || self.roof) {
            return src;
        }
        // Keep each experiment atomic. A partial both run is not a valid
        // sample of that configuration, even though roof alone is supported.
        if self.walk.is_some() {
            let name = if self.roof { "both" } else { "walk" };
            if src.contains("let page=u32(blocks[cell.x+768u*cell.y].w);") {
                eprintln!(
                    "F2 R8 declined {name}: E1 sun16 owns the page index; roof alone is compatible"
                );
                return src;
            }
            if !src.contains("const CITY_BOUNDS:bool=true;") {
                eprintln!("F2 R8 declined {name}: CITY_BOUNDS inactive; roof alone is compatible");
                return src;
            }
        }
        match build(&src, self) {
            Some(s) => {
                if let Some(day) = self.walk {
                    match walk::encode(grid, day) {
                        Some(n) if n > 0 => eprintln!("F2 R8 solar prefix cells={n}"),
                        _ => {
                            eprintln!("F2 R8 declined: empty or unsupported city data");
                            return src;
                        }
                    }
                }
                eprintln!("F2 R8 installed {self:?}");
                s.into()
            }
            None => {
                eprintln!("F2 R8 declined: shader contract changed");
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
        "fn f261_horizon(p:vec3f)->f32{\n if g.sun.y>.5 {return 0.;}\n if !f261_primary() {return horizon_shadow(p);}\n let water=false;")?;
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
    // All remaining callers (water, trees, aircraft, mirror and vertex
    // stages) see only BA, or the exact original empty Day channel.
    edit(
        s,
        "let packed=select(bytes.ba,bytes.rg,g.sun.y>.5);",
        "let packed=select(bytes.ba,vec2f(0.),g.sun.y>.5);",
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
    if mode.walk.is_some() || mode.roof {
        solar(&mut s, mode)?;
    }
    let mat = if mode.exact { independent } else { "" };
    edit(&mut s, ENTRY, &format!("{core}{mat}\n{ENTRY}"))?;
    Some(s)
}

// Emit a solar-only specialization of the installed query. Reflection and
// window calls keep the original function, including material and tie order.
fn solar(s: &mut String, mode: Plan) -> Option<()> {
    if mode.walk.is_some() && !s.contains("const CITY_BOUNDS:bool=true;") {
        return None;
    }
    let a = s.find("fn city_query(")?;
    let b = s.find("fn building_light(")?;
    let mut q = s.get(a..b)?.to_owned();
    for proof in [
        "let step=select(vec2i(-1),vec2i(1),ray.xz>=vec2f(0.));",
        "if near>.58 && near<hit.d && near<=min(hi.x,min(hi.y,hi.z)) {",
        "if shadow && near<=.84*limit",
        "let o=vec3f(dot(rel,x),rel.y,dot(rel,z));",
        "let r=vec3f(dot(ray,x),ray.y,dot(ray,z));",
        "let c=(size.xyz-o)*ir;",
        "cell.x+=step.x;start=next.x;next.x+=delta.x;",
        "cell.y+=step.y;start=next.y;next.y+=delta.y;",
        "let h=blocks[u32(cell.x+cell.y*768)];",
    ] {
        if !q.contains(proof) {
            return None;
        }
    }
    if !s.contains("let limit=1150.;\n let blocker=city_query(") {
        return None;
    }
    // E1's fine solar pages own h.w instead of the integer ceiling.
    // The independent roof-only variant never accesses that field.
    if mode.walk.is_some()
        && (!s.contains("let packed=u32(blocks[cell.x+768u*cell.y].w);")
            || s.contains("let page=u32(blocks[cell.x+768u*cell.y].w);"))
    {
        return None;
    }
    edit(&mut q, "fn city_query(", "fn f261_blocker(")?;
    // town_sun consumes distance only. Keep every test and fade distance,
    // and avoid fetching a material/normal for the uncommon outer fade.
    edit(
        &mut q,
        r#"         var face=select(z,x,near==lo.x);
         if near==lo.y {face=vec3f(0.,1.,0.);}
         hit=CityHit(near,select(face,-face,dot(ray,face)>0.),blocks[index+2u]);"#,
        "         hit.d=near;",
    )?;
    let direction = match mode.walk {
        Some(true) => "all(ray.xz>vec2f(0.))",
        Some(false) => "all(ray.xz<vec2f(0.))",
        None => "true",
    };
    let shift = if mode.walk.is_some() {
        " var f261_shift=12u;\n"
    } else {
        ""
    };
    edit(&mut q," var start=0.;",&format!(" let f261_armed=f261_primary() && ray.y>0. && {direction};\n if f261_armed {{ /*F261_COUNT(25)*/ }}\n{shift} var start=0.;"))?;
    if mode.walk.is_some() {
        edit(&mut q,"   if h.y>0. && p.y+min(ray.y*start,ray.y*end)<h.z {\n     for(var j=0u;j<u32(h.y);j++){",
        r#"   let f261_list=h.y>=1. && p.y+min(ray.y*start,ray.y*end)<h.z;
   if f261_list {
     let f261_first=(u32(fract(h.w)*4096.)>>f261_shift)&63u;
     if f261_armed { /*F261_COUNT(26)*/ }
     if f261_first!=0u { /*F261_COUNT(27)*/ /*F261_PREFIX_ADD*/ }
     for(var j=f261_first;j<u32(h.y);j++){"#)?;
        edit(
            &mut q,
            "   if next.x<next.y {",
            r#"   // 0 and 6 select the X and Z predecessor lengths. 12 selects
   // zero on entry, after a skipped or empty cell, or for another sun.
   f261_shift=select(12u,select(6u,0u,next.x<next.y),f261_armed && f261_list);
   if next.x<next.y {"#,
        )?;
    }
    let roof = if mode.roof {
        "       if f261_armed && rel.y>=size.y { /*F261_COUNT(30)*/ continue; }\n"
    } else {
        ""
    };
    edit(&mut q,"       let rel=p-b.xyz;",
       &format!("       let rel=p-b.xyz;\n       if f261_armed {{ /*F261_COUNT(29)*/ }}\n{roof}       if f261_armed {{ /*F261_COUNT(31)*/ }}"))?;
    edit(
        s,
        " let blocker=city_query(p+vec3f(0.,.12,0.),g.sun.xyz,limit,true);",
        " let blocker=f261_blocker(p+vec3f(0.,.12,0.),g.sun.xyz,limit,true);",
    )?;
    s.push_str(&q);
    Some(())
}
