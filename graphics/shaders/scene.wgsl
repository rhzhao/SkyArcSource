@group(2) @binding(0) var reflected:texture_2d<f32>;
@vertex fn district_vs(v:MeshIn)->@builtin(position) vec4f{return g.district*vec4f(v.p-g.origin.xyz,1.);}
@vertex fn land_vs(v:MeshIn)->Surface{
 var world=v.p;var normal=v.n;
 if v.part==2.{
   // Stable, world-anchored thinning before falling back to the canopy texture.
   let fade=smoothstep(2720.,3430.,distance(g.origin.xyz,v.p));
   if fade>v.c.z {return Surface(vec4f(0.,0.,-1.,1.),v.p,v.n,v.c,world,v.part);}
 }
 if v.part>9.5{
   let k=i32(v.part)-10;
   let park=k/16;let i=f32((k%16)/4);let j=f32(k%4);
   var farm=vec4f(-855.,8490.,-448.,-475.);
   if park==1{farm=vec4f(1820.,9360.,421.,453.);}
   if park==2{farm=vec4f(-2690.,5280.,457.,480.);}
   let centre=farm.xy+vec2f(i*farm.z+j*31.,j*farm.w-i*79.);
   let a=hash(v.part)*6.28+g.eye.w*(.77+.11*hash(v.part+.3));
   let pos=vec3f(rotate(v.p.xy,a),v.p.z)+vec3f(0.,128.,8.31);
   let xz=rotate(pos.xz,-.486)+centre;
   world=vec3f(xz.x,pos.y,xz.y);
   let n=vec3f(rotate(v.n.xy,a),v.n.z);let nn=rotate(n.xz,-.486);
   normal=vec3f(nn.x,n.y,nn.y);
 }else if v.part==6.{
   world.y+=swell(round(v.p.xz/10.)*10.,g.eye.w).x*.5;
 }
 // Compass-aligned samples of the height field cast broad, soft terrain
 // shadows without rasterising the mountain range a second time.
 var payload=v.c;
 if v.part==0.{
   var occ=0.;
   var t=46.;
   for(var i=0; i<9;i++){
      let q=world+g.sun.xyz*t;
      occ=max(occ,smoothstep(-.025,.055,(bed(q.xz)-q.y-1.2)/t));
      t*=1.745;
   }
   payload.w=occ;
 }
 let p=world-g.origin.xyz;
 return Surface(g.vp*vec4f(p,1.),p,normal,payload,world,v.part);
}
fn runway(c:vec3f,q:vec2f,grit:f32,dist:f32)->vec3f{
 let p=abs(q);
 let field=g.pavement[0];let taxi=g.pavement[1];let crossway=g.pavement[2];
 if p.x>taxi.z||p.y>taxi.w{return c;}
 let asphalt=vec3f(.082,.098,.115)*(grit*.37+.81);
 var color=c;
 if p.x<field.z&&p.y<field.w {
   color=asphalt;
   if p.x>41.||p.y>1580.{color*=1.28;}
   let lane=fract((q.y+5.)/47.)<.57;
   let bars=p.y>1532.&&p.y<1564.&&p.x<35.&&fract(p.x*.18)>.31;
   let mark=p.y>1230.&&p.y<1283.&&abs(p.x-18.)<4.;
   let shortmark=abs(p.x-22.)<4.&&abs(p.y-1410.)<9.;
   let wheels=exp(-.17*sq(p.x-3.7))*(1.-smoothstep(0.,600.,abs(p.y-970.)));
   color*=1.-.43*wheels;
   if abs(p.x-38.)<.49||(lane&&p.x<.65)||bars||mark||shortmark{
      color=mix(color,vec3f(.82,.80,.683),.89*(1.-smoothstep(1400.,3800.,dist)));
   }
 }else if abs(p.x-taxi.x)<taxi.y||abs(p.y-crossway.x)<taxi.y||abs(p.y-crossway.y)<taxi.y{
    color=asphalt*1.35;
    if abs(p.x-taxi.x)<.4{color=vec3f(.82,.56,.09);}
 }
 return color;
}
@fragment fn land_fs(s:Surface)->@location(0) vec4f{
 let p=s.local;if g.origin.w>.5&&p.y<0.{discard;}let n=normalize(s.n);let dist=length(s.p-g.eye.xyz);
 let sun=g.sun.xyz;var vis=shadow(s.p,.0004)*district_shadow(s.p);
 let footprint=max(.01,length(fwidth(p)));
 var c=s.paint.rgb;
 let shade=fbm(p.xz*.00073);
 let light=(.9+.1*shade)*sun_visibility(p);
 if s.part==7.{
    let a=packet(p.xz,g.eye.w,vec4f(.106,.069,.043,.026),vec4f(.198,.276,.236,.406),vec4f(-.144,-.118,-.279,.082),vec4f(3.24,1.36,4.91,.77));
    let mirror_ray=reflect(normalize(s.p-g.eye.xyz),normalize(vec3f(-a.y,1.,-a.z)));
    return tonemap(fog(mix(vec3f(.007,.185,.168),skyBase(mirror_ray),.36),s.p));
 }else if s.part==2.{
    let u=abs(s.paint.x);let t=s.paint.y;let k=s.paint.z;
    let branch=vec2f(s.paint.x*5.7+k*67.,(t+u*.18)*15.+k*27.);
    let frond=noise(branch)+.57*noise(branch*2.01);
    let fir=pow(1.-t,.84)*(.76+.27*k);
    let pine=sqrt(sat(1.-sq((t-.594)*2.49)))*(.51+.37*k);
    let crown=select(fir,pine,k>.77)*(.685+.39*frond);
    let root=abs(s.paint.x)<.041&&t<.42;
    if (u>crown||t<.092+.12*k)&&!root{discard;}
    let grade=(.34+.81*t+.11*k)*(.35+.71*frond)*(.83+.17*s.paint.x);
    c=mix(vec3f(.008,.033,.021),vec3f(.052,.104,.026),k*k)*grade;
    if root&&t<.22{c=vec3f(.034,.023,.015);}
 }else if s.part<.5 {
   let v=fbm((p.xz+vec2f(p.y*.21,p.y*.14))*.026);let rock=smoothstep(.196,.517,1.-n.y+.16*v);
   let coarse=fbm(p.xz*.0031);
   let fields=mix(vec3f(.067,.133,.047),vec3f(.36,.32,.137),coarse*coarse);
   c=mix(fields,vec3f(.013,.066,.042),smoothstep(.46,.66,v*.41+coarse*.59));
   c=mix(c,vec3f(.148,.136,.115)*(.53+v*.97),rock);
   c=mix(c,vec3f(.828,.84,.887),smoothstep(1030.,1370.,p.y-400.*rock+(v-.5)*262.));
   c=mix(vec3f(.61,.467,.261)*(.79+.26*v),c,smoothstep(.55,5.8,p.y+2.*coarse));
   let rock_detail=fbm(vec2f(p.x*.031+p.z*.026,p.y*.064+sin(p.z*.004)*.66));
   let cliff=fbm(vec2f((p.z+p.x*.67)*.018,p.y*.009+coarse));
   let strata=fbm(vec2f((p.x-p.z)*.02,(p.y+p.x*.037+p.z*.17)*.151));
   c*=.4+v*.45+rock_detail*.27;
   c*=mix(1.,.49+cliff*.52+strata*.44,rock);
   let grove=(1.-smoothstep(.31,.58,1.-n.y))*smoothstep(15.,100.,p.y)*(1.-smoothstep(760.,1190.,p.y));
   c=mix(c,vec3f(.013,.067,.034)*(.48+noise(p.xz*.25)*.91),grove*smoothstep(.32,.65,coarse));
   let gulley=fbm(vec2f((p.x*.75-p.z)*.0065+coarse*.82,(p.y+p.z*.26)*.019));
   let canopy=noise(p.xz*.134+coarse)+.39*noise(p.xz*.284);
   let local=mix(1.,.32+.99*canopy,grove);
   c*=local*(.75+.43*gulley)*(.88+.22*cliff);
   c*=1.-.38*smoothstep(.42,.76,rock_detail)*rock;
   vis*=1.-.84*s.paint.w;
   c*=1.-.2*s.paint.w;
   c=runway(c,p.xz-g.pavement[0].xy,noise(p.xz*.84),dist);
   if dist<380.{c*=.92+noise(p.xz*3.31)*.16;}

 }else if s.part<1.5&&n.y<.7{
   // Filter the facade by pixel footprint. Subpixel panes converge to
   // a stable mean glass coverage instead of switching off in the distance.
   let k=s.paint.w;
   let uv=vec2f((p.x+p.z)*(.254+.09*k),p.y*.292);
   let brick=abs(fract(uv)-.5);
   let radius=clamp(footprint*.127,.003,.35);
   let mask=1.-smoothstep(vec2f(.416,.32)-radius,vec2f(.416,.32)+radius,brick);
   let blur=smoothstep(.92,4.3,footprint);
   let glazing=select(.73,.39,k>.69);
   let window=mix(mask.x*mask.y,glazing,blur);
   let view=normalize(s.p-g.eye.xyz);
   let reflectedSky=skyBase(reflect(view,n));
   let paneColor=vec3f(.022,.052,.079)+reflectedSky*(.086+.11*k)+.082*mix(noise(floor(uv)),.5,blur);
   let stripe=1.-smoothstep(.19,.22,abs(fract(p.y*.028+k)-.5));
   c=mix(c,paneColor,window)*(.8+.2*smoothstep(8.,62.,p.y))*(1.-.153*stripe);
   if k<.21{ c*=vec3f(1.38,.88,.71); }
 }else if s.part==4.{return tonemap(vec3f(2.,1.23,.31));}
 let diffuse=select(sat(dot(n,sun)),.51,s.part==2.);
 let lit=c*(sunColor()*diffuse*light*vis*1.34+vec3f(.189,.249,.30)*(.68+.32*sat(n.y)));
 return tonemap(fog(lit,s.p));
}

