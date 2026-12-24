    // M02 lakes and rivers. Same inputs, terms and order as Build 210; noise
    // reads are skipped only where their weight is exactly zero.
    let strong=period_has(PERIOD_STRONG_WAVES);
    let lit_water=period_has(PERIOD_LIT_WATER);
    let falls=s.paint.w>.5;
    let a=carrier(p.xz,g.eye.w,vec4f(.106,.069,.043,.026),vec4f(.198,.276,.236,.406),vec4f(-.144,-.118,-.279,.082),vec4f(1.54975736,1.71599376,1.89336753,2.01575851),vec4f(3.24,1.36,4.91,.77));
    let flow=sat(s.paint.x);
    let rapid=flow*smoothstep(.06,.42,s.paint.y);
    // Integrate noise over two alternating bounded phases. A single
    // displacement proportional to absolute time stretches at river bends.
    let current=vec2f(cos(s.paint.z),sin(s.paint.z))*(2.4+5.8*rapid)*flow;
    let phase=fract(g.eye.w*.24);
    let advect=current*(phase-.5)*4.16667;
    let next=current*(fract(phase+.5)-.5)*4.16667;
    let weight=abs(phase*2.-1.);
    // The advected stream feeds the current ripples and braid (flow>0), the
    // strong-wave jitter and the falls. Still water without them never reads it.
    var stream=0.;
    if flow>0. || strong || falls {
       stream=mix(noise((p.xz-advect)*.115),noise((p.xz-next)*.115),weight);
    }
    // Wavelets fade out completely at 675 m.
    var ripples=vec2f(0.);
    if dist<675. {
       let micro=gradient((p.xz+vec2f(-.31,.24)*g.eye.w)/298.)*.14+
                 gradient((rotate(p.xz,1.6)+vec2f(.27,-.11)*g.eye.w)/95.)*.052;
       ripples=(micro*mix(.44,1.,flow)+current*(stream-.5)*.055)*(1.-smoothstep(95.,675.,dist));
    }
    let wind=select(1.,mix(1.62,1.,flow),strong);
    let jitter=select(1.,(.52+.64*stream)*(1.-.80*smoothstep(300.,1800.,dist)),strong);
    let slopes=vec3f(-a.y,0.,-a.z)*mix(.42,.85,flow)*jitter+vec3f(ripples.x,0.,ripples.y);
    let incoming=normalize(s.p-g.eye.xyz);
    // The high lake uses downward-facing vertices. Always orient the normal
    // before perturbing it, and prefilter subpixel wavelets in plan view.
    let water_n=normalize(select(-s.n,s.n,s.n.y>=0.)+slopes*wind*(1.-.64*smoothstep(.7,5.,footprint)));
    let mirror_ray=reflect(incoming,water_n);
    let depth=max(0.,p.y-bed(p.xz));
    let nv=sat(dot(-incoming,water_n));
    // Approximate the refracted return path and the downwelling light path.
    // Coefficients are artistic, in inverse metres. Sediment shortens the
    // clear path in rivers. Only the bottom term inherits the bed colour.
    let optical=depth*(1.+inverseSqrt(.44+.56*nv*nv));
    let sediment=smoothstep(.02,.45,flow);
    let transmission=exp(-optical*mix(vec3f(.33,.155,.147),vec3f(.64,.39,.44),sediment));
    let bottom=mix(vec3f(.172,.157,.118),vec3f(.113,.112,.085),sediment);
    let scatter=mix(vec3f(.009,.033,.046),vec3f(.015,.039,.038),sediment);
    var fill=vec3f(.70,.34,.62);
    if !lit_water {fill=mix(vec3f(1.),vec3f(.61,.48,.63),twilight());}
    let floor=mix(scatter,bottom,transmission)*fill;
    let braid=mix(noise(p.xz*.087+.08*vec2f(a.y,a.z)),stream,flow);
    var foam=(1.-smoothstep(.16,.91,depth))*smoothstep(.46,.81,braid)*(.34+.23*sin(a.x*4.+g.eye.w));
    // Riffles scale with rapid, which is 0 on still water.
    if rapid>0. {
       let riffles=rapid*mix(noise((p.xz-advect)*vec2f(.31,.135)),noise((p.xz-next)*vec2f(.31,.135)),weight)*smoothstep(.38,.74,braid);
       let whitewater=smoothstep(.55,.81,stream)*(.48+.52*noise(p.xz*.54+vec2f(a.x)));
       foam=max(foam,riffles*whitewater*(.2+.56*(1.-smoothstep(1.,7.,depth))));
    }
    let grazing=1.-nv;
    let fresnel=(.046+.83*pow(grazing,4.))*(1.-.58*rapid);
    let froth_color=select(vec3f(.62,.75,.76),vec3f(.50,.36,.51),lit_water);
    if period_has(PERIOD_COAST_SPRAY) && flow<.95 && depth<4.2 && dist<1960. {
       foam=max(foam,shore_wash(p.xz,depth,dist,1.,braid)*(1.-flow));
    }
    // Reflected sky and scene keep full strength without a solar umbra.
    let exposure=select(select(mix(.65,1.,sat(light*vis)),water_light(light*vis),lit_water),1.,nosun);
    let shade_lake=mix(select(.26,.115,period_has(PERIOD_LIT_WATER)),1.,light*vis);
    let shore=water_radiance(p,mirror_ray,dist)*exposure;
    let foot=abs(p.xz-vec2f(-7936.,4912.));
    let pier=min(max(foot.x-18.,foot.y-4.),max(foot.x-2.5,abs(p.z-4948.)-32.));
    let pitch=clamp(round((p.x+7936.)/4.8+2.5),0.,5.);
    let mooring=p.xz-vec2f(-7936.+4.8*(pitch-2.5),4905.2);
    let hull=length(mooring*vec2f(1.04,.41));
    let hull_ao=.44+.56*smoothstep(.32,1.39,hull+.42*a.x);
    let contact=(.64+.36*smoothstep(-1.,2.56,pier+.53*a.x))*hull_ao;
    let lake=mix(floor*(.95+.10*braid)*shade_lake,shore,fresnel)*contact;
    let rim=pow(sat(dot(mirror_ray,g.sun.xyz)),465.)*.93*select(1.,smoothstep(.04,.45,vis),lit_water);
    var surface=mix(lake+rim*sunColor()*light*vis,froth_color*shade_lake,foam);
    if falls {
       // Vertical advection on falling water, outgoing breakers on the pool.
       let plunge=smoothstep(.52,2.5,s.paint.y)*smoothstep(.14,.7,flow);
       // Avoid multiplying interpolated directions by kilometre-scale positions.
       let east=p.x>7300.;
       let upper=p.z< -5700.;
       let pivot=select(select(select(vec2f(5637.,-4207.),vec2f(5071.,-7345.),upper),vec2f(9048.,-4722.),east),vec2f(3276.,-4989.),p.x<3500.);
       let lateral=select(select(select(vec2f(.985,.173),vec2f(.982,.189),upper),vec2f(.841,.541),east),vec2f(.90,.436),p.x<3500.);
       let crossflow=dot(p.xz-pivot,lateral)+1.6*noise3(p*.04+vec3f(0.,g.eye.w*.45,0.));
       let burst=sat(s.paint.w-1.);
       let seam=noise(vec2f(crossflow*.081,p.y*.009+g.eye.w*.23));
       let rope=noise(vec2f(crossflow*.32+seam,(p.y+31.*g.eye.w)*.042));
       let lace=noise(vec2f(crossflow*.77+.33*seam,(p.y+47.*g.eye.w)*.078));
       let strands=smoothstep(.22,.79,.42*seam+.38*rope+.20*lace);
       let aerated=mix(vec3f(.037,.144,.165),vec3f(.53,.67,.725),.07+.89*strands);
       let wash=smoothstep(.034,.29,s.paint.y)*flow;
       let breaking=smoothstep(.44,.82,stream+.18*(braid-.5)+.22*(lace-.5));
       surface=mix(surface,vec3f(.52,.68,.73)*shade_lake,wash*breaking*.57);
       let froth=smoothstep(.17,.81,burst*1.28+.49*(stream-.45))*smoothstep(.01,.16,burst);
       let spray=smoothstep(.22,.76,noise(p.xz*.16+g.eye.w*.83)+.44*(stream-.5));
       surface=mix(surface,vec3f(.57,.73,.77)*shade_lake,froth*(.51+.49*spray));
       surface=mix(surface,aerated*mix(.38,1.,light*vis),plunge);
       if sunset() {surface*=vec3f(1.03,.67,.84);}
    }
    return tonemap(fog(surface,s.p));
