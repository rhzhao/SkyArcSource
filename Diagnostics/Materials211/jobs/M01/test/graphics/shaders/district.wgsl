// Boxes in the survey share their eight corners. Reconstruct per-face normals
// only for this unit-vector marker. Ordinary terrain keeps its smooth normals.
fn district_normal(raw:vec3f,p:vec3f,relative:bool)->vec3f{
 let f=cross(dpdy(p),dpdx(p));
 if all(abs(raw-vec3f(.6,-.8,0.))<vec3f(.0001)){
    let normal=f*inverseSqrt(max(1e-18,dot(f,f)));
    return select(-normal,normal,dot(normal,select(g.eye.xyz+g.origin.xyz-p,-p,relative))>=0.);
 }
 return normalize(raw);
}
// One world-space meadow pattern crosses former parcel boundaries.
// Road, sidewalk, and other hardscape meshes remain above the turf.
fn park_turf(p:vec2f)->vec3f{
 let grove=noise(p*.029+noise(p*.012)*1.7);
 let lawn=noise(p*.13)*.54+noise(p*.69)*.31+.15*noise(p*2.7);
 let leaf=mix(vec3f(.031,.071,.021),vec3f(.148,.183,.055),smoothstep(.23,.81,grove));
 return leaf*(.66+.68*lawn);
}
fn neighbourhood(c:vec3f,p:vec3f,fp:f32,n:vec3f)->vec3f{
 // Fade the verge into the hills. No fictitious grid under the actual roads.
 if p.x<530.||p.x>4100.||p.z< -5440.||p.z>6770.{return c;}
 let edge=abs((p.xz-vec2f(2170.,-2410.))/vec2f(1560.,2660.));
 let city=(1.-smoothstep(.76,1.08,length(edge)))*smoothstep(7.,17.,p.y)*(1.-smoothstep(42.,78.,p.y));
 let turf=noise(p.xz*.053+noise(p.xz*.011));
 let dry=noise(rotate(p.xz,.73)*vec2f(.11,.29));
 let verge=mix(vec3f(.032,.071,.026),vec3f(.25,.227,.104),smoothstep(.26,.83,.67*turf+.33*dry));
 let park=(p.xz-vec2f(2390.,-3220.))/vec2f(205.,145.);
 let turfBlend=1.-smoothstep(.99,1.19,length(park));
 let ground=mix(c,verge,city*.61);
 if turfBlend>0. {return mix(ground,park_turf(p.xz),turfBlend);}
 return ground;
}
fn curb_line(distance:f32,half_width:f32,pixel:f32)->f32{
 let radius=max(.012,pixel*.5);
 return (1.-smoothstep(half_width-radius,half_width+radius,abs(distance)))*sat(half_width/radius);
}
fn district_road(tag:f32,a:vec3f,p:vec3f,fp:f32)->vec3f{
 let grain=mix(noise(p.xz*.43),.5,smoothstep(.6,2.,fp));
 let asphalt_patch=noise(p.xz*.017);
 let near=1.-smoothstep(.4,1.8,fp);
 let st=a.xy;
 if tag==27.{
    // Four footways, keyed to the original street's actual design width.
    let flagstone=a.z>8.;
    let promenade=a.z>4.;
    let brick=a.z<2.6;
    let spacing=select(select(vec2f(.88,1.37),vec2f(1.72,2.31),brick),select(vec2f(.65,1.1),vec2f(.51,.88),flagstone),promenade);
    var tile=st*spacing;
    tile.x+=.5*fract(floor(tile.y)*.5);
    let seam=abs(fract(tile)-.5);
    let grout=.31*curb_line(min(seam.x,seam.y),.027,fp);
    let rim=curb_line(abs(st.y)-a.z*.5-.13,.13,fp);
    if abs(a.z-8.5)<.01 {
       let border=curb_line(abs(st.y)-3.55,.25,fp);
       let band=curb_line(abs(st.y)-3.05,.07,fp);
       let joint=curb_line(fract(st.x/11.)-.5,.011,fp/11.);
       let stone=mix(vec3f(.441,.453,.435),vec3f(.139,.158,.173),border);
       return mix(stone,vec3f(.58,.341,.175),band)*(.91+.16*grain+.09*asphalt_patch-near*(grout+.23*joint));
    }
    let paving=select(select(vec3f(.446,.423,.361),vec3f(.36,.235,.172),brick),select(vec3f(.425,.43,.414),vec3f(.506,.437,.326),flagstone),promenade);
    let guide=curb_line(abs(st.y)-a.z*.5+.52,.126,fp);
    let c=paving*(.87+.18*grain+.12*asphalt_patch+near*(.16*rim-grout));
    return mix(c,vec3f(.733,.528,.222),guide*near*select(.19,.79,promenade));
 }
 let half_road=max(1.,a.z*.5)-.57;
 let minor=tag==26.;
 let avenue=a.z>14.5;
 let lane=select(half_road,half_road*.5,avenue);
 let lateral=abs(st.y);
 let wheel=abs(fract(lateral/lane)-.5)*lane;
 let worn=curb_line(wheel-min(.764,.241*lane),.26,fp);
 let slope=1.-.168*smoothstep(half_road-.47,half_road+.4,lateral);
 // Six carriageway sections and two types of marked crossings. The UVs
 // follow each survey curve and survive the clipping at intersections.
 let quay=avenue&&a.z<19.4;
 let narrow=a.z<12.3;
 let bus=a.z>13.2&&!avenue;
 var color=select(vec3f(.122,.138,.152),vec3f(.173,.175,.171),minor);
 if quay{color=vec3f(.132,.142,.145);}
 if narrow&&!minor{color=vec3f(.152,.144,.126);}
 if minor{
   let cobble=fract(st*vec2f(1.87,2.45));
   color*=1.-near*.29*curb_line(min(cobble.x,cobble.y),.057,fp*2.);
 }
 let gutter=curb_line(lateral-half_road+.21,.18,fp);
 let drain=curb_line(fract(st.x/27.)-.5,.021,fp/27.);
 color*=1.-gutter*(.12+.45*drain);
 if bus||quay {
    let bike=1.-smoothstep(1.35,1.6,half_road-lateral);
    color=mix(color,select(vec3f(.327,.096,.069),vec3f(.085,.239,.174),quay),.66*bike);
 }
 let repair=1.-smoothstep(.91,1.01,abs(fract(st.x*.028+.009*grain)-.5)*2.);
 color*=1.-.115*near*repair*step(.69,asphalt_patch);
 let tar=noise(st*vec2f(.041,.76)+.26*asphalt_patch);
 let resurfaced=noise(floor(st*vec2f(.054,.34))+.047);
 color*=slope*(.73+.31*asphalt_patch+.18*grain-.18*worn
              +near*(.16*(tar-.5)+.19*(resurfaced-.5)));
 color*=.83+.17*smoothstep(.0,1.35,half_road-lateral);
 if !minor{
   var center=curb_line(lateral-select(0.,.187,tag==24.),.095,fp);
   var stripe=curb_line(lateral-half_road,.113,fp);
   if avenue{stripe+=curb_line(lateral-lane,.096,fp)*curb_line(fract(st.x/8.4)-.5,.226,fp/8.4);}
   if tag==28.{
     center=0.;
     if avenue{color=mix(color,vec3f(.31,.145,.088),.38);}
     stripe=curb_line(fract(st.y/1.188)-.5,.245,fp/1.188)*curb_line(lateral,half_road-.22,fp);
   }
   if narrow{center*=curb_line(fract(st.x/6.)-.5,.23,fp/6.);}
   if quay||bus{stripe+=curb_line(lateral-half_road+1.5,.086,fp);}
   let fresh=.72+.16*grain;
   color=mix(color,vec3f(.94,.94,.86),sat(stripe*fresh));
   color=mix(color,vec3f(.98,.66,.14),center*fresh);

 }
 return color;
}
// Atmospheric sky stays visible in shade. Only the solar disc and its
// narrow halo depend on an unblocked ray from the pane towards the sun.
fn window_sky(p:vec3f,dir:vec3f,exposure:f32)->vec3f{
 let a=sat(dot(dir,g.sun.xyz));
 let disc=.454*pow(a,23.)+.81*pow(a,162.)+1.02*pow(a,920.);
 return max(vec3f(0.),sky_from(p,dir)-sunColor()*disc*(1.-sat(exposure)));
}
fn district_paving(a:vec4f,p:vec3f,fp:f32,n:vec3f,light:f32)->vec3f{
 let k=round(a.w);
 var c=a.xyz;
 if k==50. {
   return park_turf(p.xz);
 }
 if k==66. || k==65. {
    let uv=rotate(p.xz,.13)*.24;
    let gap=abs(fract(uv)-.5);
    let joint=curb_line(min(gap.x,gap.y),.009,fp*.24);
    return c*(.93+.09*noise(floor(uv))+.05*noise(p.xz*1.35)-.23*joint*(1.-smoothstep(.15,1.6,fp)));
 }
 if k==67. {
    var uv=rotate(p.xz,.06)*vec2f(1.14,2.6);
    uv.x+=.5*(floor(uv.y)%2.);
    let gap=abs(fract(uv+.5)-.5);
    return c*(.83+.27*noise(floor(uv))-.28*curb_line(min(gap.x,gap.y),.042,fp)*(1.-smoothstep(.1,.65,fp)));
 }
 if k==48. {
   let grain=mix(noise(p.xz*13.),.5,smoothstep(.026,.15,fp));
   return c*(.79+.24*noise(p.xz*.36)+.19*grain);
 }
 if k==46. {
   let uv=rotate(p.xz,.25)*vec2f(.74,1.57);
   let joint=abs(fract(uv)-.5);
   let grain=noise(p.xz*1.46);
   let seam=curb_line(min(joint.x,joint.y),.036,fp);
   let pavingPatch=noise(floor(uv)*.28);
   return c*(.84+.28*pavingPatch+.19*(grain-.5)-.28*seam*(1.-smoothstep(.25,1.,fp)));
 }
 if k>=24.&&k<=28.{return district_road(k,c,p,fp);}
 if k==31.{
   // Sheltered river: ripples driven by two incommensurate streams, no
   // open-ocean swells or foam. Desaturate the shaded channel at depth.
   let a0=noise(p.xz*.092+vec2f(g.eye.w*.094,-g.eye.w*.15));
   let a1=noise(rotate(p.xz,.63)*.413-vec2f(g.eye.w*.28,0.));
   let ripple=normalize(vec3f((a0-.5)*.285,1.,(a1-.5)*.153));
   let ray=normalize(p-g.origin.xyz-g.eye.xyz);
   let reflected=water_radiance(p,reflect(ray,ripple),length(p-g.origin.xyz-g.eye.xyz));
   let fresnel=.041+.122*pow(1.-sat(dot(-ray,ripple)),3.);
   let wall=smoothstep(.76,1.,abs(a.y));
   let river=select(vec3f(.014,.077,.071),vec3f(.031,.017,.039),period_has(PERIOD_LIT_WATER));
   return (river*(.72+.43*a0+.19*a1)*mix(.23,1.,light)+reflected*(fresnel+select(0.,.107,period_has(PERIOD_LIT_WATER)))*select(select(1.,water_light(light),period_has(PERIOD_LIT_WATER)),1.,no_direct_sun()))*(1.-.46*wall);
 }
 let near=1.-smoothstep(.35,1.8,fp);
 if k>=1.&&k<=5.&&abs(n.y)<.58{
   let tangent=normalize(vec2f(n.z,-n.x)+vec2f(.00001));
   let u=dot(p.xz,tangent);
   let pitch=select(vec2f(2.45,3.63),vec2f(4.25,3.19),k==3.);
   let floor_bands=curb_line(fract(p.y/14.3+.028)-.5,.058,fp/14.3);
   let ribs=curb_line(fract(u/(pitch.x*2.))-.5,.071,fp/(pitch.x*2.));
   let cells=vec2f(u,p.y)/pitch;
   let panes=abs(fract(cells)-.5);
   var w=vec2f(.355,.313);
   if k==2.{w=vec2f(.332,.31);}
   if k==3.{w=vec2f(.211,.246);}
   if k==4.{w=vec2f(.286,.32);}
   if k==5.{w=vec2f(.401,.362);}
   let masonry=select(vec3f(.35,.338,.30),vec3f(.36,.179,.111),k==3.);
   c=mix(c,masonry,select(.59,.31,k==5.));
   let aa=clamp(vec2f(.55*fp)/pitch,vec2f(.005),vec2f(.45));
   let band=1.-smoothstep(w-aa,w+aa,panes);
   let fade=smoothstep(.75,3.8,fp);
   let mask=mix(band.x*band.y,w.x*w.y*4.,fade);
   // M01: A. Same view ray, exposure and reflected sky as before.
   let view=normalize(p-g.origin.xyz-g.eye.xyz);
   let dir=reflect(view,n);
   let exposure=select(sat(dot(n,g.sun.xyz))*light,0.,no_direct_sun());
   // M01: A. Glazing only where a pane covers the pixel. Outside it the
   // original mix(wall,glass,0) returned wall unchanged.
   var glass=vec3f(0.);
   if mask>0. {
      let sky=window_sky(p,dir,exposure);
      let room=mix(noise(floor(cells)),.5,fade);
      let room_cluster=noise(floor(cells*vec2f(.25,.5))+vec2f(k,12.));
      let level=noise(vec2f(floor(cells.y),k*7.14));
      let lamps=smoothstep(.589,.78,.68*room+.23*room_cluster+.21*level);
      let lit=(1.-g.sun.w)*mix(lamps,.166,fade);
      let shade=mix(vec3f(1.,.436,.153),vec3f(.7,.844,1.),smoothstep(.39,.87,room_cluster+.11*level));
      let coating=mix(vec3f(.025,.082,.113),vec3f(.052,.068,.072),.26+.46*level);
      if a.w-k>.3125 {
         // Low-glare tower at distances where the Blender veneer is culled.
         glass=(coating+c*.083)*(.52+.53*exposure)+sky*.072+shade*lit*1.41;
      }else{
         let horizonFade=smoothstep(17.,102.,p.y);
         let grazing=pow(1.-sat(abs(dot(n,view))),3.);
         glass=(coating+c*.083)*(.48+.77*exposure)+sky*(.101+.113*room+.24*grazing+.058*horizonFade)+shade*lit*1.41;
         if g.optics.x>.5 && mask>.025 && k!=3. {
            let film=facade_glass_sky(p,n,coating,light,fp,false,view,dir,sky);
            glass=mix(glass,film,select(.42,.69,k==1.||k==5.))+shade*lit*.54;
         }
      }
   }
   let sill=curb_line(panes.y-w.y,.025,fp/pitch.y);
   let mullion=curb_line(panes.x,.012,fp/pitch.x);
   let frame=select(vec3f(.203,.217,.231),vec3f(.424,.399,.342),k==4.);
   // A window reflects incoming radiance, even on the shaded side.
   let d=length(p-g.origin.xyz-g.eye.xyz);
   // M01: A. abs(n.y)<.58 keeps ground_radiance off its wet branch, so it
   // is albedo*transfer here. One evaluation serves wall and frame.
   let transfer=land_radiance(vec3f(1.),p,n,d,light,3.5,vec3f(0.));
   let wall=c*transfer;
   let frameLit=frame*transfer;
   let surface=mix(wall,glass,mask*(1.-.26*mullion))*(1.-.22*sill);
   let frontage=mix(surface,frameLit,ribs*select(.44,.19,k==3.))*(1.-.27*floor_bands);
   let lobby=(1.-smoothstep(25.,38.,p.y))*mask*near*noise(floor(cells)+.91);
   return frontage*(.88+.12*smoothstep(23.,85.,p.y))+vec3f(.355,.195,.068)*lobby*(1.-g.sun.w);
 }else if k==6.||k==12.||k==11.||k==7.||k==19.{
   let grain=noise(p.xz*.43);
   let scale=select(vec2f(.72,1.35),vec2f(2.82,3.21),k==12.);
   let gap=abs(fract(p.xz*scale)-.5);
   c*=.86+.19*grain-.25*near*curb_line(min(gap.x,gap.y),.038,fp);
   if k==6.&&n.y>.85{
     // Rolled membrane, patched slabs, ballast, service aisles.
     let panels=abs(fract((p.xz+vec2f(p.y,0.))/vec2f(3.77,7.55))-.5);
     let joint=curb_line(min(panels.x,panels.y),.052,fp*.23);
     let repair=noise(floor((p.xz+vec2f(p.y,0.))/vec2f(3.77,7.55))+.13);
     let stain=smoothstep(.54,.86,noise(p.xz*.23)*.54+noise(p.xz*.064)*.46);
     c*=.67+.26*noise(p.xz*.069)+.17*grain-.29*joint+.28*(repair-.5)-.27*stain;
     c=mix(c,c.bgr*vec3f(1.26,1.09,.81),.53*noise(vec2f(floor(p.y*.51),.2)));
   }
   if k==19.{
     let uv=abs(fract(p.xz/vec2f(2.96,12.8))-.5);
     c+=vec3f(.63)*curb_line(uv.x,.028,fp/3.)*smoothstep(.15,.21,uv.y);
   }
   if k==11.{c+=vec3f(.021,.052,.085);}
 }else if k==23.{
   c=mix(c,vec3f(.039,.091,.137),.61*(1.-curb_line(fract((p.x+p.z)*.54)-.5,.063,fp*.54)));
 }else if k==13.||k==20.||k==21.{
   c=select(c,vec3f(1.,.22,.07),k!=13.)*(1.+2.7*(1.-g.sun.w));
 }else if k==14.||k==18.||k==22.{
   if k==14.&&n.y>.8{
      let louver=abs(fract(p.xz*.237)-.5);
      c*=.76+.21*noise(p.xz*.128)-.43*curb_line(length(louver)-.24,.097,fp*.237);
   }else{
      c*=1.-.19*near*curb_line(fract(p.y*2.7)-.5,.11,fp*2.7);
   }
 }else if k==30.||k==9.||k==16.{
   let leaf=noise(p.xz*.44+p.y*.24);
   let sprig=noise(p.xz*.96-p.y*.31);
   let cluster=noise(p.xz*.061);
   c*=.53+.63*leaf+.28*sprig*near;
   if k==30. {
     c*=mix(vec3f(.61,.72,.79),vec3f(1.25,1.,.72),cluster);
     c*=.64+.36*sat(n.y+.18);
   }
 }else if k==29.{
   c=mix(c,vec3f(.015,.046,.069),smoothstep(.06,.49,abs(n.y))*(1.-smoothstep(.74,.99,abs(n.y))));
 }else{
   let mortar=curb_line(fract(p.y*.193)-.5,.036,fp*.193);
   c*=.85+.16*noise(p.xz*.23)-.21*mortar*(1.-abs(n.y));
 }
 return c;
}

