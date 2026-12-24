// M03: position-only intermediates the near terrain may hand to the ridge
// in the LOD blend band. Never cached across fragments or frames.
struct TerraShare{crag:Crag,crag_ok:bool,cover:f32,cover_ok:bool,drifts:f32,flake:f32,snow_ok:bool}
fn terra_none()->TerraShare{return TerraShare(Crag(vec3f(0.),0.,0.,0.),false,0.,false,0.,0.,false);}
// rgb: ridge albedo, a: snow coverage (0 at or below SNOW_START).
fn terra_ridge(p:vec3f,n:vec3f,k:TerraShare)->vec4f{
 let v=noise((p.xz+vec2f(p.y*.16,p.y*.10))*.015);
 let c=noise(p.xz*.0024);
 let rock=smoothstep(.166,.51,1.-n.y+.163*v);
 let grass=mix(vec3f(.082,.123,.051),vec3f(.011,.056,.033),smoothstep(.39,.66,.4*v+.6*c));
 let scale=length(p-g.origin.xyz-g.eye.xyz)*.0013;
 let clump=noise(p.xz*.049+vec2f(c,.08*p.y));
 let trees=mix(.87+.29*c,.49+.92*clump,smoothstep(.09,.38,v)*(1.-smoothstep(700.,1120.,p.y)));
 var ridge=grass*trees;
 if rock!=0. {
    var core=k.crag;
    if !k.crag_ok {core=crag_core(p);}
    ridge=mix(grass*trees,crag_finish(core,scale)*(.65+.48*v+.31*c),rock);
 }
 var stone=ridge;
 var cover=0.;
 if p.y>SNOW_START{
    cover=k.cover;
    if !k.cover_ok {cover=snow_coverage(p.xz,p.y);}
    if cover!=0. {
       var drifts=k.drifts;
       var flake=k.flake;
       if !k.snow_ok {drifts=snow_drifts(p);flake=snow_flake(p);}
       stone=mix(ridge,snow_tint(p,n,v,drifts,flake),cover);
    }
 }
 return vec4f(resort_sand(mix(vec3f(.50,.376,.198),stone,smoothstep(.55,5.8,p.y+2.*c)),p,n),cover);
}
fn ridge_color(p:vec3f,n:vec3f)->vec3f{return terra_ridge(p,n,terra_none()).rgb;}
