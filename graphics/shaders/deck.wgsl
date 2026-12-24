// Physical panels in the eye-relative seat frame. The optical combiner
// is a separate transparent surface. No screen-space helmet overlay.
fn deck_vertex(p:vec3f,n:vec3f,paint:vec4f,part:f32)->Surface{
 let l=(g.body*vec4f(p+g.seat.xyz,0.)).xyz;
 return Surface(g.vp*vec4f(l,1.),l,(g.body*vec4f(n,0.)).xyz,paint,p,part);
}
@vertex fn deck_vs(v:MeshIn)->Surface{
 var p=v.p;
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
 return 1.-smoothstep(.05,.088,min(select(1.,h,(horizontal&flags)!=0u),select(1.,v,(vertical&flags)!=0u)));
}
fn readout(q:vec2f,value:f32,count:i32)->f32{
 if abs(q.y)>.75||abs(q.x)>f32(count)*.5{return 0.;}
 let x=f32(count)*.5-q.x;
 return digit(vec2f(fract(x)*-1.+.5,q.y),u32(round(abs(value))/pow(10.,floor(x)))%10u);
}
const mint=vec3f(.055,1.,.57);
const cyan=vec3f(.108,.736,1.);
const amber=vec3f(1.,.452,.037);
fn display(u:vec2f,id:f32)->vec3f{
 let b=vec3f(.004,.016,.026);
 var c=b;
 let r=length(u);
 let box=max(abs(u.x),abs(u.y));
 let grid=abs(fract(u*4.+.5)-.5);
 let cross=max(line2(u,vec2f(-.25,0.),vec2f(.25,0.),.015),line2(u,vec2f(0.,.1),vec2f(0.,-.093),.021));
 if id==11. {
    let map=g.origin.xz+rotate(vec2f(u.x,-u.y)*7300.,g.panel.z);
    let h=bed(map);
    c=mix(vec3f(.004,.036,.08),vec3f(.017,.152,.089)+vec3f(.129,.069,.01)*sat(h/1050.),smoothstep(-2.,4.,h));
    c+=vec3f(.032,.05,.048)*(1.-smoothstep(.0,.023,min(grid.x,grid.y)));
    c+=mint*(1.-smoothstep(.002,.011,abs(r-.70)))*.47;
    let airfield=g.pavement[0];
    let offset=abs(map-airfield.xy);
    c+=amber*(1.-smoothstep(58.,158.,offset.x))*(1.-smoothstep(airfield.w,airfield.w+80.,offset.y));
    c+=mint*line2(u,vec2f(.0,.15),vec2f(.0,.64),.007)*.62;
    c+=vec3f(.8)*max(cross,readout((u-vec2f(-.56,.79))/.118,g.panel.x,3));
 } else if id==12. {
    let f=rotate(u,-g.flight.z);
    let v=f.y+g.flight.w*1.4;
    c=mix(vec3f(.168,.067,.019),vec3f(.024,.142,.291),smoothstep(-.011,.011,v));
    c+=vec3f(.65)*(1.-smoothstep(.002,.011,abs(v)));
    let mark=abs(fract(v*6.+.5)-.5);
    if abs(f.x)<.23&&abs(f.x)>.068&&mark<.046 {c+=vec3f(.5);}
    if r>.77{ c=b+vec3f(.65)*(1.-smoothstep(.008,.021,abs(r-.81)));}
    c+=amber*max(cross,line2(u,vec2f(-.039,-.042),vec2f(.039,-.042),.025));
    c+=cyan*readout((u-vec2f(0.,.897))/.116,g.panel.y,3);
 } else {
    for(var i=0;i<2;i++){
       let offset=vec2f(-.46+.92*f32(i),.368);
       let p=u-offset;
       let a=(atan2(p.x,p.y)+2.45)/4.90;
       let circle=1.-smoothstep(.016,.039,abs(length(p)-.335));
       let pct=select(g.engine.x,g.engine.y,i==1);
       if a>=0.&&a<1. {c+=mix(vec3f(.067),select(mint,amber,a>.94),1.-step(pct*.01,a))*circle;}
       c+=cyan*readout(p/.129,pct,3);
    }
    for(var j=0;j<4;j++){
       let y=-.22-.179*f32(j);
       let fill=vec4f(g.engine.z,sat(g.panel.w),g.gear.x*2.,g.controls.w)[j];
       if abs(u.y-y)<.038&&abs(u.x)<.8{
          c+=select(vec3f(.064),select(cyan,mint,j%2==0),u.x+.8<fill*1.6);
       }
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
    return tonemap(display(u,id)*1.43+vec3f(.009,.012,.016)*sat(1.-dot(n,eye)));
 }
 if id==15.{return tonemap(s.paint.rgb*1.67);}
 let fleck=.77+.42*noise(vec2f(p.x+p.z*.6,p.y+p.z*.35)*580.);
 let sun=sat(dot(n,g.sun.xyz));
 let rim=pow(1.-sat(dot(n,eye)),3.);
 var c=s.paint.rgb*fleck*(vec3f(.18,.24,.31)*(.68+.7*top)+sunColor()*(.38+.39*top)*sun);
 c+=vec3f(.02,.035,.044)*rim+sunColor()*pow(glint,61.)*.22;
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
 let d=max(max(max(bars,sym),max(spd,alt)),hdg);
 let k=sat(.6-abs(s.paint.x+s.paint.y*.36+.53));
 return vec4f(mix(vec3f(.026,.159,.157),mint,d),max(.146+.145*k,d*.91));
}
