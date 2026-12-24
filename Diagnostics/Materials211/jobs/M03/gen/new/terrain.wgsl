   // M03 terrain. Same equations and order as Build 210. Position-only
   // terms are sampled only where their blend weight is non-zero, since
   // mix(x,y,0) and x*mix(1,y,0) return x exactly. Derivatives (footprint,
   // district_normal) stay at the top of landscape in uniform control flow.
   var exposed=1.;
   var share=terra_none();
   let v=fbm((p.xz+vec2f(p.y*.21,p.y*.14))*.026);let rock=smoothstep(.196,.517,1.-n.y+.16*v);
   let coarse=fbm(p.xz*.0031);
   let fields=mix(vec3f(.067,.133,.047),vec3f(.36,.32,.137),coarse*coarse);
   c=mix(fields,vec3f(.013,.066,.042),smoothstep(.46,.66,v*.41+coarse*.59));
   c=mix(c,vec3f(.148,.136,.115)*(.53+v*.97),rock);

   c=mix(vec3f(.61,.467,.261)*(.79+.26*v),c,smoothstep(.55,5.8,p.y+2.*coarse));
   let rock_detail=fbm(vec2f(p.x*.031+p.z*.026,p.y*.064+sin(p.z*.004)*.66));
   let cliff=fbm(vec2f((p.z+p.x*.67)*.018,p.y*.009+coarse));
   c*=.4+v*.45+rock_detail*.27;
   // Strata only modulate exposed rock.
   if rock!=0. {
      let strata=fbm(vec2f((p.x-p.z)*.02,(p.y+p.x*.037+p.z*.17)*.151));
      c*=mix(1.,.49+cliff*.52+strata*.44,rock);
   }
   let grove=(1.-smoothstep(.31,.58,1.-n.y))*smoothstep(15.,100.,p.y)*(1.-smoothstep(760.,1190.,p.y));
   let thicket=grove*smoothstep(.32,.65,coarse);
   if thicket!=0. {
      c=mix(c,vec3f(.013,.067,.034)*(.48+noise(p.xz*.25)*.91),thicket);
   }
   let gulley=fbm(vec2f((p.x*.75-p.z)*.0065+coarse*.82,(p.y+p.z*.26)*.019));
   var local=1.;
   if grove!=0. {
      let canopy=noise(p.xz*.134+coarse)+.39*noise(p.xz*.284);
      local=mix(1.,.32+.99*canopy,grove);
   }
   c*=local*(.75+.43*gulley)*(.88+.22*cliff);
   // Bedding planes and fractures only where the outcrop shows.
   let ledge=.84*rock*(1.-smoothstep(890.,1270.,p.y-400.*rock+(v-.5)*262.));
   if ledge!=0. {
      share.crag=crag_core(p);share.crag_ok=true;
      let outcrop=crag_finish(share.crag,footprint)*(.61+.57*gulley+.35*v);
      c=mix(c,outcrop,ledge);
   }
   c*=1.-.19*smoothstep(.42,.76,rock_detail)*rock;
   if p.y>SNOW_START {
      let cover=snow_coverage(p.xz,p.y);
      share.cover=cover;share.cover_ok=true;
      if cover!=0. {
         share.drifts=snow_drifts(p);share.flake=snow_flake(p);share.snow_ok=true;
         c=mix(c,snow_tint(p,n,v,share.drifts,share.flake),cover);
      }
      exposed=1.-cover;
   }
   if rock*exposed>.001 {
      n=normalize(mix(n,rock_face(p,n,footprint),rock*exposed));
   }
   vis*=1.-.97*s.paint.w;
   c*=1.-.2*s.paint.w;
   // Shore dunes, crushed rock, dark wet sand and cultivated meadows.
   // Noise is in [0,1] (RG8Unorm), so wetline>=p.y and the tide is exactly
   // zero from 2.48 m up. Salt only feeds the tide, beach and lake gravel.
   let ridgelet=noise(p.xz*.121);
   let lakeside=p.y>690.&&p.y<1292.;
   var salt=0.;
   if p.y<5.9 || lakeside {salt=noise(p.xz*.72);}
   if lakeside {
     let west=(p.x+6800.)*(p.x+6800.)+(p.z-4340.)*(p.z-4340.)<8317440.;
     let east=(p.x-8920.)*(p.x-8920.)+(p.z+7930.)*(p.z+7930.)<7182400.;
     if west||east{
       let h=p.y-select(1264.,738.,west);
       let rim=smoothstep(-1.,.3,h)*(1.-smoothstep(.75,6.8,h+ridgelet*2.))*.88;
       let gravel=mix(vec3f(.14,.127,.095),vec3f(.32,.285,.216),salt);
       c=mix(c,gravel*(.55+.45*smoothstep(.2,2.1,h)),rim);
     }
   }
   if p.y<5.9 {
     let wetline=p.y+.54*salt+.71*ridgelet;
     let tide=(1.-smoothstep(1.,2.48,wetline))*smoothstep(-2.5,.0,p.y);
     c*=1.-tide*.47;
     if dist<740. {
       let beach=1.-smoothstep(1.9,5.9,p.y);
       let dunes=rotate(p.xz,.61)*vec2f(.57,2.29);
       let dune=sin(dunes.y+4.07*ridgelet+noise(dunes*.077)*6.42);
       let flecks=noise(p.xz*7.25);
       let close=1.-smoothstep(.08,.41,footprint);
       let grain=(.28*(flecks-.5)-.33*smoothstep(.83,.97,flecks))*close;
       let line=.16*smoothstep(.66,.81,salt);
       c*=1.+beach*(.064*dune+grain+.14*(ridgelet-.5)-line)*(1.-smoothstep(430.,740.,dist));
       c+=vec3f(.004,.012,.02)*beach*tide;
     }
   }
   // World-locked turf, aggregate and exposed soil on the survey.
   let flats=smoothstep(.68,.95,n.y)*smoothstep(2.,8.,p.y)*(1.-smoothstep(670.,1010.,p.y));
   let sward=rotate(p.xz,.417);
   let yard=street_contact(p,dist);
   let lotMask=smoothstep(.87,.98,n.y)*smoothstep(1.3,3.5,p.y);
   let lawn=yard.z*lotMask*.93;
   var straw=0.;
   if flats!=0. || lawn!=0. {straw=noise(sward*.109+ridgelet*.24);}
   var mulch=0.;
   if flats!=0. || yard.y>0. {mulch=noise(sward*vec2f(.61,1.31));}
   if flats!=0. {
     let rake=noise(sward*vec2f(.064,.48)+gulley);
     let fieldWear=smoothstep(.43,.8,.41*coarse+.35*straw+.24*ridgelet);
     let turf=mix(vec3f(.041,.088,.034),vec3f(.252,.20,.091),fieldWear);
     c=mix(c,turf,.42*flats*(1.-.72*grove));
     c*=1.+flats*(.34*(straw-.5)+.23*(rake-.5)*(1.-smoothstep(.6,2.2,footprint))
                   +.24*(mulch-.5)*(1.-smoothstep(.18,.8,footprint)));
   }
   c=neighbourhood(c,p,footprint,n);
   if lawn!=0. {c=mix(c,vec3f(.029,.086,.024)*(.66+.72*straw),lawn);}
   // Concrete forecourts with expansion joints anchored in world space.
   if yard.y>0. {
     let slab=p.xz/3.6;
     let joint=abs(fract(slab)-.5)*3.6;
     let cut=(1.-smoothstep(.009,.024+footprint*.45,min(joint.x,joint.y)))*(1.-smoothstep(.05,.47,footprint));
     let cement=vec3f(.272,.264,.244)*(.73+.18*noise(floor(slab+.5))+.32*mulch-.29*cut);
     c=mix(c,cement,yard.y*lotMask);
   }
   c=city_floor(c,p,footprint)*yard.x;
   if sand_region(p) {c=sand_blend(c,p,n,noise(p.xz*.043),ridgelet);}
   // runway() returns c unchanged outside this rectangle; skip its grit.
   let field=vec2f(min(abs(runway_q.x),abs(runway_q.x+g.parallel_field.x)),abs(runway_q.y));
   if field.x<=550.&&field.y<=2180. {c=runway(c,runway_q,noise(p.xz*.84),dist,footprint);}
   if dist<380.{c*=.92+noise(p.xz*3.31)*.16;}
   // Fade towards the same function as the 32 m ridge before a tile swap.
   // Do not erase the distant engineered runway during the approach.
   // The ridge has zero weight up to 3290 m; beyond, it reuses the
   // position-only crag core and snow terms sampled above.
   if dist>2170.&&!airport{
     let near=tonemap(fog(land_radiance(c,p,n,dist,light*vis,s.part,s.paint.rgb),s.p));
     let far=smoothstep(3290.,5180.,dist);
     if far==0. {return near;}
     return mix(near,terra_hills(s,share),far);
   }

