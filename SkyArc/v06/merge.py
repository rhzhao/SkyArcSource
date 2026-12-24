from pathlib import Path
src=Path('.build/v06')
s=(src/'Scene.msl').read_text()
s=s.replace('    float4 gate, optics, light, weather;', '    float4 gate, optics, light, weather;\n    float4 closeSun, distantSun, graphics;')
s=s.replace('float hash21(float2 p);',(src/'shadow.msl').read_text()+'\nfloat hash21(float2 p);')
s=s.replace(' || q.z < .001','').replace('    float bias = (.012','    q.z = max(0.,q.z);\n    float bias = (.012')
s=s.replace('        // Use the neighbour', '''        if (u.graphics.x==0.) {
        // Use the neighbour''').replace('float(heights[b])-float(heights[t])));','float(heights[b])-float(heights[t])));\n        }')
s=s.replace('    float3 d = p-u.eye.xyz;', '''    if (u.graphics.x!=0.) {
        float4 region = u.graphics.x==1. ? u.closeSun : u.distantSun;
        o.position = float4(worldSun(p,u.light.xyz,region),1.);
        return o;
    }
    float3 d = p-u.eye.xyz;''')
s=s[:s.index('    if (y > .008)')]+s[s.index('    return mix(sky,horizon,mist'):]
head,body=Path('.build/pbr6.msl').read_text().split('// BEGIN_BODY')
surface=Path('.build/surface6.msl').read_text().replace('    float4 x = 0, y = 0, z = 0;', '    float4 x = 0, y = 0, z = 0;')
surface=surface.replace('    float3 warp =','    if (!(uint(u.graphics.w)&4u)) lod = 22.;\n    float3 warp =')
s=s[:s.index('float3 landColor')]+(src/'skies.msl').read_text()+'\n'+surface+'\n'+head+'\n'+s[s.index('fragment half4 paint'):]
s=s.replace('depth2d<float> shadow [[texture(0)]], constant','''depth2d<float> shadow [[texture(0)]],
                     depth2d<float> closeMap [[texture(1)]],depth2d<float> distantMap [[texture(2)]],
                     texture2d<float> relief [[texture(3)]],texture3d<float> volume [[texture(4)]],
                     texture2d<half> cloudsTex [[texture(5)]],constant''')
s=s.replace('    float3 rgb;\n    if (in.mode == 0)', '''    float3 rgb;
    float2 skyUV = in.position.xy / float2(u.graphics.z,u.weather.w);
    if (in.mode == 0)''')
s=s.replace('        rgb = skyColor(dir,u,horizon);','''        float4 sky = float4(cloudsTex.sample(skySampler,skyUV,level(0.)));
        rgb = sky.rgb + (1.-sky.a)*skyColor(dir,u,horizon);''')
s=s.replace('''        if (in.mode == 1) {
            rgb = landColor(p,n,dir,dist,u,horizon);''', '''        float3 d = p-u.position.xyz;
        float lit = 1.;
        if (beam>.001) {
            if (uint(u.graphics.w)&1u) {
                lit = terrainVisibility(p,n,u,closeMap,distantMap);
                if (in.mode!=2)
                    lit *= visibility(d+n*(in.mode==3 || in.mode==5 ? .054*(1.-direct) : 0.),sun,direct,shadow);
            }
            if (uint(u.graphics.w)&2u) lit *= cloudShade(volume,p,u);
        }
        if (in.mode == 1) {
            rgb = landColor(p,n,dir,dist,u,horizon,lit,relief);''')
s=s.replace('(.57+.51*direct+.15*overcast)','(.57+.51*direct*lit+.15*overcast)')
s=s[:s.index('            float3 d = p-u.position.xyz;')]+s[s.index('            float3 r = reflect(dir,n);'):]
s=s.replace('            float solar = saturate(dot(r,sun));\n','')
body=body.replace('skyColor(r,u,horizon)','probeSky(r,u,horizon,volume)').replace('                    float roughness = mix(.83','                    if (uint(u.graphics.w)&4u) pigment *= pavementDetail(uv,dist,relief);\n                    float roughness = mix(.83')
s=s[:s.index('            float3 irradiance =')]+body+s[s.index('        }\n        float fog ='):]
s=s.replace('        rgb = mix(rgb,horizon,fog);','''        rgb = mix(rgb,horizon,fog);
        // Terrain lies below the cloud base. Seen from in or above the layer,
        // integrate down to it too, without painting sky over the player.
        if (u.eye.y>cloudBand(clouds).x && in.mode!=3. && in.mode!=5.) {
            float4 sky = float4(cloudsTex.sample(skySampler,skyUV,level(0.)));
            float blend = smoothstep(40.,360.,dist);
            rgb = sky.rgb*blend+(1.-sky.a*blend)*rgb;
        }''')
Path('App/Scene.msl').write_text(s)
