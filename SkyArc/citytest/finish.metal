#include <metal_stdlib>
using namespace metal;
struct Uniforms {
    float4 eye, right, up, forward;
    float4 position, wing, roof, nose;
    float4 gate, optics, light, weather;
    float4 closeSun, distantSun, graphics;
};
float hash21(float2 p) {
    float3 q = fract(p.xyx*float3(.1031,.1030,.0973));
    q += dot(q,q.yzx+33.33);
    return fract((q.x+q.y)*q.z);
}
// Align the two street axes to BayCity's 160 m lot pitch. Filter stripes
// in screen space so a passing block doesn't turn into a moiré pattern.
float3 cityFinish(float3 rgb,float3 p,float3 n,float3 base,float material,float dist,constant Uniforms &u) {
    if (material == 2. && abs(n.y)<.35 && p.y>9.) {
        float2 uv = float2(abs(n.x) > abs(n.z) ? p.z : p.x,p.y-6.3)/float2(2.65,3.55);
        float2 span = max(float2(.01),fwidth(uv));
        float2 margin = abs(fract(uv)-.5);
        bool masonry = base.r>base.b;
        float2 edge = masonry ? float2(.32,.29) : float2(.472,.404);
        float2 panel = 1.-smoothstep(edge-.5*span,edge+.5*span,margin);
        float2 axis = mix(panel,edge*2.,smoothstep(.38,1.,span));
        float glass = axis.x*axis.y;
        float seed = hash21(floor(uv)+floor(base.xy*91.));
        float detail = 1.-smoothstep(.22,.96,max(span.x,span.y));
        float night = 1.-smoothstep(.08,.66,u.light.w);
        float3 room = mix(float3(.96,.65,.305),float3(.56,.8,.98),step(.78,seed));
        float3 pane = rgb * (masonry ? float3(.32,.52,.66) : float3(1.1));
        pane *= 1.+(seed-.5)*detail*.49;
        pane += night * mix(float3(.168,.126,.079),room*.61*step(.69,seed),detail);
        return mix(rgb*(masonry ? 1. : .56),pane,glass);
    }
    if (abs(p.y-6.)<.025 && n.y>.97 && dist<1950.) {
        float2 a = abs(fract(p.xz/160.+.5)*160.-80.);
        float d = min(a.x,a.y), t = max(a.x,a.y);
        float w = clamp(fwidth(d),.03,2.);
        float center = 1.-smoothstep(.1,.16+w,d);
        float line = 1.-smoothstep(.08,.16+w,abs(d-4.));
        line *= 1.-smoothstep(1.6,1.8+w,abs(fract(t/9.)*9.-4.5));
        float paint = step(10.,t)*max(center,line)*min(.36/w,1.);
        float crossing = step(10.,t)*step(t,13.)*step(d,7.);
        crossing *= mix(step(.51,fract(d)),.49,smoothstep(.14,.62,w));
        float fade = 1.-smoothstep(850.,1950.,dist);
        rgb *= 1.+fade*max(paint,crossing)*float3(1.96,1.8,1.6);
    }
    return rgb;
}