// Single-plane reflections use the unperturbed face normal. Sample the local
// survey along the reflected azimuth to retain the actual mountain skyline.
fn facade_glass(p:vec3f,n:vec3f,tint:vec3f,light:f32,fp:f32,framed:bool)->vec3f{
 let eyeRay=normalize(p-g.origin.xyz-g.eye.xyz);
 let ray=reflect(eyeRay,n);
 let exposure=select(light*sat(dot(n,g.sun.xyz)),0.,no_direct_sun());
 return facade_glass_sky(p,n,tint,light,fp,framed,eyeRay,ray,window_sky(p,ray,exposure));
}
// M01: B. Callers that already hold window_sky(p,reflect(eyeRay,n),exposure)
// for the same light pass it in instead of evaluating the sky twice.
fn facade_glass_sky(p:vec3f,n:vec3f,tint:vec3f,light:f32,fp:f32,framed:bool,eyeRay:vec3f,ray:vec3f,sky:vec3f)->vec3f{
 // Twilight: reflections stay, the sunlit-pane and gloss terms go to zero.
 let nosun=no_direct_sun();
 let exposure=select(light*sat(dot(n,g.sun.xyz)),0.,nosun);
 var environment=sky;
 if g.optics.x>.5 && ray.y>.025 && !afterglow() {
    let cloud=mass(wind_coord(p+ray*max(1.,(2450.-p.y)/ray.y)));
    environment=mix(environment,vec3f(.69,.74,.79)*(.44+.56*g.sun.w),.64*smoothstep(.43,.68,cloud+.035*g.climate.x));
 }
 let blend=smoothstep(-.04,.06,ray.y);
 if g.optics.x>=0. && (g.optics.x<.5 || g.origin.w>.5) {
    var ridge=-2.;
    for(var i=0;i<3;i++){
       let d=vec3f(420.,2250.,6380.)[i];
       ridge=max(ridge,(max(bed(p.xz+normalize(ray.xz+vec2f(.00001))*d),0.)-p.y)/d);
    }
    let slope=ray.y/max(length(ray.xz),.001);
    environment=mix(vec3f(.073,.112,.12),environment,smoothstep(ridge-.017,ridge+.017,slope));
 }else if ray.y<0. {
    environment=mix(vec3f(.042,.097,.105),environment,blend);
 }
 let env=city_reflection(p,n,ray,fp,environment);
 let fresnel=.055+.945*pow(1.-sat(abs(dot(eyeRay,n))),5.);
 let gloss=select(pow(sat(dot(ray,g.sun.xyz)),1650./(1.+min(fp,3.)*2.)),0.,nosun);
 let back=tint*(.28+.23*g.sun.w)+vec3f(.009,.016,.021);
 // Recessed smoke and bronze sashes reveal a dark interior head-on.
 let clear=1.-smoothstep(.049,.084,tint.r);
 let faceWeight=select(.15+.18*clear,.25+.39*clear,g.optics.x>.5);
 let glass=mix(back*(.5+.71*exposure),env*(1.-twilight()*(.43-.52*smoothstep(0.,.46,exposure))),mix(faceWeight,.965,fresnel))+sunColor()*gloss*light*smoothstep(0.,.07,dot(n,g.sun.xyz))*(.69+1.6*fresnel)*blend;
 if framed {
    // The mullions, sills and service grilles already occupy their true
    // elevations. Keep the reflection continuous across adjacent panes.
    let occupied=smoothstep(.103,.131,tint.r)*sq(1.-g.sun.w);
    return glass+vec3f(.63,.34,.14)*occupied*(1.-fresnel);
 }
 let cells=vec2f(select(p.x,p.z,abs(n.x)>abs(n.z)),p.y)/vec2f(2.55,3.35);
 let joint=abs(fract(cells)-.5);
 let mullion=max(curb_line(joint.x,.009,fp/2.55),curb_line(joint.y,.009,fp/3.35));
 return mix(glass,vec3f(.024,.036,.051),.67*mullion*(1.-smoothstep(.15,.56,fp)));
}

