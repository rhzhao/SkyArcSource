"""Isolated MSL variants over the hash-checked native output. Each starts from J."""
from pathlib import Path
import re

def body(src,fn,code):
    m=re.search(r'^[\w:]+ '+fn+r'\(\n.+?\n\) \{',src,re.M|re.S)
    assert m,fn
    return src[:m.end()]+'\n'+code+'\n'+src[src.index('\n}',m.end()):]

def section(src,begin,end,code):
    assert src.count(begin)==1,begin
    i=src.index(begin)
    return src[:i]+code+src[src.index(end,i):]

def sub(src,a,b):
    assert src.count(a)==1,(src.count(a),a)
    return src.replace(a,b)

def make_shaders(j,dest):
    code=''
    def add(x,s,p=None):
        nonlocal code
        assert s!=j and s.count('tracer.intersect(')==5
        name='iso'+x+('' if p is None else str(p))+'.metal'
        (dest/name).write_text(s)
        code+=f"""(b'{x}',{'_' if p is None else p}) => include_str!("{name}"),\n"""
    b=body(j,'terrain_irradiance','    return metal::float3(0.0);')
    b=section(b,'            metal::float3 pigment = metal::mix(metal::float3(0.028','\n        }','')
    add('B',b)
    add('C',body(j,'town_sun','    return 1.0f;'))
    add('D',body(j,'city_reflection','    return background;'))
    e=section(j,'    if ((_e1023 > 0.5) && (dist_16 < 3900.0))','    metal::float3 _e1105 = c_2;','')
    e=body(e,'water_radiance','    return skyBase(metal::float3(r_4.x, metal::max(0.018, r_4.y), r_4.z), g);')
    # Preserve the miss path, including street lights, without the night lake ray.
    e=sub(e,'city_ray(p_56 + metal::float3(0.0, 0.05, 0.0), ray_10, 850.0, g, nativeScene, surfaceColors, _buffer_sizes)','CityHit{850.0f,{},metal::float3(0.0f),metal::float4(0.0f)}')
    add('E',e)
    f=body(j,'canopy_visibility','    return 1.0f;')
    add('F',sub(f,'return layers.x + (((1.0 - layers.x) * layers.y) * reach_3);','return layers.x;'))
    h=body(j,'hills','    return metal::float4(0.19,0.22,0.125,1.);')
    h=body(h,'landscape','    return metal::float4(metal::float3(.22,.21,.19)*(.66f+.34f*metal::abs(s_22.n.y)),1.0);')
    h=sub(h,'    metal::float4 _e69 = leaf;','    return tree_fsOutput {metal::float4(.05,.12,.05,1.)};\n    metal::float4 _e69 = leaf;')
    h=sub(h,'    metal::float2 rough = metal::float2(0.0);','    return sea_fsOutput {metal::float4(.07,.14,.22,1.)};\n    metal::float2 rough = metal::float2(0.0);')
    add('H',body(h,'terrain_irradiance','    return metal::float3(0.0);'))

    # K: new code for the residential, tower, room and rooftop material kernels.
    k=body(j,'kovik_pane',"""
    using namespace metal;
    if(k_3==54) return float4(2.08,3.32,.282,.325);
    if(k_3==55) return float4(2.66,3.32,.226,.283);
    if(k_3==57) return float4(3.64,3.36,.385,.31);
    if(k_3==58) return float4(3.24,4.48,.377,.35);
    if(k_3==59) return float4(1.62,4.06,.455,.363);
    return float4(2.39,3.36,.285,.295);
""")
    k=body(k,'kovik_rooms',"""
    using namespace metal;
    const float4 pane=kovik_pane(k_4);
    const bool tower=k_4==59;
    const float along=dot(p_41.xz,normalize(float2(n_13.z,-n_13.x)+.00001f));
    const float2 uv=float2(along,p_41.y-(tower?42.69f:22.25f))/pane.xy;
    const float2 aa=clamp((.47f*fp_8)/pane.xy,float2(.008f),float2(.405f));
    const float2 face=1.f-smoothstep(pane.zw-aa,pane.zw+aa,abs(fract(uv)-.5f));
    const float blur=smoothstep(.64f,3.2f,fp_8);
    const float opening=mix(face.x*face.y,4.f*pane.z*pane.w,blur);
    const float group=noise(floor(uv*float2(tower?.22f:.5f,1))+floor(p_41.xz*.014f),noise_tex,repeat_samp);
    const float bulb=noise(floor(uv)+float2(311,151),noise_tex,repeat_samp);
    const float level=smoothstep(.46f,.69f,.71f*group+.29f*bulb);
    const float3 tint=mix(float3(1,.512,.213),float3(.52,.72,1),smoothstep(.48f,.86f,bulb)*(k_4>=57?.94f:.26f));
    return mix(tint*level,float3(.34,.227,.163),blur)*opening*mix(1.04f,.21f,blur);
""")
    k=body(k,'kovik_surface',"""
    using namespace metal;
    const float k=k_5, fp=fp_9;
    const float3 p=p_42,n=n_14;
    const float u=dot(p.xz,normalize(float2(n.z,-n.x)+.00001f));
    if(k==60.f){
        const float2 q=float2(u*2.9f,p.y*4.6f);
        const float2 c=abs(fract(q)-.5f);
        const float grain=noise(floor(q),noise_tex,repeat_samp);
        const float tile=.88f+.23f*grain-.16f*(1.f-smoothstep(.02f,.13f,c.y))+.10f*smoothstep(.3f,.5f,c.x);
        const float weight=mix(1.f,tile,1.f-smoothstep(.07f,.38f,fp));
        return land_radiance(albedo_1*weight,p,n,d_2,sun_3,3.5f,albedo_1,g,height_tex);
    }
    if(k==59.f){
        const float2 q=float2(u,p.y-42.69f)/float2(1.62f,4.06f);
        const float2 c=abs(fract(q)-.5f);
        const float edge=min(.15f,fp*.21f);
        const float seam=curb_line(.5f-c.x,.029f,fp*.58f);
        const float band=mix(max(seam,smoothstep(.36f-edge,.41f+edge,c.y)),.25f,smoothstep(.32f,2.1f,fp));
        const float3 light=facade_glass(p,n,albedo_1,sun_3,fp,true,g,noise_tex,repeat_samp,height_tex,vehicleColors,nativeVehicle,nativeScene,surfaceColors,nativeRelief,ridge_mask,_buffer_sizes);
        const float3 glass=light*(.93f+.15f*noise(floor(q)*.47f,noise_tex,repeat_samp));
        return mix(glass,glass*.46f+albedo_1*.12f,band);
    }
    const float4 pane=kovik_pane(k);
    const float2 uv=float2(u,p.y-22.25f)/pane.xy;
    const float2 f=abs(fract(uv)-.5f);
    const float2 aa=clamp(.47f*fp/pane.xy,float2(.002),float2(.39));
    const float2 cut=1.f-smoothstep(pane.zw-aa,pane.zw+aa,f);
    const float2 frame=1.f-smoothstep(pane.zw+.038f-aa,pane.zw+.038f+aa,f);
    const float2 bars=1.f-smoothstep(.009f-aa,.017f+aa,f);
    const float area=4.f*pane.z*pane.w, blur=smoothstep(.49f,2.44f,fp);
    const float face=mix(cut.x*cut.y,area,blur);
    const float casing=mix(frame.x*frame.y,area+.074f,blur);
    const float wood=max(bars.x,bars.y)*(1.f-smoothstep(.07f,.48f,fp));
    const float3 trim=k>=57.f?float3(.075,.084,.085):float3(.64,.605,.518);
    const float lintel=1.f-smoothstep(.01f,.043f+min(.2f,fp*.25f),abs(fract(uv.y)-.168f));
    const float3 coat=albedo_1*(.92f+.16f*noise(float2(u,p.y)*.28f,noise_tex,repeat_samp))*(1.f-.24f*lintel*(1.f-blur));
    const float3 plaster=land_radiance(mix(coat,trim,casing),p,n,d_2,sun_3,3.5f,albedo_1,g,height_tex);
    const float paneNoise=mix(noise(floor(uv)+floor(p.xz*.021f),noise_tex,repeat_samp),.5f,blur);
    const float incidence=sat(dot(n,g.sun.xyz));
    const float3 aperture=float3(.02,.044,.066)*(.56f+paneNoise)*(1.f+incidence*sun_3*.35f);
    return mix(plaster,mix(aperture,trim*(.135f+.68f*sun_3*incidence),wood),face);
""")
    add('K',k)
    # L: no CityHit or redundant surface lookup for binary sunlight. Same queries and limits.
    l=section(j,'    metal::float4 _e64 = g.sun;\n    CityHit _e67 = city_query','\n}',"""
    if(g.optics.x<.5f) return 1.f;
    using namespace metal::raytracing;
    ray r;
    r.origin=p_22+metal::float3(0,.12f,0); r.direction=g.sun.xyz;
    r.min_distance=.58f; r.max_distance=1150.f;
    intersector<triangle_data> first;
    first.assume_geometry_type(geometry_type::triangle);
    first.force_opacity(forced_opacity::opaque);
    first.accept_any_intersection(true);
    const auto candidate=first.intersect(r,nativeScene);
    if(candidate.type==intersection_type::none) return 1.f;
    float distance=candidate.distance;
    if(distance>.84f*1150.f) distance=nativeHit(r.origin,r.direction,1150.f,.58f,nativeScene).x;
    return 1.f-.94f*(1.f-metal::smoothstep(.84f*1150.f,1150.f,distance))*(1.f-metal::smoothstep(2250.f,3250.f,dist_4));
""")
    add('L',l)
    # M: specialize only water, preserve the entire glass path.
    signature=j[j.index('Bounce scene_ray(\n'):j.index('    Bounce hit_3 = Bounce {12600.0')].replace('Bounce scene_ray(', 'inline Bounce reflectWater(')
    m=sub(j,'metal::float3 water_radiance(\n',signature+"""
    using namespace metal;
    const float3 pos=p_18, dir=r_3;
    Bounce h={12600.f,{},float3(0),0.f};
    if(g.optics.x<.5f) return h;
    if(g.canopy_origin.z<.5f) h=flying(pos,dir,h,g,vehicleColors,nativeVehicle,_buffer_sizes);
    if(abs(pos.z)<7750.f){
        const float maxD=mix(500.f,1100.f,1.f-smoothstep(650.f,2450.f,dist_2));
        const float cap=min(maxD,h.d);
        const CityHit c=city_ray(pos,dir,cap,g,nativeScene,surfaceColors,_buffer_sizes);
        if(c.d<cap) h=Bounce{c.d,{},building_light(pos,dir,c,fp_1,dist_2,g),1.f-smoothstep(.8f*maxD,maxD,c.d)};
    }
    if(dir.y>0.f && dir.y<=.78f && h.d>6.f){
        const float2 t=reliefHit(pos,dir,h.d,6.f,nativeRelief);
        if(t.y>=0.f && pos.y+t.x*dir.y>pos.y+.26f)
            h=terrainReturn(pos,dir,t.x,true,g,noise_tex,repeat_samp,height_tex,ridge_mask);
    }
    h.weight*=exp(-h.d*(g.atmosphere.x>0.f?3.912f/max(1.f,g.atmosphere.x):.000035f));
    return h;
}
metal::float3 water_radiance(
""")
    m=body(m,'water_radiance',"""
    using namespace metal;
    const float3 sky=skyBase(float3(r_4.x,max(.018f,r_4.y),r_4.z),g);
    if(g.optics.x<.5f || g.origin.w>.5f || dist_3>=3900.f || r_4.y<=0.f) return sky;
    const Bounce b=reflectWater(p_19+float3(0,.04f,0),r_4,dist_3*.001f,dist_3,true,g,noise_tex,repeat_samp,height_tex,vehicleColors,nativeVehicle,nativeScene,surfaceColors,nativeRelief,ridge_mask,_buffer_sizes);
    return mix(sky,b.rgb,b.weight*(1.f-smoothstep(2350.f,3900.f,dist_3)));
""")
    m=section(m,'        metal::float2 slopeRT =','\n    }\n    metal::float3 _e1105 = c_2;',"""
        using namespace metal;
        const float2 slope=mix(delta_5*.44f+chop*.16f,chop,smoothstep(62.f,240.f,dist_16));
        const float3 normal=normalize(float3(slope.x,1,slope.y));
        const float3 rayRT=reflect(-v_39,normal);
        const Bounce hit=reflectWater(g.origin.xyz+s_9.p+float3(0,.035f,0),rayRT,dist_16*.001f,dist_16,true,g,noise_tex,repeat_samp,height_tex,vehicleColors,nativeVehicle,nativeScene,surfaceColors,nativeRelief,ridge_mask,_buffer_sizes);
        coverage=hit.weight*(1.f-smoothstep(2350.f,3900.f,dist_16));
        const bool litWater=period_has(PERIOD_LIT_WATER,g);
        const float spec=litWater ? specular : .042f+.91f*pow(1.f-sat(dot(v_39,normal)),3.8f);
        const float3 tinted=hit.rgb*exposure_5*(litWater?mirrorTint:float3(.77,.88,.94));
        c_2=mix(c_2,mix(mix(body,tinted,spec),whitecap,foam),coverage);
""")
    add('M',m)
    for p,gain in enumerate(['1.0f','.24f','.12f','0.f']):
        n=body(j,'at_night','    return '+('true' if p==3 else 'false')+';')
        n=body(n,'period_has','    return (bit & '+('31u' if p==2 else '0u')+')!=0u;')
        n=n.replace('g.sun.w;',gain+';').replace('g.optics.y;','1.f;').replace('g.optics.x;','1.f;')
        add('N',n,p)
    o=sub(j,'lit = albedo * (metal::max(_e222, metal::float3(0.036)) + diffuse);',
          'lit = metal::float3(metal::half3(albedo) * (metal::max(metal::half3(_e222),metal::half3(0.036h)) + metal::half3(diffuse)));')
    o=sub(o,'return metal::mix(_e250, metal::mix(aperture, sash, wood_1), mask_3);',
          'return metal::float3(metal::mix(metal::half3(_e250),metal::mix(metal::half3(aperture),metal::half3(sash),half(wood_1)),half(mask_3)));')
    o=sub(o,'return (metal::mix(shade_3 * level, metal::float3(0.34, 0.227, 0.163), blur) * mask_2) * metal::mix(1.04, 0.21, blur);',
          'return metal::float3(metal::mix(metal::half3(shade_3)*half(level),metal::half3(.34h,.227h,.163h),half(blur))*half(mask_2)*metal::mix(1.04h,.21h,half(blur)));')
    add('O',o)
    p=section(j,'    metal::float4 _e131 = g.sun;\n    float _e134 = sat(metal::dot(n_3','\n    if (((_e19 > 0.0)',"""
    {
        using namespace metal;
        const float beam=sat(dot(n_3,g.sun.xyz))*visibility;
        if(architectural_surface(part_1)){
            const float side=(1.f-_e8)*sat(1.f-g.climate.x*.39f);
            ambient*=mix(float3(1),float3(.84,.94,1.06),side*(1.f-smoothstep(0.f,.42f,beam)));
        }
        const float dusk=twilight(g);
        ambient*=late_fill(g);
        ambient*=1.f-dusk*(.51f-.42f*smoothstep(0.f,.37f,beam));
        ambient*=1.f-.26f*(1.f-sat(visibility))*(.46f+.54f*_e8);
        const float low=(1.f-smoothstep(.13f,.59f,g.sun.y))*(1.f-sat(g.climate.x));
        lit=albedo*(max(ambient,float3(.036f))+sunColor(g)*((1.38f+.87f*low+.59f*dusk)*beam));
    }""")
    add('P',p)
    return code
