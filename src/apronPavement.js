// Paint and grooves are evaluated on the same surface as the paving, never
// separate geometry. Use axis-specific footprints at grazing incidence.
export const pavement=`
varying vec3 vP;
uniform sampler2D uTreads;
float line(float x,float r,float aa){
 return (1.-smoothstep(r-aa,r+aa,abs(x)))*min(1.,1.41*r/aa);
}
float repeatAt(float x,float w){return mod(x+.5*w,w)-.5*w;}
float octagon(vec2 q, vec2 size, float bevel, float aa){
 vec2 d=abs(q)-size;
 return 1.-smoothstep(-aa,aa,max(max(d.x,d.y),.7071*(d.x+d.y+bevel)));
}
float designation(vec2 uv,float aa){
 bool south=uv.y>0.;
 uv*=south?1.:-1.;
 bool leftHand=uv.x<0.;
 vec2 q=vec2(uv.x+(leftHand?9.:-9.),uv.y-1415.);
 if(!south&&leftHand){
   float stem=line(q.x,1.9,aa)*line(q.y,15.4,aa);
   return max(stem,line(q.y+15.+.83*q.x,2.03,aa)*line(q.x+3.1,2.79,aa)*step(-15.4,q.y));
 }
 float body=octagon(q,vec2(6.92,15.4),3.45,aa);
 float slot=octagon(vec2(q.x,abs(q.y)-6.78),vec2(3.29,5.09),1.24,aa);
 if(south){
   float notch=leftHand?line(q.x+5.4,4.5,aa)*line(abs(q.y)-6.78,5.09,aa):
     line(q.x-5.4,4.5,aa)*line(q.y+6.78,5.09,aa);
   slot=max(slot,notch);
   if(leftHand)body*=1.-line(q.x+5.67,2.18,aa)*line(q.y,2.01,aa);
 }
 return body*(1.-slot);
}
// Single-digit lead-in numbers match the eight gate signs.
float gateNumber(vec2 q,float id,float aa){
 float top=id==1.||id==4.?0.:1.;
 float mid=id==1.||id==7.?0.:1.;
 float bottom=id==4.?0.:mid;
 float hori=line(q.x,1.13,aa)*max(mid*line(q.y,.205,aa),
   max(bottom*line(q.y-1.72,.205,aa),top*line(q.y+1.72,.205,aa)));
 bool left=q.x<0.;
 bool low=q.y>0.;
 bool column=left?(low?(id==2.||id==6.||id==8.):(id==4.||id==5.||id==6.||id==8.)):
                 (low?id!=2.:(id!=5.&&id!=6.));
 float vert=column?line(abs(q.x)-.94,.205,aa)*line(abs(q.y)-.86,.87,aa):0.;
 return max(vert,hori);
}
void main(){
 vec2 p=vP.xz;
 vec2 q=p-vec2(1160.,6200.);
 vec2 a=abs(q);
 vec2 pixel=fwidth(p);
 vec2 edge=clamp(.45*pixel,vec2(.009),vec2(1.5,3.));
 float aa=clamp(length(pixel)*.39,.012,.93);
 float dist=distance(vP,cameraPosition);
 float closeUp=1.-smoothstep(160.,550.,dist);
 float nearDetail=1.-smoothstep(380.,1250.,dist);
 float fine=1.-smoothstep(.044,.19,length(pixel));
 vec4 aggregate=texture2D(uNoise,p*.119);
 vec4 grit=texture2D(uNoise,p*.037);
 vec4 coarse=texture2D(uNoise,p*.0028);
 vec3 c;
 float yellow=0.,paint=0.,rubber=0.,tar=0.;
 vec3 spill=vec3(0.);
 float join=min(abs(p.y-6140.),min(abs(p.y-5300.),abs(p.y-7000.)));
 float dusk=1.-smoothstep(.1,.55,uSun.y);
 float flake=smoothstep(.66,.92,grit.g*.53+aggregate.b*.22+aggregate.a*.25);
 float chips=1.-closeUp*(.37*flake+.18*smoothstep(.78,.98,grit.b));
 bool strip=p.x>=1101.&&p.x<=1219.;
 if(p.x<1101.){
   float dx=p.x-1039.;
   float d=p.y<6140.?repeatAt(p.y-5808.,36.):repeatAt(p.y-6180.,38.);
   float lane=abs(p.y-6140.);
   float t=length(vec2(dx-12.,lane-12.))-12.;
   vec2 slab=vec2(repeatAt(p.x,5.8),repeatAt(p.y,5.8));
   tar=max(line(slab.x,.041,edge.x),line(slab.y,.041,edge.y))*nearDetail;
   float wear=textureLod(uNoise,floor((p+2.9)/5.8)*.091,0.).b;
   c=mix(vec3(.376,.398,.41),vec3(.446,.443,.416),wear)*(.92+.17*grit.r);
   c*=1.-.46*tar;
   c*=1.-.39*max(line(dx,10.,edge.x),line(lane,13.,edge.y)*step(0.,dx));
   rubber=.19*line(abs(dx)-3.04,1.1,edge.x);
   yellow=max(line(dx,.27,edge.x),line(lane,.28,edge.y)*step(12.,dx));
   yellow=max(yellow,line(t,.28,aa)*step(dx,12.)*step(0.,dx)*step(lane,12.));
   paint=line(abs(dx)-9.,.17,edge.x)*step(13.,lane);
   float pad=step(994.,p.x)*step(p.x,1025.)*step(16.,lane);
   float bay=max(line(d,.21,edge.y)*step(1003.,p.x)*step(p.x,1038.),line(p.x-1003.,.29,edge.x)*line(d,3.,edge.y));
   yellow=max(yellow,bay*step(16.,lane));
   paint=max(paint,pad*line(abs(d)-14.25,.16,edge.y));
   if(abs(p.y-5808.)<16.||abs(p.y-6096.)<16.||abs(p.y-6446.)<16.){
     vec2 mark=vec2(p.x-1010.,d);
     yellow*=smoothstep(12.1,12.7,length(mark));
     float heli=line(length(mark)-11.7,.38,aa);
     heli=max(heli,max(line(abs(mark.x)-3.2,.46,edge.x)*line(d,5.4,edge.y),
       line(d,.46,edge.y)*line(mark.x,3.5,edge.x)));
     paint=max(paint,heli);
   }
 }else if(strip){
   // Staggered asphalt lifts, repaired tar joints and a concrete shoulder.
   float jointX=repeatAt(q.x,8.46);
   float seam=repeatAt(q.y+floor((q.x+4.23)/8.46)*17.,57.);
   vec2 lift=floor(vec2((q.x+4.23)/8.46,(q.y-seam+28.5)/57.));
   float age=textureLod(uNoise,lift*.072,0.).a;
   c=vec3(.155,.169,.19)*(.76+.137*age+.233*coarse.r+.145*grit.g);
   float edgeStrip=smoothstep(53.4,54.6,a.x);
   c=mix(c,vec3(.283,.278,.263)*(.76+.39*coarse.g),edgeStrip);
   float joint=line(jointX+.037*(grit.r-.5),.025,edge.x);
   float breakLine=seam+.45*(coarse.g-.5)+.19*(grit.g-.5);
   tar=max(.67*joint,line(breakLine,.049,edge.y))*nearDetail;
   tar=max(tar,line(a.x-54.45,.081,edge.x)*nearDetail);
   // Irregular sealed cracks contained in a subset of old asphalt lifts.
   float crack=jointX+1.86*(coarse.g-.43)+.49*(grit.g-.5)+.31*(aggregate.r-.5);
   tar=max(tar,line(crack+2.29,.029,edge.x)*smoothstep(.49,.68,age)*closeUp);
   c*=1.-.48*tar;
   float groove=line(repeatAt(q.y,.145),.013,edge.y)*(1.-smoothstep(.03,.086,pixel.y));
   c*=1.-.19*groove;
   paint=line(a.x-53.,.58,edge.x);
   if((q.x>0.&&join<28.)||(q.x<0.&&abs(p.y-6140.)<13.))paint=0.;
   paint=max(paint,line(q.x,.96,edge.x)*line(repeatAt(q.y,54.),13.,edge.y)*step(a.y,1360.));
   float bars=line(repeatAt(a.x-5.,7.5),2.24,edge.x)*step(a.x,45.);
   paint=max(paint,bars*line(a.y-1520.,43.,edge.y));
   paint=max(paint,line(a.y-1584.,2.1,edge.y)*line(q.x,53.,edge.x));
   if(a.y>1390.&&a.y<1440.&&a.x<22.)paint=max(paint,designation(q,aa));
   float parallel=line(a.x-24.,5.1,edge.x)*line(a.y-1164.,30.,edge.y);
   float touch=line(repeatAt(a.y-1344.,90.),16.,edge.y)*step(943.,a.y)*step(a.y,1362.);
   float count=step(1020.,a.y)+step(1210.,a.y);
   float dash=line(repeatAt(a.x-20.,6.),1.9,edge.x)*step(17.,a.x)*step(a.x,23.+6.*count);
   paint=max(paint,max(parallel,dash*touch));
   yellow=line(join,.35,edge.y)*step(28.,q.x);
   yellow=max(yellow,line(length(vec2(q.x-28.,join-28.))-28.,.34,aa)*step(q.x,28.)*step(join,28.));
   if(q.x<0.){
     float west=abs(p.y-6140.);
     yellow=max(line(west,.28,edge.y)*step(28.,-q.x),
       line(length(vec2(q.x+28.,west-28.))-28.,.28,aa)*step(-28.,q.x)*step(west,28.));
   }
   // A shallow chevron zone beyond the threshold.
   float chevron=line(a.y+.67*a.x-1627.,.93,aa)*line(a.x-23.,21.,edge.x);
   yellow=max(yellow,chevron);
   vec2 skidUV=vec2(q.x*.18,q.y*.0017);
   vec4 streak=texture2D(uNoise,skidUV);
   float run=mix(.28,.84,smoothstep(810.,1230.,a.y))*(1.-smoothstep(1330.,1540.,a.y));
   float lane=1.-smoothstep(.57,6.08,abs(a.x-4.2));
   float tire=.04+.31*streak.r+.32*streak.g+.19*streak.b;
   vec2 trackUV=vec2(.5+sign(q.y)*q.x/40.,(a.y-865.)/640.);
   float tread=texture2D(uTreads,trackUV).r*line(a.y-1185.,319.,edge.y);
   rubber=clamp(lane*run*tire+.81*tread,0.,.84);
   // Flush drain gratings and the circular steel sockets of the centre lights.
   vec2 grate=vec2(a.x-55.5,repeatAt(p.y-4580.,30.));
   float drain=line(grate.x,.42,edge.x)*line(grate.y,1.65,edge.y);
   float slats=line(repeatAt(grate.y,.235),.051,edge.y);
   c=mix(c,mix(vec3(.043,.055,.061),vec3(.36,.37,.355),slats),drain*nearDetail);
   float insert=length(vec2(q.x,repeatAt(p.y-4620.,30.)));
   float socket=line(insert,.306,aa)*nearDetail;
   paint*=1.-socket;
   c=mix(c,vec3(.061,.078,.085)+.33*line(insert-.239,.03,aa),socket);
   vec2 lens=vec2(a.x-57.,grate.y);
   spill+=vec3(.25,.166,.056)*exp(-dot(lens,lens)*.132)*step(31.,join+(1.-step(0.,q.x))*99.);
   spill+=vec3(.31,.32,.26)*exp(-insert*insert*3.3);
 }else{
   float dx=p.x-1245.;
   bool north=p.y<6200.;
   float period=north?80.:90.,origin=north?5815.:6335.;
   float delta=repeatAt(p.y-origin,period);
   float gate=abs(delta);
   bool ramp=(p.y>5775.&&p.y<6095.)||(p.y>6290.&&p.y<6650.);
   vec2 slab=vec2(repeatAt(p.x,7.4),repeatAt(p.y,7.4));
   float tile=textureLod(uNoise,floor((p+3.7)/7.4)*.091,0.).b;
   c=mix(vec3(.394,.409,.418),vec3(.491,.463,.412),.45*tile);
   c*=.768+.22*tile+.224*coarse.r;
   tar=max(line(slab.x,.051,edge.x),line(slab.y,.051,edge.y))*nearDetail;
   c*=1.-.41*tar;
   c+=.029*line(min(abs(slab.x),abs(slab.y))-.094,.04,aa)*closeUp;
   float route=max(line(dx,17.,edge.x),line(join,22.,edge.y)*step(dx,0.));
   c*=1.-.41*route;
   float path=abs(dx)-4.5;
   float turn=length(vec2(dx+15.,join-15.))-15.;
   rubber=.14*line(path,1.32,edge.x)+.095*line(abs(turn)-4.5,1.33,aa)*step(-16.,dx)*step(join,18.);
   yellow=max(line(dx,.39,edge.x)*step(5220.,p.y)*step(p.y,7060.),
              line(join,.37,edge.y)*step(dx,-15.));
   yellow=max(yellow,line(turn,.36,aa)*step(-15.,dx)*step(dx,.5)*step(join,15.));
   paint=line(abs(dx)-15.,.23,edge.x)*step(22.,join);
   // The dashed pair faces the runway, the solid pair the taxiway.
   float holding=max(line(abs(dx+21.1)-.52,.26,edge.x),
     line(abs(dx+23.3)-.52,.26,edge.x)*line(repeatAt(join,3.8),1.07,edge.y));
   yellow=max(yellow,holding*line(join,18.,edge.y));
   if(ramp){
     float stand=line(gate,.28,edge.y)*step(1.,dx)*step(dx,70.);
     stand=max(stand,line(dx-69.,.38,edge.x)*step(gate,4.));
     for(int i=0;i<3;i++)stand=max(stand,line(dx-64.+float(i)*1.9,.18,edge.x)*line(gate,1.89,edge.y));
     yellow=max(yellow,stand);
     float boundary=max(line(gate-30.,.27,edge.y)*step(19.,dx)*step(dx,76.),
        line(dx-19.,.25,edge.x)*step(gate,30.));
     c=mix(c,vec3(.93,.18,.092),boundary*.95*chips);
     paint=max(paint,line(gate-27.,.17,edge.y)*step(50.,dx)*step(dx,76.));
     float hatch=line(repeatAt(gate+p.x,3.8),.26,aa)*step(gate,30.)*step(27.,gate)*step(dx,76.)*step(50.,dx);
     paint=max(paint,hatch);
     float stain=length(vec2((dx-47.)*.33,(gate-3.1)*.61));
     rubber+=.44*(1.-smoothstep(.44,2.6,stain+.64*(grit.g-.57)))*(.49+.55*coarse.g);
     if(abs(dx-23.)<3.&&abs(delta-5.)<3.){
       vec2 signUV=vec2(delta-5.,23.-dx);
       float id=(north?1.:5.)+floor(.5+(p.y-origin)/period);
       float label=octagon(signUV,vec2(2.25,2.74),.31,aa);
       c=mix(c,vec3(.045,.053,.066),label);
       yellow=max(yellow,gateNumber(signUV,id,aa));
     }
   }
   float road=line(p.x-1325.,5.3,edge.x);
   c*=1.-.4*road;
   paint=max(paint,max(line(abs(p.x-1325.)-4.8,.23,edge.x),line(p.x-1325.,.15,edge.x)*step(.49,fract(p.y*.108))));
   vec2 edgeLamp=vec2(abs(dx)-16.8,repeatAt(p.y-5240.,30.));
   spill+=vec3(.014,.082,.31)*exp(-dot(edgeLamp,edgeLamp)*.17)*step(23.,join);
   spill+=vec3(.009,.145,.072)*exp(-2.4*(dx*dx+pow(abs(repeatAt(p.y-5240.,15.)),2.)));
   paint*=.48+.52*nearDetail;
 }
 // A single lighting path handles both surfaces. Polished wheel strips
 // catch a tighter, stronger solar highlight than exposed aggregate.
 float coat=max(paint,yellow);
 c=mix(c,vec3(.938,.936,.89),paint*chips*.96);
 c=mix(c,vec3(1.,.68,.058),yellow*chips*.98);
 c*=1.-rubber;
 c*=1.+dot(aggregate-.5,vec4(.119,.17,.17,.31))*(strip?.93:.57)+.15*(grit.b-.5);
 vec3 eye=normalize(cameraPosition-vP);
 vec2 slope=(aggregate.ba-.5)*.22+(grit.ba-.5)*.066+(coarse.gb-.5)*.028;
 vec3 N=normalize(vec3(slope.x,1.,slope.y));
 float inc=max(0.,dot(N,uSun));
 float fresnel=pow5(1.-sat(dot(eye,N)));
 vec3 H=normalize(eye+uSun);
 float polish=sat(.31*coat+.72*rubber+.48*tar);
 float spot=pow(sat(dot(N,H)),mix(34.,141.,polish));
 float shadeAmt=max(.57*airportShade(vP),planeShadow(vP));
 float sparkle=smoothstep(.809,.971,aggregate.a)*fine;
 vec3 reflection=uRadiance*spot*(.034+.099*polish+.078*coat+.14*sparkle);
 reflection+=uHorizon*(.022+.035*polish)*fresnel;
 c*=vec3(.608,.642,.701)*(.87+.13*uWarm.b)+.59*uWarm*inc;
 c+=reflection*(.53+.63*fresnel);
 c*=1.-shadeAmt;
 c+=spill*(.19+.81*dusk)*nearDetail;
 gl_FragColor=vec4(air(c,vP),1.);
}
`