// World-locked stone courses, brick bond, board-formed concrete and slate.
// Project onto the dominant wall axis to avoid amplifying normal quantization
// into long streaks. Mortar and louvres fade before they become subpixel.
fn wall_finish(k:f32,colour:vec3f,p:vec3f,n:vec3f,fp:f32)->vec3f {
 let horizontal=select(p.x,p.z,abs(n.x)>abs(n.z));
 let q=select(vec2f(horizontal,p.y),p.xz,abs(n.y)>.71);
 // Choose the dominant projected axis on oblique faces. A varying normal
 // multiplied by a kilometre-scale world position would make the seams swim.
 if k==43. || k==44. {
    let wood=select(q,q.yx,k==44.);
    let spacing=select(.169,.208,k==44.);
    let row=wood.x/spacing;
    let offset=abs(fract(row)-.5);
    let fade=1.-smoothstep(.17,.87,fp/spacing);
    let gap=smoothstep(.405,.495,offset);
    let bevel=1.-smoothstep(.013,.061,abs(offset-.376));
    let fibre=noise(wood*vec2f(45.,1.73))-.5;
    let board=noise(vec2f(floor(row)*7.1,wood.y*.2))-.5;
    let wear=noise(wood*vec2f(.94,.27))-.5;
    return colour*(1.+.094*wear+fade*(.15*board-.36*gap+.124*bevel+.13*fibre));
 }
 if k==45. {
    let lateral=select(horizontal,select(p.x,p.z,abs(n.x)>.001),abs(n.y)>.999);
    let rib=abs(fract(lateral/.515)-.5);
    let fold=(1.-smoothstep(.01,.054,rib));
    let gleam=1.-smoothstep(.01,.044,abs(rib-.057));
    let wash=noise(p.xz*.13);
    let age=noise(vec2f(floor(p.y*.27),.32));
    let patina=mix(colour,vec3f(.135,.147,.143),.24+.38*age);
    return patina*(.79+.21*wash+.14*noise(p.xz*.4)+(.28*gleam-.52*fold)*(1.-smoothstep(.04,.275,fp)));
 }
 if k==42.{
    let fins=cos(q.y*29.4)*(1.-smoothstep(.04,.21,fp));
    return colour*(.78+.46*fins);
 }
 var span=vec2f(1.44,.68);
 if k==39.{span=vec2f(2.7,1.65);}
 if k==40.{span=vec2f(.356,.132);}
 if k==41.{span=vec2f(.84,1.21);}
 let y=q.y/span.y;
 let stagger=select(0.,.5*fract(floor(y)*.5)*2.,k==38.||k==40.);
 let cell=vec2f(q.x/span.x+stagger,y);
 let local=abs(fract(cell)-.5);
 let seam=min((.5-local.x)*span.x,(.5-local.y)*span.y);
 let clarity=1.-smoothstep(.23,.98,fp/span.y);
 let joint=curb_line(seam,select(.019,.008,k==40.),fp)*clarity;
 let vein=noise(floor(cell)+.23);
 let lime=select(-.39,.44,k==40.);
 let wear=noise(vec2f(horizontal*1.31,q.y*.078));
 let grain=noise(q*11.);
 let variation=1.+(.31*(vein-.5)+.084*(grain-.5))*clarity+.12*(wear-.5);
 return colour*(variation+lime*joint);
}

