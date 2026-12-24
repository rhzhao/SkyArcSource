fn sand_region(p:vec3f)->bool{
 return !(p.x< -805. || p.x>429. || p.z< -2410. || p.z> -1210. || p.y>6.8);
}
fn sand_blend(base:vec3f,p:vec3f,n:vec3f,drift:f32,r:f32)->vec3f{
 let shelf=(1.-smoothstep(3.,5.85,p.y+1.33*(drift-.5)+.64*(r-.5)))
    *smoothstep(.924,.991,n.y)*smoothstep(-.42,.36,p.y);
 let sand=vec3f(.74,.56,.33)*(.77+.23*drift+.18*r)*(.52+.48*smoothstep(.26,1.95,p.y));
 return mix(base,sand,shelf);
}
fn resort_sand(base:vec3f,p:vec3f,n:vec3f)->vec3f{
 if !sand_region(p) {return base;}
 return sand_blend(base,p,n,noise(p.xz*.043),noise(p.xz*.121));
}
