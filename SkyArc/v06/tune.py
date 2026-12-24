from pathlib import Path
p=Path('App/Scene.msl')
s=Path('.build/v06/integrated.msl').read_text()
s=s.replace('    float cut = .588-.302*cover;', '''    float cut = .586-.１３８*cover-.104*smoothstep(.665,.96,cover);'''.replace('１３８','138'))
s=s.replace('float edge = (1.-smoothstep(.0,.21,h)) + smoothstep(.44,1.,h);','''float edge = (1.-smoothstep(.0,.31,h)) + smoothstep(.44,1.,h);''')
s=s.replace('return .75*base.r+.25*base.g-cut-.25*edge;', 'return .79*base.r+.21*base.g-cut-.24*edge;')
s=s.replace('float phase = .18*pow(facing,5.)+.75*pow(facing,55.);','float phase = .105*pow(facing,5.)+.61*pow(facing,55.);')
s=s.replace('float3(.45,.56,.70),day)*(1.-rain*.33);','float3(.43,.52,.642),day)*(1.-rain*.30);')
s=s.replace('    int samples = int(u.graphics.y);','''    // Extra samples at grazing angles where each step spans several cells.
    int samples = int(u.graphics.y)+int(10.*smoothstep(2600.,7000.,leave-enter));''')
s=s.replace('float t = enter+stride*(.18+.64*jitter);','float t = enter+stride*(.24+.52*jitter);')
s=s.replace('        float lit = exp(-10.5*optical-1.5*density*(1.-h));','''        float high = h+565.*sun.y/(layer.y-layer.x);
        if (high<1.) optical += .61*max(0.,macroCloud(volume,q+sunStep*2.46,high,cover));
        float lit = exp(-9.*optical-1.12*density*(1.-h));''')
s=s.replace('ambient*(.78+.34*h+.22*lit) + energy*(.12+(.51+phase)*lit);','''ambient*(.78+.32*h+.21*lit) + energy*(.092+(.44+phase)*lit);
        // Aerial scattering keeps the distant bases in the same air mass as the mountains.
        tint = mix(tint, ambient*1.46, .61*smoothstep(4100.,17600.,t));''')
s=s.replace('float alpha = 1.-exp(-density*stride*.0058);','float alpha = 1.-exp(-density*stride*.0047);')
s=s.replace('constexpr sampler skySampler(coord::normalized,address::clamp_to_edge,filter::linear);','''constexpr sampler skySampler(coord::normalized,address::clamp_to_edge,filter::linear);
// Filter premultiplied radiance and opacity together, before compositing at
// full resolution. This never filters terrain edges or cockpit instruments.
float4 smoothCloud(texture2d<half> map,float2 uv) {
    float2 a = .57/float2(map.get_width(),map.get_height());
    float2 b = float2(a.x,-a.y);
    half4 total = map.sample(skySampler,uv+a,level(0.))+map.sample(skySampler,uv-a,level(0.));
    total += map.sample(skySampler,uv+b,level(0.))+map.sample(skySampler,uv-b,level(0.));
    return float4(total)*.25;
}''')
s=s.replace('float4(cloudsTex.sample(skySampler,skyUV,level(0.)))','smoothCloud(cloudsTex,skyUV)')
s=s.replace('float crack = saturate((.434-wear)*2.88);','float crack = saturate((.421-wear)*2.25)*(.5+.5*crag);')
s=s.replace('float wetness = rain*smoothstep(.15,.85,.7*tar+.3*wear)*pavement;', '''float puddle = smoothstep(.29,.77,.55*tar+.45*wear);
                    float wetness = rain*(.39+.46*puddle)*pavement;''')
s=s.replace('float roughness = mix(.83,.255,wetness);','float roughness = mix(.83,.29,wetness);')
s=s.replace('float3 pigment = in.color*aggregate*(1.-seam*.27-skid*.32*pavement)*(1.-.26*wetness);','float3 pigment = in.color*aggregate*(1.-seam*.27-skid*.32*pavement)*(1.-.20*wetness);')
s=s.replace('                    rgb = surfaceBRDF(pigment,0.,roughness,wetness,n,-dir,sun,radiance,bounced,probe,variance);','''                    // Reflect the sky at grazing angles, with wet patches aligned to the runway.
                    float3 skyReflection = surfaceLinear(mix(horizon,blue,saturate(r.y*1.35)));
                    float3 wetProbe = mix(probe,skyReflection,.55*wetness);
                    rgb = surfaceBRDF(pigment,0.,roughness,wetness*.74,n,-dir,sun,radiance,bounced,wetProbe,variance);''')
s=s.replace('        if (u.graphics.x==0.) {\n        // Use','        if (u.graphics.x==0.) {\n            // Use')
start = s.index('        int base = int(patchData.z)')
end = s.index('        }\n    } else {',start)
s=s[:start]+''.join('    '+a for a in s[start:end].splitlines(keepends=True))+s[end:]
s=s.replace('    float day = u.light.w, t = u.optics.w;\n    float clouds = u.weather.x, rain = u.weather.y, mist = u.weather.z;', '    float day = u.light.w;\n    float clouds = u.weather.x, mist = u.weather.z;').replace('    float light = saturate(dot(dir,sun));\n    float3 horizon', '    float light = saturate(dot(dir,sun));\n    float3 horizon')
p.write_text(s)