fn ocean(p:vec2f,dist:f32)->vec3f{
 if dist>=1008.{return vec3f(0.);}
 return swell(p,g.eye.w)*(1.-smoothstep(690.,1008.,dist));
}
fn grid_axis(v:f32)->f32{return v*(65.+v*v*(850.+v*v*v*v*35000.));}
@vertex fn sea_vs(@builtin(vertex_index) i:u32)->Surface{
 let uv=vec2f(f32(i%385u),f32(i/385u))/192.-1.;
 let xz=vec2f(grid_axis(uv.x),grid_axis(uv.y))+g.eye.xz;
 let xy=xz+g.origin.xz;
 let d=length(xz-g.eye.xz);
 let water=ocean(xy,d);
 let depth=-bed(xy);
 let k=smoothstep(-.8,7.,depth);
 let p=vec3f(xz.x,water.x*(.15+.85*k)-g.origin.y,xz.y);
 let norm=vec3f(-water.y,1.,-water.z);
 return Surface(g.vp*vec4f(p,1.),p,norm,vec4f(depth,0.,0.,0.),vec3f(xy,water.x),0.);
}
fn gradient(u:vec2f)->vec2f{
 let v=u*256.;
 let x=noise(v+vec2f(.43,.0))-noise(v-vec2f(.43,.0));
 let y=noise(v+vec2f(.0,.43))-noise(v-vec2f(.0,.43));
 return vec2f(x,y);
}
@fragment fn sea_fs(s:Surface)->@location(0) vec4f{
 let xz=s.local.xy;let v=normalize(g.eye.xyz-s.p);
 let ray=g.eye.xyz-s.p;let dist=length(ray);
 let drift=vec2f(-.737,.166)*g.eye.w;
 let broad=fbm(xz*.023);
 let w=(xz+drift+vec2f(.31,.51)*broad);
 let u=rotate(xz,.78)-drift*.85;
 var rough=vec2f(0.);var shortwave=vec2f(0.);
 if dist<760.{rough=gradient(w/410.)*.19+gradient(u/173.)*.14;}
 if dist<154.{shortwave=gradient(w/62.)*.091+gradient((u+drift*.71)/23.)*.054;}
 let slope=rough*(1.-smoothstep(145.,760.,dist))+shortwave*(1.-smoothstep(16.,154.,dist));
 var distant=vec3f(0.);
 if dist>90.{distant=ocean(xz,dist);}
 let delta=mix(s.n.xz,-distant.yz,smoothstep(90.,190.,dist))*(1.-smoothstep(370.,2300.,dist))+
    gradient(xz/3300.+drift*.00023)*smoothstep(150.,1200.,dist)*.055;
 let wind=rotate(xz,.63)*vec2f(1.,3.1)+drift;
 var catspaw=vec2f(0.);
 if dist>160.&&dist<8400.{catspaw=gradient(wind/2360.)*.044+gradient(wind/7400.)*.029;}
 let glint=smoothstep(160.,563.,dist)*(1.-smoothstep(2100.,8400.,dist));
 let slopes=(delta+slope*(.61+.23*broad))*(1.-.83*smoothstep(55.,690.,dist));
 let chop=slopes+glint*catspaw*(.29+.88*broad);
 let n=normalize(vec3f(chop.x,1.,chop.y));
 let nv=sat(dot(n,v));let r=reflect(-v,n);
 let sky=skyBase(vec3f(r.x,max(.018,r.y),r.z));
 let light=g.sun.xyz;let foamNoise=fbm(w*.52);
 let depth=s.paint.x;
 let absorb=mix(vec3f(.039,.287,.298),vec3f(.003,.043,.079),smoothstep(.4,17.,depth));
 let fres=.022+.955*pow(1.-nv,4.35);
 let scattering=vec3f(.005,.087,.066)*smoothstep(-.22,.92,s.local.z)*(.38+sat(dot(v,-light)));
 var c=mix(absorb*(.49+.56*broad)+scattering,sky*(.36+.177*broad),fres);
 let shine=sat(dot(r,light));
 c+=sunColor()*(pow(shine,210.)*.63+pow(shine,950.)*4.78+pow(shine,5500.)*14.);
 let surf=(1.-smoothstep(.9,4.2,depth))*(.55+.45*sin(depth*3.8+g.eye.w*2.11+broad*5.3));
 let breaking=smoothstep(.88,1.55,s.local.z+.136*broad)*smoothstep(.54,.85,foamNoise)*.62;
 let foam=sat((surf+breaking*(1.-smoothstep(56.,206.,dist)))*smoothstep(.26,.66,foamNoise)*1.23);
 c=mix(c,vec3f(.784,.895,.859),foam);
 let vis=mix(.64,1.,shadow(s.p,.00018));
 let uv=s.clip.xy/g.size.xy;
 let warp=vec2f(dot(chop,vec2f(g.vp[0].x,g.vp[2].x)),dot(chop,vec2f(g.vp[0].y,g.vp[2].y)));
 let lookup=clamp(uv+warp*vec2f(.079,.134)+vec2f(0.,s.local.z*.009),vec2f(.002),vec2f(.998));
 let mirror=textureSampleLevel(reflected,repeat_samp,lookup,0.).rgb;
 let smudge=vec2f(.0005,.0018+.0017*broad);
 let blur=.5*(textureSampleLevel(reflected,repeat_samp,lookup+smudge,0.).rgb+
      textureSampleLevel(reflected,repeat_samp,lookup-smudge,0.).rgb);
 let reflection=mix(mirror,blur,.61*glint);
 let value=tonemap(fog(c*vis,s.p)).rgb;
 let factor=(1.-smoothstep(1180.,1900.,g.origin.y))*sat((.163+.72*fres)*(1.-foam)*(1.-.75*smoothstep(.967,.999,shine)));
 return vec4f(mix(value,reflection*vec3f(.71,.84,.91),factor),1.);
}
