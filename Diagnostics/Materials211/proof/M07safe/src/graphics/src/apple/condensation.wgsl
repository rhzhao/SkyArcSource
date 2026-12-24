// Only the free volume is cached. air_fs still integrates up to the
// actual aircraft skin at every covered sample. No temporal reprojection.
@group(2) @binding(2) var shock_layer:texture_2d<f32>;

@fragment fn shock_fs(input:Quad)->@location(0) vec4f{
 let px=(input.uv*vec2f(.5,-.5)+.5)*g.size.xy;
 let fog=mist_volume(ray_direction(input.uv),1e4,px);
 let a=fog.color.a;
 if a<.002 {return vec4f(0.);}
 // Filter radiance premultiplied, including at the zero-density boundary.
 return vec4f(tonemap(fog.color.rgb).rgb*a,a);
}

fn shock_pixel(input:Quad)->MistPixel{
 let rd=ray_direction(input.uv);
 let basis=transpose(g.body);
 let eye=(basis*vec4f(g.eye.xyz,0.)).xyz;
 let v=(basis*vec4f(rd,0.)).xyz;
 let inv=1./select(vec3f(.00001),v,abs(v)>vec3f(.00001));
 let a=(vec3f(-10.,-8.5,-6.3)-eye)*inv;
 let b=(vec3f(10.,8.5,15.)-eye)*inv;
 let lo=min(a,b);let hi=max(a,b);
 let start=max(max(lo.x,lo.y),max(lo.z,0.));
 let end=min(min(hi.x,hi.y),min(hi.z,1e4));
 if start>=end {discard;}
 // Rays that leave the fog before reaching the nose used to accumulate
 // it twice, once in air_fs and again through free space. Keep the blend
 // behind the entire aircraft; air_fs already integrates the full segment.
 // M07: the extended box differs from a only in z, so max(ext_a,b).xy is
 // exactly hi.xy. Same IEEE operations, two lanes fewer.
 let depth_stop=min(min(hi.x,hi.y),min(max((-10.6-eye.z)*inv.z,b.z),1e4));
 let pad=.51/vec2f(textureDimensions(shock_layer));
 let uv=clamp(input.clip.xy/g.size.xy,pad,vec2f(1.)-pad);
 let c=textureSampleLevel(shock_layer,repeat_samp,uv,0.);
 if c.a<.002 {discard;}
 let clip=g.vp*vec4f(g.eye.xyz+rd*depth_stop,1.);
 return MistPixel(vec4f(c.rgb/c.a,c.a),sat(clip.z/clip.w));
}
