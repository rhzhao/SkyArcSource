fn night_rock(p:vec3f,n:vec3f,eye:vec3f)->vec3f{
 // Same coverage as snow_coverage(p.xz,p.y); sampled once with the colour.
 let ridge=terra_ridge(p,n,terra_none());
 let rock=ridge.rgb;
 let snow=ridge.a;
 let base=rock*vec3f(.011,.021,.043)*(.7+.3*n.y);
 if snow<=0. {return base;}
 let amount=sat(dot(n,MOON))*moon_strength()*snow;
 let facets=noise3(p*.021);
 let ice=pow(sat(dot(reflect(-eye,n),MOON)),49.)*smoothstep(.29,.77,facets);
 // Halfway between the ambient-only and the moonlit snow in linear light.
 let ambient=rock*vec3f(.012,.028,.064)*(.7+.3*n.y);
 let lit=base+vec3f(.57,.74,1.)*amount*(rock*(.048+.073*facets)+.23*ice);
 return mix(lit,ambient,.5*snow);
}
