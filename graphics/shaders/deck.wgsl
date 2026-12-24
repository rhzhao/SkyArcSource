// Physical panels in the eye-relative seat frame. The optical combiner
// is a separate transparent surface. No screen-space helmet overlay.
fn deck_vertex(p:vec3f,n:vec3f,paint:vec4f,part:f32)->Surface{
 let l=(g.body*vec4f(p+g.seat.xyz,0.)).xyz;
 return Surface(g.vp*vec4f(l,1.),l,(g.body*vec4f(n,0.)).xyz,paint,p,part);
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
    let offset=abs(map-airfield.xy);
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
    c+=white*label4(u-vec2f(-.64,-.84),vec4u(65u,71u,76u,32u));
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
    return tonemap(display(u,id)*1.25*g.page.w+coat*sky*.62);
 }
 if id==15.{return tonemap(s.paint.rgb*1.53*g.page.w);}
 if id>=19.&&id<=21.{
    let moving=g.controls.w>.016 && g.controls.w<.985;
    let wheel=g.gear[u32(id-19.)];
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
 let metal=1.-smoothstep(.27,.55,rough);
 let fibre=.91+.17*noise(brush*422.)+weave*threads*.185*grain;
 let linear=1.+grain*.23*metal*(noise(brush*vec2f(23.,700.))-.5);
 let sun=sat(dot(n,g.sun.xyz));
 let rim=pow(1.-sat(dot(n,eye)),3.);
 let environment=reflect(-eye,n);
 let light=skyBase(environment);
 let lacquer=metal*(.26+.74*rim);
 var c=s.paint.rgb*fibre*linear*(vec3f(.185,.242,.303)*(.74+.76*top)+sunColor()*(.4+.54*top)*sun);
 c+=vec3f(.027,.043,.054)*rim+sunColor()*pow(glint,mix(36.,192.,metal))*(.038+.29*metal);
 c+=min(light,vec3f(1.4))*(lacquer*.37+.009*weave)*(1.-.76*rough);
 c+=vec3f(.012,.031,.027)*g.page.w*sat(1.-abs(p.z+.56)*5.)*sat(-p.y*4.);
 return tonemap(c);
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
 let q=(plane-vec2f(0.,.012))/vec2f(.158,.106);
 let rung=rotate(q,-g.flight.z)+vec2f(0.,g.flight.w*6.);
 let stripe=abs(fract(rung.y*1.87+.5)-.5);
 let bars=select(0.,.74,abs(rung.x)>.114&&abs(rung.x)<.29&&stripe<.017);
 let cue=max(line2(q,vec2f(-.16,0.),vec2f(.16,0.),.013),line2(q,vec2f(0.,-.066),vec2f(0.,.039),.014));
 let sym=max(cue,1.-smoothstep(.012,.022,abs(length(q*vec2f(1.46,1.))-.077)));
 let spd=readout((q-vec2f(-.647,.3))/vec2f(.098,.149),g.panel.x,3);
 let alt=readout((q-vec2f(.647,.3))/vec2f(.085,.116),g.flight.y,4);
 let hdg=readout((q-vec2f(0.,.76))/vec2f(.087,.124),g.panel.y,3);
 let tick=select(0.,.79,abs(q.x)>.83&&abs(q.x)<.91&&abs(q.y)<.57&&abs(fract(q.y*7.0)-.5)<.086);
 let d=max(tick,max(max(max(bars,sym),max(spd,alt)),hdg));
 let k=sat(.6-abs(s.paint.x+s.paint.y*.36+.53));
 let shade=max(smoothstep(.18,.28,abs(q.x))*smoothstep(.17,.25,q.y)*(1.-smoothstep(.39,.49,q.y)),smoothstep(.54,.65,q.y)*(1.-smoothstep(.86,.946,q.y)));
 let edge=smoothstep(.957,.997,max(abs(s.paint.x),abs(s.paint.y)));
 let tint=mix(vec3f(.005,.041,.061),vec3f(.216,.486,.513),edge*.49);
 return vec4f(mix(tint,vec3f(.20,1.,.64)*(.44+.56*g.page.w),d),max(.19+.137*k+shade*.26+edge*.17,d));
}