// Course dimensions and half-widths in pane coordinates. Use the
// same openings for sunlit glazing and individual rooms after dark.
fn kovik_pane(k:f32)->vec4f {
 var pitch=vec2f(2.39,3.36);
 var halfPane=vec2f(.285,.295);
 if k==54. {pitch=vec2f(2.08,3.32);halfPane=vec2f(.282,.325);}
 if k==55. {pitch=vec2f(2.66,3.32);halfPane=vec2f(.226,.283);}
 if k==57. {pitch.x=3.64;halfPane=vec2f(.385,.31);}
 if k==58. {pitch=vec2f(3.24,4.48);halfPane=vec2f(.377,.35);}
 if k==59. {pitch=vec2f(1.62,4.06);halfPane=vec2f(.455,.363);}
 return vec4f(pitch,halfPane);
}
fn kovik_rooms(k:f32,p:vec3f,n:vec3f,fp:f32)->vec3f {
 let pane=kovik_pane(k);
 let u=dot(p.xz,normalize(vec2f(n.z,-n.x)+vec2f(.00001)));
 let uv=vec2f(u,p.y-select(22.25,42.69,k==59.))/pane.xy;
 let aa=clamp(.47*fp/pane.xy,vec2f(.008),vec2f(.405));
 let f=abs(fract(uv)-.5);
 let cover=1.-smoothstep(pane.zw-aa,pane.zw+aa,f);
 let mean=4.*pane.z*pane.w;
 let blur=smoothstep(.64,3.2,fp);
 let seed=floor(p.xz*.014);
 let suite=noise(floor(uv*vec2f(select(.5,.22,k==59.),1.))+seed);
 let bulb=noise(floor(uv)+vec2f(311.,151.));
 let level=smoothstep(.46,.69,.71*suite+.29*bulb);
 let shade=mix(vec3f(1.,.512,.213),vec3f(.52,.72,1.),smoothstep(.48,.86,bulb)*select(.26,.94,k>=57.));
 let mask=mix(cover.x*cover.y,mean,blur);
 return mix(shade*level,vec3f(.34,.227,.163),blur)*mask*mix(1.04,.21,blur);
}

