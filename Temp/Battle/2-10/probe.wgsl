@fragment fn firelight_probe(@builtin(position) at:vec4f)->@location(0) vec4f{
 // Both sides of factory 29, as in fire_shadow.rs. The lamp is 8 m in front.
 let axis=normalize(vec3f(73.0889,0.,11.5762));
 let rear=vec3f(994.8045,29.886,-4048.7952);
 let front=vec3f(1059.5475,29.886,-4038.5408);
 // Tower 74 and the paved ground west of it.
 let tower=vec3f(2226.02,0.,-3566.518);
 let u=vec3f(.8062406,0.,.5915878);
 let up=vec3f(0.,1.,0.);
 var out=vec4f(0.);
 switch i32(at.x) {
  case 0: {
   out=vec4f(flame_spread(rear,axis).r,flame_lighting(rear,axis,axis,1.).diffuse.r,
             flame_spread(front,axis).r,flame_lighting(front,axis,axis,1.).diffuse.r);
  }
  case 1: {
   let x=vec2f(2198.02,-3566.518);
   let hit=relief_hit(vec3f(x.x,bed(x)+30.,x.y),normalize(vec3f(.05,-1.,.05)),Bounce(1000.,vec3f(0.),0.),false);
   out=vec4f(hit.rgb,hit.d);
  }
  case 2: {
   let p=vec3f(1596.,14.5,236.);
   out=vec4f(battle_char(p),burn_cell(vec2i(199,29)).y,battle_scorch(p,vec3f(.3)).g,battle_char(p+vec3f(48.,0.,0.)));
  }
  case 3: {
   out=vec4f(street_contact(tower+u*12.5+up*22.,10.).y,city_ray(tower-u*18.+up*23.3,u,36.).color.w,
             flame_visibility(tower-u*18.+up*60.,tower+u*18.+up*60.),0.);
  }
  default: {
   // Open sea under a lamp. Towards the mirror direction, then away from it.
   let p=vec3f(1596.,0.,372.);
   out=vec4f(flame_lighting(p,up,normalize(vec3f(0.,1.,1.)),.085).gloss.r,
             flame_lighting(p,up,normalize(vec3f(0.,1.,-1.)),.085).gloss.r,0.,0.);
  }
 }
 return out;
}
