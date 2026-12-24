// Physical panels in the eye-relative seat frame. The optical combiner
// is a separate transparent surface. No screen-space helmet overlay.
fn deck_vertex(p:vec3f,n:vec3f,paint:vec4f,part:f32)->Surface{
 let l=(g.body*vec4f(p+g.seat.xyz,0.)).xyz;
 return Surface(g.vp*vec4f(l,1.),l,(g.body*vec4f(n,0.)).xyz,paint,p,part,vec2f(0.));
}
@vertex fn deck_vs(v:MeshIn)->Surface{
 var p=v.p;
 if v.part==23. {p.z+=(g.controls.w-.5)*.062;}
 if v.part==16. {p.x+=g.controls.y*(p.y+.48)*.21;p.z+=g.controls.x*(p.y+.48)*.23;}
 if v.part==17. {p.z+=(.5-g.panel.w)*.135;}
 return deck_vertex(p,v.n,v.c,v.part);
}
fn line2(q:vec2f,start:vec2f,end:vec2f,width:f32)->f32{
 let ab=end-start;
 let closest=start+ab*sat(dot(q-start,ab)/max(.000001,dot(ab,ab)));
 return 1.-smoothstep(width*.45,width,length(q-closest));
}
fn digit(q:vec2f,n:u32)->f32{
 if any(abs(q)>vec2f(.47,.74)){return 0.;}
 let flags=array<u32,10>(63u,6u,91u,79u,102u,109u,125u,7u,127u,111u)[min(n,9u)];
 let u=abs(q);
 let horizontal=select(select(8u,1u,q.y>0.),64u,u.y<.28);
 let vertical=select(select(16u,32u,q.y>0.),select(4u,2u,q.y>0.),q.x>0.);
 let h=length(vec2f(max(0.,u.x-.21),min(u.y,abs(u.y-.565))));
 let v=length(vec2f(abs(u.x-.314),max(0.,abs(u.y-.28)-.166)));
 return 1.-smoothstep(.056,.101,min(select(1.,h,(horizontal&flags)!=0u),select(1.,v,(vertical&flags)!=0u)));
}
fn readout(q:vec2f,value:f32,count:i32)->f32{
 if abs(q.y)>.75||abs(q.x)>f32(count)*.5{return 0.;}
 let x=f32(count)*.5-q.x;
 return digit(vec2f(fract(x)*-1.+.5,q.y),u32(round(abs(value))/pow(10.,floor(x)))%10u);
}
const mint=vec3f(.055,1.,.57);
const cyan=vec3f(.108,.736,1.);
const amber=vec3f(1.,.452,.037);
// Four atlas cells, measured from the centre of the label in panel coordinates.
fn label4(p:vec2f,chars:vec4u)->f32{
 let q=vec2f(p.x/.107+2.,.5-p.y/.206);
 if q.x<0.||q.x>=4.||q.y<.03||q.y>.97{return 0.;}
 let k=chars[u32(q.x)]-32u;
 let glyph=vec2f(f32(k%16u),f32(k/16u));
 let uv=vec2f(.128+fract(q.x)*.744,q.y);
 return textureSampleLevel(letters,repeat_samp,(glyph+uv)/vec2f(16.,6.),0.).r;
}
fn signed4(p:vec2f,v:f32)->f32{
 let r=readout(p/.154,v,4);
 let local=p+vec2f(.40,0.);
 let plus=select(.0,line2(local,vec2f(0.,-.047),vec2f(0.,.047),.017),v>=0.);
 return max(r,max(plus,line2(local,vec2f(-.056,0.),vec2f(.056,0.),.017)));
}
fn display(u:vec2f,id:f32)->vec3f{
 let b=vec3f(.002,.011,.024);
 var c=b;
 let r=length(u);
 let box=max(abs(u.x),abs(u.y));
 let grid=abs(fract(u*4.+.5)-.5);
 let cross=max(line2(u,vec2f(-.25,0.),vec2f(.25,0.),.016),line2(u,vec2f(0.,.1),vec2f(0.,-.093),.024));
 let white=vec3f(.68,.87,.92);
 if id==11. {
    let map=g.origin.xz+rotate(vec2f(u.x,-u.y)*g.page.x*1000.,g.panel.z);
    let h=bed(map);
    let relief=sat(.45+(bed(map+vec2f(34.,-23.))-h)*.033);
    let slope=vec3f(.024,.129,.087)+vec3f(.158,.083,.018)*sat(h/1120.);
    c=mix(vec3f(.004,.034,.072)+vec3f(.0,.034,.038)*smoothstep(-35.,3.,h),slope*(.53+.58*relief),smoothstep(-2.,5.,h));
    c+=vec3f(.009,.032,.035)*(1.-smoothstep(.0,.039,min(grid.x,grid.y)));
    c+=vec3f(.055,.155,.073)*(1.-smoothstep(2.,23.,abs(h)));
    c+=mint*(1.-smoothstep(.001,.012,abs(r-.69)))*.37;
    c+=cyan*(1.-smoothstep(.003,.017,abs(r-.35)))*.17;
    let airfield=g.pavement[0];
    let offset=min(abs(map-airfield.xy),abs(map-airfield.xy+vec2f(g.parallel_field.x,0.)));
    c+=amber*(1.-smoothstep(58.,158.,offset.x))*(1.-smoothstep(airfield.w,airfield.w+80.,offset.y));
    c+=mint*line2(u,vec2f(.0,.15),vec2f(.0,.64),.013)*.8;
    c+=white*max(cross,line2(u,vec2f(.0,.13),vec2f(.0,-.18),.021));
    let angle=atan2(u.x,u.y+.0001)+g.panel.z;
    if r>.665 && r<.744 && abs(fract(angle*(36./(2.*PI))+.5)-.5)<.061 {c+=white*.68;}
    if abs(u.y)>.73 {c=mix(c,b,.83);}
    c+=mint*label4(u-vec2f(-.66,.842),vec4u(78u,65u,86u,32u));
    c+=white*readout((u-vec2f(.65,.839))/.133,g.panel.x,3);
    c+=white*label4(u-vec2f(-.67,-.855),vec4u(82u,78u,71u,32u));
    c+=cyan*readout((u-vec2f(.41,-.85))/.13,g.page.x,2);
    c+=cyan*label4(u-vec2f(.82,-.856),vec4u(75u,77u,32u,32u));
    c+=amber*label4((u-rotate(vec2f(.071,.55),g.panel.z))/.92,vec4u(32u,78u,32u,32u));
 } else if id==12. && g.page.y<.5 {
    let f=rotate(u,-g.flight.z);
    let v=f.y+g.flight.w*1.4;
    c=mix(vec3f(.174,.071,.023),vec3f(.014,.147,.308),smoothstep(-.011,.011,v));
    c+=white*(1.-smoothstep(.002,.016,abs(v)));
    let mark=abs(fract(v*5.9+.5)-.5);
    if abs(f.x)<.27&&abs(f.x)>.068&&mark<.06 {c+=white*.72;}
    if r>.70{ c=b+cyan*(1.-smoothstep(.004,.015,abs(r-.73)))*.44;}
    let angle=atan2(f.x,f.y+.0001);
    if r>.705&&r<.807&&abs(angle)<1.64&&abs(fract(angle*5.72958+.5)-.5)<.065 {c+=white*.76;}
    c+=amber*max(cross,line2(u,vec2f(-.039,-.042),vec2f(.039,-.042),.025));
    c+=amber*line2(f,vec2f(.0,.626),vec2f(.0,.716),.033);
    c+=white*label4(u-vec2f(-.64,.846),vec4u(72u,68u,71u,32u));
    c+=cyan*readout((u-vec2f(0.,.864))/.135,g.panel.y,3);
    c+=select(amber,mint,g.controls.w<.01||g.controls.w>.99)*label4(u-vec2f(.728,.85),select(vec4u(32u,85u,80u,32u),vec4u(32u,68u,78u,32u),g.controls.w>.5));
    let state=select(vec4u(65u,85u,84u,79u),vec4u(76u,73u,86u,69u),g.size.z>.5);
    let word=select(select(state,vec4u(80u,65u,85u,83u),g.size.w>.5),vec4u(69u,78u,68u,32u),g.size.w>1.5);
    c+=select(cyan,amber,g.size.w>.5)*label4((u-vec2f(-.674,-.842))/.94,word);
    c+=white*label4((u-vec2f(-.112,-.84))/.94,vec4u(65u,71u,76u,32u));
    c+=mint*readout((u-vec2f(.42,-.842))/.132,g.flight.y,4);
    c+=mint*label4(u-vec2f(.923,-.85),vec4u(77u,32u,32u,32u));
 } else if id==12. {
    c+=mint*label4(u-vec2f(-.60,.799),vec4u(68u,65u,84u,65u));
    c+=cyan*label4(u-vec2f(.66,.799),vec4u(65u,73u,82u,32u));
    for(var j=0;j<4;j++){
       let y=.431-.369*f32(j);
       let p=u-vec2f(-.61,y);
       let ids=array<vec4u,4>(vec4u(77u,47u,83u,32u),vec4u(86u,47u,83u,32u),vec4u(82u,79u,76u,76u),vec4u(80u,73u,84u,32u));
       let v=vec4f(g.panel.x,g.aero.w,degrees(g.flight.z),degrees(g.flight.w));
       c+=white*label4(p,ids[j]);
       c+=select(mint,cyan,j%2==0)*signed4(u-vec2f(.481,y),v[j]);
       if abs(p.y-.186)<.009&&abs(u.x)<.89 {c+=cyan*.23;}
    }
 } else if g.page.z<.5 {
    for(var i=0;i<2;i++){
       let offset=vec2f(-.46+.92*f32(i),.424);
       let p=u-offset;
       let a=(atan2(p.x,p.y+.0001)+2.45)/4.90;
       let circle=1.-smoothstep(.016,.042,abs(length(p)-.336));
       let pct=select(g.engine.x,g.engine.y,i==1);
       if a>=0.&&a<1. {
           c+=mix(vec3f(.061),select(mint,amber,a>.94),1.-step(pct*.01,a))*circle;
           if length(p)>.376&&length(p)<.426&&abs(fract(a*10.+.5)-.5)<.047 {c+=white*.67;}
       }
       c+=white*readout(p/.131,pct,3);
       c+=cyan*label4((p+vec2f(-.057,.210))/.88,select(vec4u(32u,78u,49u,32u),vec4u(32u,78u,50u,32u),i==1));
    }
    for(var j=0;j<3;j++){
       let y=-.21-.292*f32(j);
       let vals=vec3f(g.system.y,g.panel.w*100.,g.engine.z*100.);
       let fill=vec3f(sat(g.system.y/1100.),sat(g.panel.w/1.2),g.engine.z)[j];
       let ids=array<vec4u,3>(vec4u(69u,71u,84u,32u),vec4u(84u,72u,82u,32u),vec4u(70u,85u,69u,76u));
       let tint=select(select(mint,cyan,j==0),amber,(j==1&&g.panel.w>1.)||(j==2&&fill<.15));
       c+=white*label4(u-vec2f(-.67,y),ids[j]);
       c+=tint*readout((u-vec2f(.646,y))/.111,vals[j],select(3,4,j==0));
       if abs(u.y-y)<.035&&abs(u.x+.031)<.358{
          c+=select(vec3f(.044),tint,u.x+.389<fill*.716);
       }
    }
 } else {
    c+=mint*label4(u-vec2f(-.621,.79),vec4u(70u,85u,69u,76u));
    c+=white*readout((u-vec2f(.287,.79))/.14,g.system.w,4);
    c+=cyan*label4(u-vec2f(.836,.79),vec4u(75u,71u,32u,32u));
    for(var i=0;i<4;i++){
       let x=(f32(i)-1.5)*.45;
       let capacity=vec4f(1500.,1500.,2500.,2700.);
       let fill=sat(g.tanks[i]/capacity[i]);
       if abs(u.y-.133)<.4&&abs(u.x-x)<.12 {
           c+=select(vec3f(.031,.059,.086),select(amber,mint,fill>.16),u.y+.267<fill*.80);
           if abs(fract((u.y+.267)*6.25)-.5)<.049 {c*=.51;}
       }
       c+=white*readout((u-vec2f(x,-.431))/.104,fill*100.,3);
       c+=cyan*label4((u-vec2f(x+.044,-.729))/.84,array<vec4u,4>(vec4u(32u,76u,32u,32u),vec4u(32u,82u,32u,32u),vec4u(70u,87u,68u,32u),vec4u(65u,70u,84u,32u))[i]);
    }
 }
 return c+cyan*(1.-smoothstep(.004,.019,abs(box-.982)))*.28;
}
// Project incident sunlight onto the two curved canopy frames, then the
// glare shield. Work in seat metres so banking moves the penumbra over the
// panels, independent of head tracking or which eye is being shaded.
fn deck_light(p:vec3f)->f32{
 let sun=(transpose(g.body)*vec4f(g.sun.xyz,0.)).xyz;
 let q=p.xy+vec2f(0.,.14);
 let a=dot(sun.xy,sun.xy);
 let h=dot(q,sun.xy);
 let t=(-h+sqrt(max(0.,h*h-a*(dot(q,q)-.615*.615))))/max(.00001,a);
 let hit=p+t*sun;
 let hoop=hit.z-(hit.y+.14)*.415;
 let soft=.008+.014*t;
 let rim=smoothstep(.016,.03+soft,abs(hoop+.64))*smoothstep(.021,.037+soft,abs(hoop-.24));
 let vis=smoothstep(-.116,-.069,hit.y)*smoothstep(.569,.62,length(hit.xy+vec2f(0.,.14)));
 let k=(-.092-p.y)/max(.001,sun.y);
 let hood=abs(p.xz+sun.xz*k-vec2f(0.,-.774))-vec2f(.613,.155);
 let mask=select(1.,smoothstep(-.012,.009,max(hood.x,hood.y)),k>0. && sun.y>.001);
 return .19+.81*vis*rim*mask;
}
// Independent analogue instruments. Radial coordinates keep the needle
// anchored to the model during free look and on non-square phone displays.
fn standby(p:vec2f,right:bool)->vec3f{
 let r=length(p);
 let a=atan2(p.x,p.y+.00001);
 let u=(a+2.45)/4.9;
 let value=select(g.panel.x,g.flight.y,right);
 let scale=select(500.,10000.,right);
 let power=g.page.w;
 let aa=clamp(length(fwidth(p)),.012,.14);
 let light=vec3f(.62,.83,.84)*power;
 var dial=mix(vec3f(.01,.026,.039),vec3f(.001,.005,.009),smoothstep(.21,.98,r));
 let arc=1.-smoothstep(.009,.009+aa,abs(r-.912));
 let major=abs(fract(u*10.+.5)-.5);
 let minor=abs(fract(u*50.+.5)-.5);
 if u>=0. && u<=1.{
    let marking=max((1.-smoothstep(.018,.019+aa,major))*smoothstep(.65,.72,r),
        (1.-smoothstep(.06,.06+aa*3.,minor))*smoothstep(.77,.81,r));
    dial+=light*marking*(1.-smoothstep(.88,.935,r));
    dial+=select(cyan,amber,u>.88)*arc*power;
 }
 let digits=readout((p-vec2f(0.,-.423))/.161,value,select(3,4,right));
 let name=select(vec4u(32u,77u,47u,83u),vec4u(65u,71u,76u,32u),right);
 dial+=light*(digits+label4((p-vec2f(0.,.39))/1.12,name));
 let v=rotate(p,(sat(value/scale)-.5)*4.9);
 dial=mix(dial,amber*1.5*power,line2(v,vec2f(0.,-.2),vec2f(0.,.76),.029+aa*.45));
 dial=mix(dial,vec3f(.26,.31,.34),1.-smoothstep(.078,.10,r));
 dial=mix(dial,vec3f(.017,.027,.03),1.-smoothstep(.047,.064,r));
 return dial;
}
@fragment fn deck_fs(s:Surface)->@location(0) vec4f{
 let id=s.part;
 let p=s.local;
 let n=normalize(s.n);
 let eye=normalize(g.eye.xyz-s.p);
 let glint=sat(dot(n,normalize(g.sun.xyz+eye)));
 let top=sat(dot(n,g.body[1].xyz));
 if id>=11.&&id<=13.&&p.z>-.613 {
    let u=(p.xy-vec2f((id-12.)*.338,-.297))/.125;
    let bezel=smoothstep(.82,1.,max(abs(u.x),abs(u.y)));
    let coat=(.12+bezel)*(.06+.84*pow(1.-sat(dot(n,eye)),3.));
    let sky=min(skyBase(reflect(-eye,n)),vec3f(1.));
    let screen=display(u,id);
    let lens=1.-.14*bezel-.06*dot(u,u);
    let edgeLight=vec3f(.014,.074,.077)*g.page.w*bezel*(.43+.49*u.y);
    return tonemap(screen*1.32*g.page.w*lens+coat*sky*.53+edgeLight);
 }
 if id==25.||id==26.{
    let uv=(p.xy-vec2f(select(-.224,.224,id==26.),-.548))/.052;
    let coat=skyBase(reflect(-eye,n))*.053*(1.+.42*uv.y);
    return tonemap(standby(uv,id==26.)+coat);
 }
 if id==15.{return tonemap(s.paint.rgb*1.53*g.page.w);}
 if id>=19.&&id<=21.{
    let moving=g.controls.w>.016 && g.controls.w<.985;
    // The nose annunciator reads actual compression before mesh alignment.
    let wheel=select(g.gear[u32(id-19.)],g.flap.z,id==19.);
    let state=select(vec3f(.034,.07,.072),mint*(.77+.76*sat(wheel*7.)),g.controls.w>=.985);
    return tonemap(select(state,amber*(.62+.42*sin(g.eye.w*15.)),moving)*g.page.w);
 }
 if id==22. {return tonemap(select(vec3f(.08,.05,.025),amber*1.52,g.panel.w>1.)*g.page.w);}
 let rough=s.paint.w;
 let brush=vec2f(p.x+p.z*.44,p.y+p.z*.76);
 let grain=1.-smoothstep(.0005,.0032,length(fwidth(brush)));
 let wave=rotate(brush,.72)*1580.;
 let threads=cos(wave.x)*sin(wave.y);
 let weave=1.-smoothstep(.064,.19,abs(rough-.56));
 let metal=.67+.32*(1.-smoothstep(.24,.63,rough));
 let fibre=.91+.17*noise(brush*422.)+weave*threads*.185*grain;
 let linear=1.+grain*.23*metal*(noise(brush*vec2f(23.,700.))-.5);
 // Twilight: no solar penumbra projection; direct and glint terms vanish.
 let nosun=no_direct_sun();
 var reach=0.;
 if !nosun {reach=deck_light(p);}
 let sun=sat(dot(n,g.sun.xyz))*reach;
 let rim=pow(1.-sat(dot(n,eye)),3.);
 let environment=reflect(-eye,n);
 let light=skyBase(environment);
 let lacquer=metal*(.31+.69*rim);
 let steel=mix(vec3f(dot(s.paint.rgb,vec3f(.21,.72,.07))),s.paint.rgb,.17);
 var c=steel*fibre*linear*(vec3f(.168,.212,.25)*(.74+.76*top)+sunColor()*(.4+.54*top)*sun);
 c+=vec3f(.016,.026,.033)*rim+sunColor()*reach*pow(glint,mix(36.,192.,metal))*(.038+.29*metal);
 var env=light;
 // Trace only polished, outward-facing trim. Opaque panels and the three
 // instruments above never issue a ray or inherit this surface treatment.
 if g.optics.x>.5 && rough<.51 && dot(environment,g.body[1].xyz)>.14 && (rim>.08 || rough<.34) {
    let origin=g.origin.xyz+s.p+.12*n;
    if at_night() {
        env+=night_air_reflection(origin,n,environment,.34)*.85;
    } else {
        let hit=city_ray(origin,environment,620.);
        if hit.d<620. {
            let incident=.16+select(.69*sat(dot(hit.face,g.sun.xyz)),0.,nosun);
            env=mix(light,hit.color.rgb*incident,1.-smoothstep(410.,620.,hit.d));
        }
    }
 }
 let brushed=mix(vec3f(dot(env,vec3f(.21,.72,.07))),env,.34);
 c+=min(brushed,vec3f(1.4))*(lacquer*.48+.009*weave)*(1.-.85*rough)*linear;
 c+=vec3f(.009,.021,.019)*g.page.w*sat(1.-abs(p.z+.56)*5.)*sat(-p.y*4.);
 return tonemap(c*select(vec3f(1.),vec3f(.21,.31,.49),at_night()));
}
@vertex fn glass_vs(@builtin(vertex_index) id:u32)->Surface{
 let uv=corner(id%6u);
 let p=vec3f(uv.x*(.158+uv.y*.009),uv.y*.106+.012,-.767-uv.y*.016);
 return deck_vertex(p,vec3f(0.,0.,1.),vec4f(uv,0.,1.),18.);
}
@fragment fn glass_fs(s:Surface)->@location(0) vec4f{
 // A distant virtual image is clipped by the real glass. Use the viewing
 // ray in seat space, so a translated head moves the frame, not the symbols.
 let ray=(transpose(g.body)*vec4f(s.p-g.eye.xyz,0.)).xyz;
 let plane=ray.xy*(.767/max(.0001,-ray.z));
 let q=plane/vec2f(.158,.106);
 // Elevation belongs to the horizon, not to the rectangular glass.
 // A five-degree rung remains horizontal in the world at any bank angle.
 let up=vec2f(g.body[0].y,g.body[1].y);
 let across=dot(plane,vec2f(up.y,-up.x))/max(.0001,length(up))/.158;
 let elevation=asin(clamp(normalize(s.p-g.eye.xyz).y,-1.,1.));
 let stripe=abs(fract(elevation/radians(5.)+.5)-.5);
 let bars=select(0.,.86*(1.-smoothstep(.009,.035,stripe)),abs(across)>.14&&abs(across)<.32);
 let crosshair=max(line2(q,vec2f(-.046,0.),vec2f(.046,0.),.012),line2(q,vec2f(0.,-.056),vec2f(0.,.056),.014));
 let speed=(transpose(g.body)*vec4f(g.direction.xyz,0.)).xyz;
 let fpv=(plane-speed.xy*(.767/max(.05,-speed.z)))/.106;
 let wings=max(line2(abs(fpv),vec2f(.061,0.),vec2f(.174,0.),.017),line2(fpv,vec2f(0.,.06),vec2f(0.,.115),.017));
 let path=max(wings,1.-smoothstep(.008,.019,abs(length(fpv)-.069)));
 let sym=max(crosshair,select(0.,path,speed.z< -.25 && g.panel.x>4.));
 let spd=readout((q-vec2f(-.647,.3))/vec2f(.098,.149),g.panel.x,3);
 let alt=readout((q-vec2f(.647,.3))/vec2f(.085,.116),g.flight.y,4);
 let hdg=readout((q-vec2f(0.,.76))/vec2f(.087,.124),g.panel.y,3);
 let tick=select(0.,.79,abs(q.x)>.83&&abs(q.x)<.91&&abs(q.y)<.57&&abs(fract(q.y*7.0)-.5)<.086);
 let aoa=readout((q-vec2f(-.648,-.335))/vec2f(.082,.106),degrees(g.aero.y),2);
 let load=readout((q-vec2f(.646,-.335))/vec2f(.082,.106),g.engine.w*10.,2);
 let signs=select(0.,.8,(g.aero.y<0. && abs(q.x+.771)<.029 && abs(q.y+.335)<.009)||(g.engine.w<0. && abs(q.x-.52)<.029 && abs(q.y+.335)<.009));
 let label=max(label4((q-vec2f(-.64,-.495))/.551,vec4u(32u,65u,79u,65u)),label4((q-vec2f(.64,-.495))/.551,vec4u(32u,71u,32u,32u)));
 let decimal=1.-smoothstep(.012,.022,length((q-vec2f(.646,-.39))*vec2f(1.46,1.)));
 let telemetry=max(max(aoa,load),max(signs,max(label,decimal)));
 let d=max(telemetry,max(tick,max(max(max(bars,sym),max(spd,alt)),hdg)));
 let k=sat(.6-abs(s.paint.x+s.paint.y*.36+.53));
 let shade=max(smoothstep(.18,.28,abs(q.x))*smoothstep(.17,.25,q.y)*(1.-smoothstep(.39,.49,q.y)),smoothstep(.54,.65,q.y)*(1.-smoothstep(.86,.946,q.y)));
 let edge=smoothstep(.957,.997,max(abs(s.paint.x),abs(s.paint.y)));
 let tint=mix(vec3f(.005,.041,.061),vec3f(.216,.486,.513),edge*.49);
 // Premultiplied transmission plus light from the optical projector.
 // Preserve the central flight view. Tint only the readout rectangles
 // when bright sky or cloud fills the lens behind them.
 let outlook=normalize(s.p-g.eye.xyz);
 let sky=sat(.83+outlook.y*.74)*(.37+.63*g.sun.w);
 let surround=abs(abs(q.x)-.637);
 let field=(1.-smoothstep(.147,.207,surround))*(1.-smoothstep(.122,.19,abs(q.y+.343)));
 let opacity=.112+.078*k+max(field*.76,shade)*(.27+.26*sky)+edge*.18;
 let projector=vec3f(.055,1.,.39)*g.page.w*(1.+.115*sky);
 return vec4f(tint*opacity+projector*d,opacity+(1.-opacity)*d*.94);
}