// The house lots and roof ridges are geometry. Sashes, brick courses and
// office spandrels are filtered in metres to keep the upper city stable in flight.
fn kovik_surface(k:f32,albedo:vec3f,p:vec3f,n:vec3f,d:f32,fp:f32,sun:f32)->vec3f {
 let tangent=normalize(vec2f(n.z,-n.x)+vec2f(.00001));
 let u=dot(p.xz,tangent);
 if k==60. {
    let rib=abs(fract(u*2.9)-.5);
    let seam=abs(fract(p.y*4.6)-.5);
    let detail=1.-smoothstep(.07,.38,fp);
    let tile=mix(1.,.88+.23*noise(floor(vec2f(u*2.9,p.y*4.6)))-.16*(1.-smoothstep(.02,.13,seam))+.10*smoothstep(.3,.5,rib),detail);
    return land_radiance(albedo*tile,p,n,d,sun,3.5,albedo);
 }
 if k==59. {
    let uv=vec2f(u/1.62,(p.y-42.69)/4.06);
    let cell=abs(fract(uv)-.5);
    let mullion=curb_line(.5-cell.x,.029,fp*.58);
    let apron=smoothstep(.36-min(.15,fp*.21),.41+min(.15,fp*.21),cell.y);
    let r=facade_glass(p,n,albedo,sun,fp,true);
    let glass=r*(.93+.15*noise(floor(uv)*.47));
    let band=mix(max(mullion,apron),.25,smoothstep(.32,2.1,fp));
    return mix(glass,glass*.46+albedo*.12,band);
 }
 let pane=kovik_pane(k);
 let pitch=pane.xy;
 let halfPane=pane.zw;
 let uv=vec2f(u,p.y-22.25)/pitch;
 let f=abs(fract(uv)-.5);
 let aa=clamp(.47*fp/pitch,vec2f(.002),vec2f(.39));
 let cover=1.-smoothstep(halfPane-aa,halfPane+aa,f);
 let surround=1.-smoothstep(halfPane+.038-aa,halfPane+.038+aa,f);
 let avg=4.*halfPane.x*halfPane.y;
 let blur=smoothstep(.49,2.44,fp);
 let mask=mix(cover.x*cover.y,avg,blur);
 let casing=mix(surround.x*surround.y,avg+.074,blur);
 let frames=select(vec3f(.64,.605,.518),vec3f(.075,.084,.085),k>=57.);
 let bars=1.-smoothstep(vec2f(.009)-aa,vec2f(.017)+aa,f);
 let wood=max(bars.x,bars.y)*(1.-smoothstep(.07,.48,fp));
 let lintel=1.-smoothstep(.01,.043+min(.2,fp*.25),abs(fract(uv.y)-.168));
 let finish=albedo*(.92+.16*noise(vec2f(u,p.y)*.28))*(1.-.24*lintel*(1.-blur));
 let plaster=land_radiance(mix(finish,frames,casing),p,n,d,sun,3.5,albedo);
 // M01: C. mix(plaster,x,0)==plaster. Openings only where a pane covers.
 if mask<=0. {return plaster;}
 let cell=mix(noise(floor(uv)+floor(p.xz*.021)),.5,blur);
 let facing=select(sat(dot(n,g.sun.xyz))*sun,0.,no_direct_sun());
 let aperture=vec3f(.02,.044,.066)*(.56+cell)*(1.+facing*.35);
 let sash=frames*(.135+.68*facing);
 return mix(plaster,mix(aperture,sash,wood),mask);
}
