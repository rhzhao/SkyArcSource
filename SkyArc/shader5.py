from pathlib import Path
s=Path('.build/scene04.msl').read_text()
s=s.replace('float3 color;','float3 normal; float3 color; float material [[flat]];')
s=s.replace('vertex Raster scene', '''float3 worldVector(float3 v, constant Uniforms &u) {
    return v.x*u.wing.xyz+v.y*u.roof.xyz+v.z*u.nose.xyz;
}
float3 unpackNormal(float bits) {
    if (bits < 2.) return 0;
    float i = bits-2., y = floor(i/4096.);
    float2 a = float2(i-y*4096.,y)/2047.-1.;
    float3 n = float3(a,1.-abs(a.x)-abs(a.y));
    n.xy -= select(float2(-1),float2(1),a>=0.)*max(0.,-n.z);
    return normalize(n);
}
// Sun projection follows the aircraft. Coordinates remain near the origin.
float3 sunProject(float3 d, float3 sun) {
    float3 r = normalize(float3(sun.z,0,-sun.x));
    return float3(dot(d,r)/12.,dot(d,cross(sun,r))/12.,.5+dot(d,sun)/128.);
}
vertex float4 silhouette(uint id [[vertex_id]],constant Uniforms &u [[buffer(1)]],
                         device const Vertex *mesh [[buffer(0)]]) {
    float3 p = mesh[id].pos.xyz;
    if (u.optics.z == 5.) p.y *= u.gate.x;
    return float4(sunProject(worldVector(p,u),u.light.xyz),1.);
}
float visibility(float3 d,float3 sun,float cosine,depth2d<float> atlas) {
    constexpr sampler filt(coord::normalized,address::clamp_to_edge,filter::linear,compare_func::greater_equal);
    float3 q = sunProject(d,sun);
    if (max(abs(q.x),abs(q.y))>.995 || q.z < .001) return 1.;
    float2 uv = q.xy*float2(.5,-.5)+.5;
    float bias = (.016+.055*(1.-cosine))/128.;
    float stepSize = .65/float(atlas.get_width());
    return .25*(atlas.sample_compare(filt,uv+float2(stepSize,stepSize),q.z+bias)
               +atlas.sample_compare(filt,uv+float2(-stepSize,stepSize),q.z+bias)
               +atlas.sample_compare(filt,uv+float2(stepSize,-stepSize),q.z+bias)
               +atlas.sample_compare(filt,uv-float2(stepSize,stepSize),q.z+bias));
}
vertex Raster scene''')
s=s.replace('o.mode = u.optics.z;', 'o.mode = u.optics.z; o.normal = 0; o.material = 1;')
s=s.replace('o.color = 0;\n    } else {','''o.color = 0;
        // Use the neighbour's interior for central differences across seams.
        int base = int(patchData.z), slot = base/1090, x = slot%19, y = slot/19;
        int k = base+int(id);
        int l = k-(id%33==0 ? (x==0 ? -18 : 1)*1090-31 : 1);
        int r = k+(id%33==32 ? (x==18 ? -18 : 1)*1090-31 : 1);
        int b = k-(id<33 ? (y==0 ? -18 : 1)*19*1090-1023 : 33);
        int t = k+(id>=1056 ? (y==18 ? -18 : 1)*19*1090-1023 : 33);
        o.normal = normalize(float3(float(heights[l])-float(heights[r]),1024.,
                                    float(heights[b])-float(heights[t])));
    } else {''')
s=s.replace('o.color = mesh[id].color.xyz;', '''o.color = mesh[id].color.xyz;
        o.material = mesh[id].color.w;
        if (o.mode==3 || o.mode==5) {
            float3 n = unpackNormal(mesh[id].pos.w);
            if (o.mode==5) n.y /= max(.01,u.gate.x);
            o.normal = worldVector(n,u);
        }''')
s=s.replace('fragment half4 paint',Path('.build/land5.msl').read_text()+'\nfragment half4 paint')
s=s.replace('Raster in [[stage_in]],','Raster in [[stage_in]],depth2d<float> shadow [[texture(0)]],')
s=s[:s.index('        float y = max(0.,dir.y);',s.index('fragment half4 paint'))]+Path('.build/paint5.msl').read_text()+s[s.index('        float fog ='):]
Path('App/Scene.msl').write_text(s)