// A curved outer windscreen with transparent depth-tested highlights. All
// texture coordinates are on the shell, never a headset-space overlay.
@vertex fn windscreen_vs(@builtin(vertex_index) index:u32)->Surface{
 let cell=index/6u;
 let grid=vec2f(f32(cell%56u),f32(cell/56u))+.5+.5*corner(index%6u);
 let phi=(grid.x/56.-.5)*2.*PI;
 let theta=grid.y*PI/40.;
 let radius=vec3f(.655,.666,1.311);
 let v=vec3f(sin(phi)*cos(theta),sin(theta),-cos(phi)*cos(theta));
 let p=vec3f(0.,-.149,-.29)+radius*v;
 return deck_vertex(p,normalize(v/radius),vec4f(phi,theta,0.,0.),24.);
}
@fragment fn windscreen_fs(s:Surface)->@location(0) vec4f{
 let ray=normalize(s.p-g.eye.xyz);
 let n=normalize(s.n);
 let facing=sat(dot(n,ray));
 let rim=pow(1.-facing,3.);
 let shine=sat(dot(reflect(ray,n),-g.sun.xyz));
 let sky=skyBase(reflect(-ray,n));
 let uv=s.paint.xy;
 let scuff=smoothstep(.76,.99,noise(uv*vec2f(18.,410.)+vec2f(uv.y,uv.x*.56)*91.));
 let sun=pow(shine,92.)*(.024+.25*scuff)+.10*pow(shine,650.);
 let outside=g.origin.xyz;
 let sea=(1.-smoothstep(1.,19.,outside.y))*(1.-smoothstep(-.3,1.,bed(outside.xz)));
 var wet=sea*.46;
 if outside.y>LOW && outside.y<HIGH {wet=max(wet,field(outside));}
 let drizzle=smoothstep(1.2,1.99,g.climate.x)*(1.-smoothstep(1180.,1980.,outside.y));
 wet=max(wet*smoothstep(12.,86.,g.panel.x),drizzle*.78);
 let pane=smoothstep(-.115,-.064,s.local.y);
 let fresnel=vec3f(.22,.45,.68)*min(sky,vec3f(1.))*(.05+.28*rim);
 var c=fresnel+sun*sunColor();
 var alpha=.021+.077*rim;
 if wet>.002{
    let angle=abs(uv.x);
    let slope=uv.y-.36*angle;
    let cell=vec2f(angle*21.,slope*35.);
    let lane=floor(cell.y);
    let speed=(.73+hash(lane+37.))*(.64+g.panel.x*.004);
    let grid=cell-vec2f(g.eye.w*speed+23.*hash(lane),0.);
    let id=floor(grid);
    let seed=noise(id*3.27);
    let bead=(fract(grid)-vec2f(.53,.29+.4*hash(id.x+id.y*36.)))*vec2f(.73,1.1);
    let r=length(bead)/(.038+.102*seed);
    let k=smoothstep(.82-.48*wet,1.,seed)*smoothstep(.17,.86,angle)*(1.-smoothstep(1.12,1.48,angle));
    let spark=smoothstep(-.08,.05,bead.y)*exp(-9.*abs(r-.78))+.7*exp(-69.*dot(bead-.023,bead-.023));
    let streak=exp(-89.*abs(bead.y))*smoothstep(-.35,-.18,bead.x)*(1.-smoothstep(-.17,.04,bead.x));
    let spread=.66+.34*sin(g.eye.w*2.1+seed*9.);
    c+=k*vec3f(.65,.84,1.)*(spark*.43+.16*drizzle*streak*spread);
    alpha+=k*.295*(1.-smoothstep(.68,1.21,r));
 }
 return vec4f(c,alpha)*pane;
}
