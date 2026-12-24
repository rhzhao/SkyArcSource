// M03: snow colour without its coverage. Coverage is evaluated first and
// the colour only where it is non-zero (mix by 0 returns the rock exactly).
fn snow_drifts(p:vec3f)->f32{return noise(p.xz*.015+vec2f(p.y*.026));}
fn snow_flake(p:vec3f)->f32{return noise3(p*vec3f(.17,.09,.18));}
fn snow_tint(p:vec3f,n:vec3f,variation:f32,drifts:f32,flake:f32)->vec3f{
 let fold=noise3(p*.036+variation);
 let ice=mix(vec3f(.407,.524,.642),vec3f(.855,.88,.91),smoothstep(.21,.77,fold*.63+drifts*.37));
 let relief=1.-.34*(1.-smoothstep(.10,.62,n.y))*(.46+.54*fold);
 return ice*relief*(.94+.14*flake);
}
