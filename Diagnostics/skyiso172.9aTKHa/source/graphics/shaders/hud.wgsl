@group(0) @binding(0) var font:texture_2d<f32>;
@group(0) @binding(1) var font_sampler:sampler;
struct Label{@builtin(position) pos:vec4f,@location(0) uv:vec2f,@location(1) color:vec4f,@location(2) @interpolate(flat) shape:f32}
@vertex fn label_vs(@builtin(vertex_index) i:u32,@location(0) rect:vec4f,@location(1) color:vec4f,@location(2) code:f32)->Label{
 let u=vec2f(select(0.,1.,i==1u||i==4u||i==5u),select(0.,1.,i==2u||i==3u||i==5u));
 let p=rect.xy+u*rect.zw;
 let uv=(u+vec2f(f32(u32(max(0.,code))%16u),floor(max(0.,code)/16.)))/vec2f(16.,6.);
 return Label(vec4f(p*vec2f(2.,-2.)+vec2f(-1.,1.),0.,1.),select(uv,u,code<0.),color,code);
}
@fragment fn label_fs(s:Label)->@location(0) vec4f{
 var a=1.;
 if s.shape>=0.{a=textureSampleLevel(font,font_sampler,s.uv,0.).r;}
 if s.shape< -1.5{a=pow(1.-s.uv.y,1.7);}
 if s.shape< -2.5{a=pow(s.uv.y,1.7);}
 return vec4f(s.color.rgb,s.color.a*a);
}
