// Missiles, tracers, smoke and fire. One instance is a round soft sprite or
// a flat streak that turns around its own axis towards the eye.
// anchor = start, radius or half width. track = streak end, flags.
// flow = linear colour, straight opacity. Flags: 1 glow, 2 streak.
struct Puff {
 @builtin(position) clip:vec4f,
 @location(0) uv:vec2f,
 @location(1) tint:vec4f,
 // In-scattered air in front of the sprite, and what it lets through.
 @location(2) air:vec4f,
 @location(3) world:vec3f,
 @location(4) @interpolate(flat) flags:u32,
}
fn smoke_light(p:vec3f)->vec3f{
 if at_night() {return vec3f(.030,.036,.050)+CITY_UPLIGHT*.25*city_halo(p.xz);}
 if no_direct_sun() {return horizon()*1.5;}
 return horizon()*.62+sunColor()*.62*(1.-.8*horizon_shadow(p));
}
@vertex fn battle_vs(t:TrailIn,@builtin(vertex_index) i:u32)->Puff{
 let uv=corner(i);
 let flags=u32(t.track.w+.5);
 let glow=(flags&1u)==1u;
 // Pixels covered by one metre at one metre from the eye.
 let lens=.5*g.size.y*length(vec3f(g.vp[0].y,g.vp[1].y,g.vp[2].y));
 var center=t.anchor.xyz-g.origin.xyz;
 var p=center;
 var alpha=t.flow.a;
 if (flags&2u)==2u {
    let a=center;
    let b=t.track.xyz-g.origin.xyz;
    center=mix(a,b,.5+.5*uv.x);
    let view=g.eye.xyz-center;
    let range=length(view);
    let side=cross(b-a,view);
    // Keep a distant tracer or trail one pixel wide and dim it instead.
    let wide=max(t.anchor.w,.6*range/lens);
    alpha*=max(.35,t.anchor.w/wide)*smoothstep(.5,4.,range);
    p=center+side*inverseSqrt(max(dot(side,side),1e-12))*uv.y*wide;
 }else{
    let view=g.eye.xyz-center;
    let range=max(length(view),.01);
    let front=view/range;
    let up=select(vec3f(0.,1.,0.),vec3f(1.,0.,0.),abs(front.y)>.98);
    let right=normalize(cross(up,front));
    let radius=max(t.anchor.w,.7*range/lens);
    alpha*=max(.35,t.anchor.w/radius);
    // Do not fill the whole screen when the camera flies through smoke.
    if !glow {alpha*=smoothstep(.12,1.1,range/max(radius,.1));}
    p=center+(right*uv.x+cross(front,right)*uv.y)*radius;
 }
 let haze=fog(vec3f(0.),center);
 let clear=sat(fog(vec3f(1.),center).g-haze.g);
 // Fires light the smoke above them from below.
 let light=select(smoke_light(center+g.origin.xyz)+.35*flame_fill(center+g.origin.xyz),vec3f(1.),glow);
 return Puff(g.vp*vec4f(p,1.),uv,vec4f(t.flow.rgb*light,alpha),vec4f(haze,clear),p+g.origin.xyz,flags);
}
// Premultiplied output: smoke covers what is behind it, glow only adds.
@fragment fn battle_fs(v:Puff)->@location(0) vec4f{
 // The water mirror shows the world above the surface only.
 if g.origin.w>.5 && v.world.y<0. {discard;}
 let glow=(v.flags&1u)==1u;
 var alpha=sat(v.tint.a);
 var c=v.tint.rgb;
 if (v.flags&2u)==2u {
    alpha*=1.-smoothstep(.25,1.,abs(v.uv.y));
 }else{
    let r=length(v.uv);
    if r>=1. {discard;}
    if glow {
       alpha*=sq(1.-r*r);
    }else{
       let n=.62*noise3(v.world*.23)+.38*noise3(v.world*.81);
       alpha*=(1.-smoothstep(.22,1.,r+.75*(n-.5)))*(1.-smoothstep(.78,1.,r));
       c*=.78+.34*n+.13*v.uv.y;
    }
 }
 if alpha<.002 {discard;}
 if glow {return vec4f(tonemap(c*v.air.a).rgb*alpha,0.);}
 return vec4f(tonemap(c*v.air.a+v.air.rgb).rgb*alpha,alpha);
}
